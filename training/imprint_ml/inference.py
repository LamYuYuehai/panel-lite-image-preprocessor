from __future__ import annotations
import hashlib,json,time,io
from pathlib import Path
import numpy as np
import torch
from PIL import Image,ImageOps
from .common import HEADS,PIXEL_CENTERS,peak_memory,sha256,source_hashes,write_json
from .model import load_checkpoint

def read_rgb(path):
    return read_rgb_source(path)[0]

def read_rgb_source(path):
    encoded=Path(path).read_bytes()
    with Image.open(io.BytesIO(encoded)) as im:rgb=np.asarray(ImageOps.exif_transpose(im).convert('RGB')).copy()
    return rgb,hashlib.sha256(encoded).hexdigest()

def positions(length,tile,step):
    if length<=tile:return [0]
    return sorted(set([*range(0,length-tile+1,step),length-tile]))

def tiles(rgb,size,overlap):
    if not 0<overlap<1 or size<32 or size%8:raise ValueError('Tile must be a multiple of 8; 0<overlap<1')
    h,w=rgb.shape[:2];step=max(1,round(size*(1-overlap)))
    for y in positions(h,size,step):
        for x in positions(w,size,step):
            a=rgb[y:y+size,x:x+size];ah,aw=a.shape[:2]
            a=np.pad(a,((0,size-ah),(0,size-aw),(0,0)),mode='reflect' if min(ah,aw)>1 else 'edge')
            yield x,y,aw,ah,a

def sliding_predict(rgb,forward,*,tile_size=256,overlap=.5,batch_size=4,progress=None):
    if type(batch_size) is not int or not 1<=batch_size<=32:raise ValueError('Prediction batch_size must be 1..32')
    if rgb.dtype!=np.uint8 or rgb.ndim!=3 or rgb.shape[2]!=3 or min(rgb.shape[:2])<1:raise ValueError('Expected original uint8 HWC RGB')
    h,w=rgb.shape[:2];sums=np.zeros((3,h,w),np.float32);weights=np.zeros((h,w),np.float32)
    win=np.maximum(np.hanning(tile_size).astype(np.float32),.02);window=win[:,None]*win[None,:]
    batch=[];count=0
    def flush():
        nonlocal count
        if not batch:return
        x=np.stack([b[4].transpose(2,0,1) for b in batch]).astype(np.float32)/255.
        outputs=forward(x)
        if len(outputs)!=3:raise ValueError('Three probability heads required')
        for k,(left,top,aw,ah,_) in enumerate(batch):
            wt=window[:ah,:aw]
            for i,out in enumerate(outputs):
                value=np.asarray(out)[k,0,:ah,:aw]
                if value.shape!=(ah,aw) or not np.isfinite(value).all() or value.min()<0 or value.max()>1:raise ValueError('Invalid model probability')
                sums[i,top:top+ah,left:left+aw]+=value*wt
            weights[top:top+ah,left:left+aw]+=wt;count+=1
        batch.clear()
        if progress:progress(count)
    for b in tiles(rgb,tile_size,overlap):
        batch.append(b)
        if len(batch)==batch_size:flush()
    flush()
    if not np.all(weights>0):raise RuntimeError('Sliding canvas contains uncovered pixels')
    return sums/weights[None],dict(tile_size=tile_size,overlap=overlap,tiles=count,window='positive_floor_Hann',
        padding='reflect_or_edge',image_resized=False,pixel_centers=PIXEL_CENTERS,minimum_weight=float(weights.min()))

def model_info(path,checkpoint,rgb):
    loaded_hash=checkpoint['_loaded_checkpoint_sha256'] if '_loaded_checkpoint_sha256' in checkpoint else sha256(path)
    return dict(checkpoint_sha256=loaded_hash,trained=True,trainedSteps=checkpoint['trainedSteps'],
      training_policy=checkpoint['training_policy'],training_scope=checkpoint['training_scope'],dataVersion=checkpoint['dataVersion'],
      dataset_sha256=checkpoint['dataset_sha256'] if 'dataset_sha256' in checkpoint else checkpoint.get('source_training_dataset_sha256'),
      math_compatibility=checkpoint['math_compatibility'],rectifiedPixelSHA256=hashlib.sha256(rgb.tobytes()).hexdigest(),
      rectifiedShape=list(rgb.shape[:2]),pixel_centers=PIXEL_CENTERS,input_normalization='uint8_rgb_div255',
      probabilities_calibrated=False,original_rgb_sha256=hashlib.sha256(rgb.tobytes()).hexdigest())

def predict(args):
    start=time.perf_counter();torch.set_num_threads(args.threads)
    model,checkpoint=load_checkpoint(args.checkpoint);rgb,source_file_hash=read_rgb_source(args.image)
    # One network forward for all heads, rather than one forward per head.
    def forward(a):
        with torch.inference_mode():
            output=model(torch.from_numpy(a));return [torch.sigmoid(output[h]).numpy() for h in HEADS]
    maps,tiling=sliding_predict(rgb,forward,tile_size=args.tile_size,overlap=args.overlap,batch_size=args.batch_size,
      progress=lambda n:print(json.dumps(dict(stage='sliding_prediction',tiles=n)),flush=True) if n%32==0 else None)
    info=model_info(args.checkpoint,checkpoint,rgb);out=Path(args.out_dir);out.mkdir(parents=True,exist_ok=True)
    np.savez_compressed(out/'probabilities.npz',**{'prob_'+h:maps[i] for i,h in enumerate(HEADS)},model_info_json=json.dumps(info))
    for i,h in enumerate(HEADS):Image.fromarray(np.round(maps[i]*255).astype(np.uint8)).save(out/('diagnostic_prob_'+h+'.png'))
    report=dict(ok=True,mode='neural_diagnostic_not_accepted_instances',image=str(Path(args.image).resolve()),
       source_file_sha256=source_file_hash,source_shape=list(rgb.shape),model_info=info,tiling=tiling,source_hashes=source_hashes(),
       coordinate_transform=dict(H=np.eye(3).tolist(),H_inverse=np.eye(3).tolist(),patch_coordinates='upright_source',
         roi='full_upright_image',physical_scale=None),elapsed_seconds=time.perf_counter()-start,peak_process_working_set_bytes=peak_memory())
    write_json(out/'prediction.json',report);print(json.dumps(dict(ok=True,report=str(out/'prediction.json'))),flush=True)
    return report
