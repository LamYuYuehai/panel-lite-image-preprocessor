"""Double-click launcher: validates the isolated environment, reuses only its store."""
from __future__ import annotations
import argparse,json,socket,subprocess,sys,threading,urllib.request,webbrowser
from pathlib import Path

ROOT=Path(__file__).resolve().parent.parent

def service_info(port):
    try:
        with urllib.request.urlopen(f'http://127.0.0.1:{port}/api/health',timeout=.6) as r:health=json.load(r)
        with urllib.request.urlopen(f'http://127.0.0.1:{port}/api/config',timeout=.6) as r:config=json.load(r)
        return health,config
    except (OSError,ValueError):return None

def existing(port,store,review_mode='human'):
    from .server import backend_fingerprint
    info=service_info(port)
    if info is None:return False
    health,config=info
    return health.get('mode')=='local-annotation'and Path(config.get('store','')).resolve()==store.resolve()and config.get('review_mode')==review_mode and config.get('backend_fingerprint')==backend_fingerprint()

def choose_port(preferred,store,review_mode='human'):
    from .server import backend_fingerprint
    ports=list(dict.fromkeys([preferred,9031,9033,9034,9035,9036]));expected=backend_fingerprint();matching=[];stale=[]
    # Scan every candidate BEFORE binding an empty preferred port: the same
    # store may already be active on another supported loopback address.
    for port in ports:
        info=service_info(port)
        if info is None:continue
        health,config=info
        if health.get('mode')=='local-annotation'and Path(config.get('store','')).resolve()==store.resolve():
            (matching if config.get('review_mode')==review_mode and config.get('backend_fingerprint')==expected else stale).append(port)
    if matching:return matching[0],True
    if stale:raise RuntimeError('This same local data folder is already served by an older backend or a different review mode on port(s) '+','.join(map(str,stale))+'. Let its tasks finish and close that console before restarting. No second writer was started.')
    for port in ports:
        try:
            with socket.socket() as sock:sock.bind(('127.0.0.1',port))
            return port,False
        except OSError:continue
    raise RuntimeError('No available local port. Close an old learning console and retry.')

def main(argv=None):
    for stream in (sys.stdout,sys.stderr):
        if hasattr(stream,'reconfigure'):stream.reconfigure(encoding='utf-8',errors='replace')
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--check',action='store_true');p.add_argument('--no-browser',action='store_true');p.add_argument('--port',type=int,default=9031);p.add_argument('--store',type=Path,default=ROOT/'imprint_ml/local_data');p.add_argument('--review-mode',choices=['human','agent_diagnostic'],default='human');a=p.parse_args(argv)
    ml=ROOT/'.venv-imprint-ml/Scripts/python.exe'
    if not ml.exists():raise SystemExit('Missing .venv-imprint-ml. See imprint_ml/README_zh.md; Classic remains available.')
    check=subprocess.run([str(ml),'-c','import torch,numpy,PIL; print("PyTorch",torch.__version__,"CUDA",torch.cuda.is_available())'],cwd=ROOT,capture_output=True,text=True,encoding='utf-8',errors='replace')
    if check.returncode:raise SystemExit('Learning dependencies unavailable:\n'+check.stderr)
    print(check.stdout.strip(),flush=True)
    if a.check:
        print('Learning launcher check passed. No training, installation or browser launch.');return 0
    port,reused=choose_port(a.port,a.store,a.review_mode);url=f'http://127.0.0.1:{port}/'
    print('Local learning: '+url+'\nStore: '+str(a.store.resolve()),flush=True)
    if reused:
        print('Reusing the existing service for this same local store.',flush=True)
        if not a.no_browser:webbrowser.open(url)
        return 0
    if not a.no_browser:
        # Browser opening is normal app behavior when the USER runs this launcher.
        # Agent tests always pass --no-browser and use the browser tools instead.
        threading.Timer(1.2,lambda:webbrowser.open(url)).start()
    from .server import Store,serve
    serve(Store(a.store,[],ml,review_mode=a.review_mode),port=port)
    return 0

if __name__=='__main__':raise SystemExit(main())
