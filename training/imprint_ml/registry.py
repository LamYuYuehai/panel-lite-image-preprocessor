"""Local candidate selection and rollback; never silently changes Classic default."""
import json,time,hashlib,os,uuid
from contextlib import contextmanager
from pathlib import Path
from .common import sha256,write_json
from .model import load_checkpoint

@contextmanager
def registry_lock(path):
    path=Path(path);path.parent.mkdir(parents=True,exist_ok=True);lock=path.with_suffix(path.suffix+'.lock');start=time.monotonic()
    while True:
        try:fd=os.open(lock,os.O_CREAT|os.O_EXCL|os.O_WRONLY);break
        except FileExistsError:
            if time.monotonic()-start>10:raise ValueError('Registry is busy or a prior process left a lock: '+str(lock))
            time.sleep(.05)
    try:
        os.write(fd,str(os.getpid()).encode());os.close(fd);yield
    finally:lock.unlink(missing_ok=True)

def freeze_checkpoint(path,registry):
    source=Path(path).resolve();blob=source.read_bytes();digest=hashlib.sha256(blob).hexdigest()
    folder=Path(registry).resolve().parent/'models';folder.mkdir(parents=True,exist_ok=True);pinned=folder/(digest+'.pt')
    if pinned.exists():
        if sha256(pinned)!=digest:raise ValueError('Immutable cached model hash changed')
    else:
        temporary=folder/(digest+'.'+uuid.uuid4().hex+'.tmp')
        with temporary.open('xb') as f:f.write(blob)
        try:
            load_checkpoint(temporary)
            os.replace(temporary,pinned)
        except Exception:
            temporary.unlink(missing_ok=True);raise
    model,state=load_checkpoint(pinned)
    if state['_loaded_checkpoint_sha256']!=digest:raise ValueError('Cached model hash mismatch')
    return pinned,state,source

def select_model(registry,checkpoint=None,classic=False):
    with registry_lock(registry):return _select_model(registry,checkpoint,classic)

def _select_model(registry,checkpoint=None,classic=False):
    path=Path(registry)
    old=json.loads(path.read_text(encoding='utf-8')) if path.exists() else dict(default='classic',selected=None,history=[])
    current=None
    if not classic:
        pinned,state,source=freeze_checkpoint(checkpoint,path)
        current=dict(checkpoint=str(pinned),source_checkpoint_path=str(source),immutable_cache=True,sha256=state['_loaded_checkpoint_sha256'],trainedSteps=state['trainedSteps'],
           policy=state['training_policy'],role='local_diagnostic_candidate',independent_accuracy_established=False)
    history=old.get('history',[])+[dict(timestamp=time.time(),selected=old.get('selected'),default=old.get('default','classic'))]
    value=dict(old,default='classic',selected=current,history=history,reason='Explicit diagnostic candidate selection; Classic remains production default')
    write_json(path,value);return value

def rollback_model(registry):
    with registry_lock(registry):return _rollback_model(registry)

def _rollback_model(registry):
    path=Path(registry);old=json.loads(path.read_text(encoding='utf-8'));history=old.get('history',[])
    if not history:raise ValueError('No previous selection')
    prior=history[-1];selected=prior['selected']
    if selected:
        _,loaded=load_checkpoint(selected['checkpoint'])
        if loaded['_loaded_checkpoint_sha256']!=selected['sha256']:raise ValueError('Previous checkpoint bytes changed')
    value=dict(old,default='classic',selected=selected,history=history[:-1],reason='Explicit local rollback')
    write_json(path,value);return value
