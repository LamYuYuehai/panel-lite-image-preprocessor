"""Immutable source-bound canonical-row JSONL archives for new UI imports."""
from pathlib import Path
import hashlib,json,os,time,uuid

def file_sha(path):
 h=hashlib.sha256()
 with Path(path).open('rb')as f:
  for part in iter(lambda:f.read(1024*1024),b''):h.update(part)
 return h.hexdigest()

def archive_candidates(store,photo,rows,origin,source_frame_bound=True):
 """Archive exact compact serialization of every original prediction row."""
 folder=store.root/'candidate_source_archives';folder.mkdir(exist_ok=True)
 temporary=folder/(uuid.uuid4().hex+'.tmp');references=[];digest=hashlib.sha256();position=0
 with temporary.open('xb')as f:
  for row in rows:
   raw=json.dumps(row,ensure_ascii=False,separators=(',',':'),allow_nan=True).encode('utf8')
   references.append(dict(offset=position,length=len(raw),row_sha256=hashlib.sha256(raw).hexdigest()))
   f.write(raw+b'\n');digest.update(raw+b'\n');position+=len(raw)+1
  f.flush();os.fsync(f.fileno())
 value=digest.hexdigest();target=folder/(value+'.jsonl')
 if target.exists():
  if file_sha(target)!=value:raise ValueError('Immutable source archive bytes changed')
  temporary.unlink()
 else:
  for delay in(.01,.03,.1,.2,.4):
   try:os.replace(temporary,target);break
   except PermissionError:time.sleep(delay)
  else:raise OSError('Source archive temporarily locked; original annotation unchanged; temporary archive retained')
 archive=dict(schema='imprint-candidate-source-jsonl-v1',path=target.relative_to(store.root).as_posix(),sha256=value,bytes=position,photo_id=photo['photo_id'],source_pixel_sha256=photo['source_pixel_sha256'],source_file_sha256=photo['image_file_sha256'],source_dimensions=[photo['width'],photo['height']],source_frame_bound=source_frame_bound,origin=origin or{'kind':'manual_candidate_json'},serialization='UTF-8 compact original parsed row; full job artifact remains separately preserved')
 return[{**r,'archive':archive}for r in references]

def resolve_reference(store,photo,reference):
 from .server import inside
 if not isinstance(reference,dict)or reference.get('archive',{}).get('schema')!='imprint-candidate-source-jsonl-v1':raise ValueError('Unsupported candidate source reference')
 a=reference['archive']
 if a.get('source_frame_bound')is not True:raise ValueError('The original candidate payload did not attest this source RGB frame')
 if a.get('photo_id')!=photo['photo_id']or a.get('source_pixel_sha256')!=photo['source_pixel_sha256']or a.get('source_file_sha256')!=photo['image_file_sha256']or a.get('source_dimensions')!=[photo['width'],photo['height']]:raise ValueError('Candidate source reference belongs to a different original frame')
 path=inside(store.root/a['path'],store.root/'candidate_source_archives')
 if path.suffix!='.jsonl'or path.stat().st_size!=a['bytes']or file_sha(path)!=a['sha256']:raise ValueError('Immutable candidate archive hash/size differs')
 offset,length=reference.get('offset'),reference.get('length')
 if type(offset)is not int or type(length)is not int or offset<0 or length<0 or offset+length>=a['bytes']:raise ValueError('Invalid immutable row byte range')
 with path.open('rb')as f:f.seek(offset);raw=f.read(length)
 if hashlib.sha256(raw).hexdigest()!=reference['row_sha256']:raise ValueError('Immutable candidate row hash differs')
 return dict(raw_json=raw.decode('utf8'),reference=reference,source_bound=True,annotation_truth=False)
