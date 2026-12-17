"""Read-only NPZ provenance/mask audit and display-only supervision panels."""
import argparse,hashlib,json
from pathlib import Path
import numpy as np
from PIL import Image,ImageDraw

def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def audit(index_path,output):
 index_path=Path(index_path).resolve();base=index_path.parent;out=Path(output);out.mkdir(parents=True,exist_ok=True)
 index=json.loads(index_path.read_text('utf-8'));rows=[];panels=[];heads=('center','foreground','boundary')
 for r in index['samples']:
  path=base/r['npz']
  if sha(path)!=r['sha256']:raise ValueError('NPZ hash drift')
  with np.load(path,allow_pickle=False)as a:
   image=a['image'].copy();raw=a['image_uint8'].copy();meta=json.loads(str(a['metadata_json']));counts={}
   if image.dtype!=np.float32 or image.shape[0]!=3 or raw.dtype!=np.uint8 or not np.isfinite(image).all():raise ValueError('Image contract')
   if not np.array_equal(image,np.transpose(raw.astype(np.float32)/255.,(2,0,1))):raise ValueError('Input is not exact source RGB /255')
   rendered=[]
   for head in heads:
    target=a[head+'_target'];valid=a['valid_'+head]
    if target.dtype!=np.float32 or valid.dtype!=bool or target.shape!=raw.shape[:2]or valid.shape!=target.shape:raise ValueError('Head shape/dtype contract')
    if not np.isfinite(target).all()or np.any((target<0)|(target>1))or np.any(target[~valid]!=0):raise ValueError('Mask/target value contract')
    counts[head]=dict(valid=int(valid.sum()),positive=int(np.count_nonzero(valid&(target>.5))),explicit_zero=int(np.count_nonzero(valid&(target==0))))
    rgb=np.full((*target.shape,3),36,np.uint8);rgb[valid]=[90,20,20];rgb[:,:,1]=np.where(valid,np.rint(target*255),rgb[:,:,1]);rgb[:,:,2]=np.where(valid,np.rint(target*100),rgb[:,:,2]);rendered.append(Image.fromarray(rgb))
   row=dict(npz=r['npz'],sha256=sha(path),photo_id=r['photo_id'],panel_id=r['panel_id'],split=r['split'],valid=counts,policy=meta['policy'],formal_evaluation_eligible=meta['formal_evaluation_eligible']);rows.append(row)
   if 'reviewed-metal'in r['npz']or len(panels)<2 or(r['photo_id']=='photo3'and any(c['valid']for c in counts.values())and not counts['foreground']['valid']):
    scale=2;size=(raw.shape[1]*scale,raw.shape[0]*scale);tiles=[Image.fromarray(raw)]+rendered;sheet=Image.new('RGB',(size[0]*4,size[1]+48),'white');draw=ImageDraw.Draw(sheet)
    for i,(tile,label)in enumerate(zip(tiles,['Original RGB','Center valid/target','FG valid/target','Outer boundary valid/target'])):sheet.paste(tile.resize(size,Image.Resampling.NEAREST),(i*size[0],48));draw.text((i*size[0]+3,28),label,fill='black')
    draw.text((3,5),r['npz'],fill='black');sheet.save(out/(Path(r['npz']).stem+'.png'));panels.append(sheet)
 report=dict(schema_version='imprint-data-audit-v1',dataset_index_sha256=sha(index_path),policy=index['policy'],samples=len(rows),all_npz_arrays_verified=True,
    all_panels_grouped_development=all(r['panel_id']=='unknownSamePanel'and r['split']=='development'for r in rows),
    formal_metrics=None,human_ground_truth_claimed=False,records=rows,
    head_totals={h:{key:sum(r['valid'][h][key]for r in rows)for key in ('valid','positive','explicit_zero')}for h in heads})
 (out/'audit.json').write_text(json.dumps(report,indent=2),encoding='utf-8')
 print(json.dumps({k:report[k]for k in ('samples','head_totals','all_npz_arrays_verified','formal_metrics')},indent=2))
 return report
if __name__=='__main__':
 p=argparse.ArgumentParser();p.add_argument('--index',required=True);p.add_argument('--output',required=True);a=p.parse_args();audit(a.index,a.output)
