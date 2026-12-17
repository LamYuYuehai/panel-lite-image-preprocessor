"""Verify the independent public V2.9 application before staging its runtime."""
from pathlib import Path,PurePosixPath
import argparse,json,hashlib,shutil,os,subprocess
def install(site):
 source=Path(__file__).resolve().parent;manifest=json.loads((source/'preprocessor-v29-release.json').read_text(encoding='utf-8'));assert manifest['format']=='imprint-v29-public-release-v1';app=source/'preprocessor-v29';target=site.resolve()/'tools/preprocessor-v29';prepared=[]
 for name,expected in manifest['entries'].items():
  rel=PurePosixPath(name);assert not rel.is_absolute() and '..'not in rel.parts and '\\'not in name and ':'not in name
  p=app/name;assert not p.is_symlink() and p.resolve().is_relative_to(app.resolve());raw=p.read_bytes();assert len(raw)==expected['bytes'] and hashlib.sha256(raw).hexdigest()==expected['sha256'],name
  prepared.append((name,raw))
 assert {p.relative_to(app).as_posix() for p in app.rglob('*') if p.is_file()}==set(manifest['entries'])
 for name,raw in prepared:
  p=target/name;p.parent.mkdir(parents=True,exist_ok=True);p.write_bytes(raw)
 # Shared resources were already hash-verified by deploy_v22 and the neural
 # upgrade installer. Only static browser resources are copied, no checkpoints.
 shutil.copytree(site/'tools/preprocessor/vendor',target/'vendor',dirs_exist_ok=True)
 shutil.copytree(site/'tools/preprocessor/models',target/'models',dirs_exist_ok=True,ignore=shutil.ignore_patterns('*.pt','*.pth'))
 commit=os.environ.get('GITHUB_SHA') or subprocess.check_output(['git','-C',str(source.parent),'rev-parse','HEAD'],text=True).strip()
 (target/'build.json').write_text(json.dumps({'release':manifest['release'],'commit_sha':commit,'manifest_sha256':hashlib.sha256((source/'preprocessor-v29-release.json').read_bytes()).hexdigest(),'github_actions':os.environ.get('GITHUB_ACTIONS')=='true','private_models_published':False},indent=2),encoding='utf-8')
 for name in ['deploy_v29.py','preprocessor-v29-release.json']:(site/'tools'/name).unlink(missing_ok=True)
 print(json.dumps({'release':manifest['release'],'verified_files':len(prepared),'destination':'tools/preprocessor-v29/','private_data':False}))
if __name__=='__main__':
 a=argparse.ArgumentParser();a.add_argument('--site',type=Path,required=True);install(a.parse_args().site)
