from __future__ import annotations
import copy, hashlib, json, math, random, time,io,os
from pathlib import Path
import numpy as np
import torch
from torch.nn import functional as F
from .common import HEADS,ARCHITECTURE,LABEL_CONTRACT,hardware,peak_memory,sha256,source_hashes,write_json
from .model import ImprintUNet

def parameter_hash(model):
    h=hashlib.sha256()
    for k,v in model.state_dict().items(): h.update(k.encode());h.update(v.detach().cpu().numpy().tobytes())
    return h.hexdigest()

def save_checkpoint(path,checkpoint):
    path=Path(path);temporary=path.with_suffix(path.suffix+'.tmp')
    torch.save(checkpoint,temporary);os.replace(temporary,path)

def read_dataset(path,load_splits=None):
    path=Path(path)
    if path.is_dir(): path=path/('dataset_manifest.json' if (path/'dataset_manifest.json').exists() else 'index.json')
    d=json.loads(path.read_text(encoding='utf-8'))
    records=d.get('samples',d.get('patches',[]))
    if not records: raise ValueError('Dataset has no patches')
    if d.get('policy') not in ('pseudo_diagnostic','verified_supervision','mixed_sources_diagnostic'):
        raise ValueError('Dataset must declare its training provenance policy')
    groups={}
    for r in records:
        panel=r.get('panel_id','unknownSamePanel');split=r.get('split','development')
        groups.setdefault(panel,set()).add(split)
    if any(len(v)>1 for v in groups.values()): raise ValueError('Panel leakage: same panel crosses splits')
    if d.get('schema_version')!='imprint-prepared-dataset-v1' or d.get('target_version')!='imprint-targets-v1':raise ValueError('Unsupported prepared dataset / target contract')
    if d.get('head_names')!=list(HEADS) or d.get('input_channel_count')!=3 or d.get('input_normalization')!='RGB float32 CHW uint8/255':raise ValueError('Incompatible prepared RGB or output head contract')
    if d.get('training_policy',d['policy'])!=d['policy']:raise ValueError('Manifest training provenance policy differs')
    selected=[r for r in records if load_splits is None or r.get('split','development') in load_splits]
    # Declared panel splitting is checked above for ALL rows; sealed test image
    # tensors/targets are never opened by a train/development-only caller.
    for r in selected:load_sample(path.parent,r,expected_policy=d['policy'])
    return path,d,selected

def load_sample(root,r,expected_policy=None):
    p=(root/r.get('npz',r.get('path',''))).resolve()
    if not r.get('sha256') or sha256(p)!=r['sha256']:raise ValueError('Prepared NPZ SHA256 mismatch: '+str(p))
    with np.load(p,allow_pickle=False) as a:
        meta=json.loads(str(a['metadata_json']))
        if meta.get('target_version')!='imprint-targets-v1' or meta.get('processing_scale')!=1.:raise ValueError('Incompatible patch target / geometry contract')
        for key in ('panel_id','photo_id','split'):
            if meta.get(key)!=r.get(key):raise ValueError('Prepared patch '+key+' differs from manifest')
        if expected_policy is not None and meta.get('policy')!=expected_policy:raise ValueError('Patch label policy differs from manifest; cannot relabel pseudo supervision')
        if any(a['valid_'+h].dtype!=np.bool_ for h in HEADS):raise ValueError('Valid masks must be explicit bool arrays')
        image=np.array(a['image'],dtype=np.float32)
        raw=np.asarray(a['image_uint8'])
        if raw.dtype!=np.uint8 or raw.shape!=image.transpose(1,2,0).shape or not np.array_equal(image,raw.transpose(2,0,1).astype(np.float32)/255):raise ValueError('Input must be original RGB/255, not extra mask/overlay channels')
        targets=np.stack([a[h+'_target'] for h in HEADS]).astype(np.float32)
        valid=np.stack([a['valid_'+h] for h in HEADS]).astype(bool)
    if image.shape[0]!=3 or targets.shape!=valid.shape or targets.shape[0]!=3 or image.shape[1:]!=targets.shape[1:]: raise ValueError('Patch shape mismatch')
    if not np.isfinite(image).all() or not np.isfinite(targets).all(): raise ValueError('Nonfinite patch')
    if image.min()<0 or image.max()>1 or targets.min()<0 or targets.max()>1:raise ValueError('Patch RGB/targets outside [0,1]')
    return image,targets,valid

def augment(image,target,valid,rng,enabled,audit=None):
    if audit is not None:audit.update(transform_patch_to_augmented=np.eye(3).tolist(),photometric=None,information_lost_pixels=0)
    if not enabled: return image.copy(),target.copy(),valid.copy()
    # Exactly the same geometric operation for all heads and ignore masks.
    k=int(rng.integers(4));H,W=image.shape[1:];matrix=np.eye(3)
    for _ in range(k):matrix=np.array([[0,1,0],[-1,0,W-1],[0,0,1]])@matrix;H,W=W,H
    image=np.rot90(image,k,axes=(1,2));target=np.rot90(target,k,axes=(1,2));valid=np.rot90(valid,k,axes=(1,2))
    flip=rng.random()<.5
    if flip:
        image=image[:,:,::-1];target=target[:,:,::-1];valid=valid[:,:,::-1]
        matrix=np.array([[-1,0,W-1],[0,1,0],[0,0,1]])@matrix
    image=image.copy();target=target.copy();valid=valid.copy()
    gain=float(rng.uniform(.8,1.2));offset=float(rng.uniform(-.035,.035));pre=image*gain+offset
    erased=((pre>=1).all(0)&~(image>=.999).all(0))|((pre<=0).all(0)&~(image<=.001).all(0))
    # Clipped information cannot be recovered by noise, JPEG, or blur afterwards.
    expanded=erased.copy();pad=np.pad(erased,2)
    for j in range(5):
        for i in range(5):expanded|=pad[j:j+H,i:i+W]
    valid[:,expanded]=False
    image=np.clip(pre,0,1)
    if audit is not None:audit.update(transform_patch_to_augmented=matrix.tolist(),rotation_quarters=k,horizontal_flip=flip,photometric=dict(gain=gain,offset=offset),information_lost_pixels=int(expanded.sum()))
    image=np.clip(image+rng.normal(0,.008,image.shape).astype(np.float32),0,1)
    if rng.random()<.15:
        from PIL import Image,ImageFilter
        im=Image.fromarray(np.round(image.transpose(1,2,0)*255).astype(np.uint8))
        im=im.filter(ImageFilter.GaussianBlur(float(rng.uniform(.2,.55))))
        image=np.asarray(im).transpose(2,0,1).astype(np.float32)/255
    if rng.random()<.12:
        from PIL import Image
        buf=io.BytesIO();Image.fromarray(np.round(image.transpose(1,2,0)*255).astype(np.uint8)).save(buf,format='JPEG',quality=int(rng.integers(80,98)))
        buf.seek(0)
        with Image.open(buf) as im:image=np.asarray(im.convert('RGB')).transpose(2,0,1).astype(np.float32)/255
    if rng.random()<.12:
        # Occlusion deliberately removes supervision, never creates missing labels.
        h,w=image.shape[1:];x=int(rng.integers(max(1,w-16)));y=int(rng.integers(max(1,h-16)))
        size=int(rng.integers(8,max(9,min(h,w)//5)))
        image[:,y:y+size,x:x+size]=float(rng.choice([0,1]));valid[:,y:y+size,x:x+size]=False
    return image,target,valid

def masked_loss(output,target,valid,style='pixel_mean_v1'):
    if style in ('valid_image_mean_v2','center_localization_v3'):
        losses={};counts={};total=None
        for h in HEADS:
            counts[h]=int(valid[:,HEADS.index(h):HEADS.index(h)+1].sum().item())
            # Re-evaluate the differentiable head loss image-by-image. Sparse
            # explicit negative regions must not be drowned by large positives.
            tensors=[]
            for i in range(target.shape[0]):
                m=valid[i:i+1,HEADS.index(h):HEADS.index(h)+1]
                if not m.any():continue
                t=target[i:i+1,HEADS.index(h):HEADS.index(h)+1];logits=output[h][i:i+1]
                weight=torch.clamp((m.sum()-t[m].sum().detach())/(t[m].sum().detach()+1),1,12)
                b=F.binary_cross_entropy_with_logits(logits,t,reduction='none',pos_weight=weight)[m].mean()
                prob=torch.sigmoid(logits)[m];truth=t[m]
                value=b+.35*(1-(2*(prob*truth).sum()+1)/(prob.sum()+truth.sum()+1))
                if style=='center_localization_v3' and h=='center' and bool(truth.max()>=.5):
                    # A soft Gaussian plus class-weighted BCE admits a nearly
                    # constant .5 solution on sparse positive-only neighborhoods.
                    # Relative spatial KL requires the labelled peak shape on
                    # the SAME valid pixels. It creates no extra background,
                    # pseudo center, class label, or supervision outside the ROI.
                    distribution=truth/truth.sum()
                    value=value+F.kl_div(F.log_softmax(logits[m],dim=0),distribution,reduction='sum')
                tensors.append(value)
            loss=torch.stack(tensors).mean() if tensors else None
            losses[h]=float(loss.detach().cpu()) if loss is not None else None
            if loss is not None:total=loss if total is None else total+loss
        return total,losses,counts
    losses={};stats={};total=None
    for i,h in enumerate(HEADS):
        m=valid[:,i:i+1];n=int(m.sum().item());stats[h]=n
        if not n: losses[h]=None;continue
        t=target[:,i:i+1]; logits=output[h]
        # Bounded class weighting; no gradients are produced by ignored pixels.
        positive=t[m].sum().detach();negative=n-positive
        weight=torch.clamp(negative/(positive+1),1,12)
        bce=F.binary_cross_entropy_with_logits(logits,t,reduction='none',pos_weight=weight)
        loss=bce[m].mean()
        prob=torch.sigmoid(logits)[m]; truth=t[m]
        dice=1-(2*(prob*truth).sum()+1)/(prob.sum()+truth.sum()+1)
        loss=loss+.35*dice
        losses[h]=float(loss.detach().cpu());total=loss if total is None else total+loss
    return total,losses,stats

def draw_curve(records,path):
    from PIL import Image,ImageDraw
    im=Image.new('RGB',(900,420),'white');d=ImageDraw.Draw(im)
    d.text((20,10),'Actual optimization loss (development / diagnostic; not test accuracy)',fill='black')
    if records:
        vals=[r['loss'] for r in records];top=max(vals)*1.05;bottom=min(0,min(vals))
        pts=[(40+i*820/max(1,len(vals)-1),380-(v-bottom)/max(1e-6,top-bottom)*330) for i,v in enumerate(vals)]
        if len(pts)>1:d.line(pts,fill='#146b9c',width=2)
        d.text((40,390),f"updates {len(vals)}, first {vals[0]:.5f}, last {vals[-1]:.5f}",fill='black')
    im.save(path)

def train(args):
    run=Path(args.run_dir);run.mkdir(parents=True,exist_ok=True);lock=run/'.training.lock'
    try:fd=os.open(lock,os.O_CREAT|os.O_EXCL|os.O_WRONLY)
    except FileExistsError:raise ValueError('This run is already training or has a recovery lock. Resume its checkpoint into a NEW --run-dir: '+str(lock))
    try:
        os.write(fd,str(os.getpid()).encode());os.close(fd)
        return _train(args)
    finally:lock.unlink(missing_ok=True)

def _train(args):
    if getattr(args,'init_checkpoint',None)and args.resume:raise ValueError('--init-checkpoint and --resume are mutually exclusive')
    start=time.perf_counter();torch.set_num_threads(args.threads)
    random.seed(args.seed);np.random.seed(args.seed);torch.manual_seed(args.seed)
    rng=np.random.default_rng(args.seed)
    manifest_path,manifest,records=read_dataset(args.dataset,load_splits=('train','development'))
    records=[r for r in records if r.get('split','development') in ('train','development')]
    if not records:raise ValueError('No train/development patches')
    run=Path(args.run_dir);run.mkdir(parents=True,exist_ok=True)
    if (run/'last.pt').exists() and not args.resume: raise ValueError('Run exists: use a new directory or explicit --resume')
    device='cuda' if args.device=='cuda' else 'cpu'
    if device=='cuda' and not torch.cuda.is_available(): raise ValueError('CUDA requested but unavailable')
    model=ImprintUNet().to(device);optimizer=torch.optim.AdamW(model.parameters(),lr=args.learning_rate,weight_decay=1e-4)
    initial=parameter_hash(model);offset=0;best=float('inf');initialization=None
    if getattr(args,'init_checkpoint',None):
        from .model import load_checkpoint
        loaded,state=load_checkpoint(args.init_checkpoint,device)
        model.load_state_dict(loaded.state_dict());initial=parameter_hash(model)
        initialization=dict(kind='base_weights_new_optimizer',checkpoint_sha256=state['_loaded_checkpoint_sha256'],
          source_path=str(Path(args.init_checkpoint).resolve()),source_trained_steps=state['trainedSteps'],optimizer_restored=False,rng_restored=False)
        # trainedSteps counts THIS optimization lineage. Historical base steps
        # remain explicit provenance; they are not falsely logged as new work.
    if args.resume:
        state=torch.load(args.resume,map_location=device,weights_only=True)
        if 'optimizer' not in state:raise ValueError('This is an inference-only weight package; resume requires the full training checkpoint')
        if state.get('architecture')!=ARCHITECTURE or state.get('label_contract')!=LABEL_CONTRACT or state.get('input_normalization')!='uint8_rgb_div255': raise ValueError('Incompatible resume checkpoint')
        if state.get('loss_style','pixel_mean_v1')!=args.loss_style:raise ValueError('Resume loss style differs; start a separate controlled experiment')
        # Resume also checks the semantic loader contract, not just tensor shapes.
        from .model import load_checkpoint
        load_checkpoint(args.resume,device)
        model.load_state_dict(state['model']);optimizer.load_state_dict(state['optimizer']);offset=state['trainedSteps']
        if state.get('selection_version')=='full_development_v2' and state.get('dataset_sha256')==sha256(manifest_path):best=state.get('best_loss',best)
        for group in optimizer.param_groups:group['lr']=args.learning_rate
        if state.get('rng_state') is not None:torch.set_rng_state(state['rng_state'].cpu())
        if state.get('augmentation_rng'):rng.bit_generator.state=state['augmentation_rng']
        initial=parameter_hash(model)
    config=vars(args).copy();config.pop('func',None)
    dataset_version=manifest.get('dataset_version',manifest.get('dataVersion',sha256(manifest_path)))
    audit=dict(config=config,hardware=hardware(),architecture=ARCHITECTURE,parameters=sum(p.numel() for p in model.parameters()),
      dataset_sha256=sha256(manifest_path),dataset_version=dataset_version,policy=manifest['policy'],source_hashes=source_hashes(),
      panel_splits={r.get('panel_id','unknownSamePanel'):r.get('split','development') for r in records},
      selection_rule='lowest same full-development masked objective at fixed 50-update checkpoints; diagnostic only, not validation accuracy',
      independent_evaluation=None,resumed_from=str(args.resume) if args.resume else None,initialization=initialization)
    write_json(run/'config.json',audit);history=[];skipped=0;attempts=0;updates=0;supervised={h:0 for h in HEADS}
    cached=[load_sample(manifest_path.parent,r) for r in records]
    shapes={x[0].shape for x in cached}
    if len(shapes)!=1:raise ValueError('One patch size per run required')
    if next(iter(shapes))[1:]!=(args.patch_size,args.patch_size):raise ValueError('Declared --patch-size differs from prepared pixels')
    model.train()
    snapshot=run/'source_snapshot';snapshot.mkdir(exist_ok=True)
    for leaf in ('model.py','training.py','common.py'):
        (snapshot/leaf).write_bytes((Path(__file__).parent/leaf).read_bytes())
    with (run/'train.jsonl').open('a',encoding='utf-8') as log:
        while updates<args.steps:
            attempts+=1
            batch=[];batch_audit=[]
            for _ in range(args.batch_size):
                index=int(rng.integers(len(cached)));trace=dict(patch_id=records[index].get('patch_id'),npz_sha256=records[index]['sha256'])
                batch.append(augment(*cached[index],rng,not args.no_augment,audit=trace));batch_audit.append(trace)
            x=torch.from_numpy(np.stack([b[0] for b in batch]).copy()).to(device)
            target=torch.from_numpy(np.stack([b[1] for b in batch]).copy()).to(device)
            valid=torch.from_numpy(np.stack([b[2] for b in batch]).copy()).to(device)
            optimizer.zero_grad(set_to_none=True);output=model(x);loss,heads,counts=masked_loss(output,target,valid,args.loss_style)
            if loss is None:
                skipped+=1;log.write(json.dumps(dict(event='skipped_no_supervision',attempt=attempts,batch=batch_audit,valid_pixels=counts))+'\n');log.flush()
                if skipped>max(100,args.steps*5):raise ValueError('No usable supervision; refusing all-background training')
                continue
            if not torch.isfinite(loss):raise ValueError('Nonfinite loss; previous checkpoint remains available')
            loss.backward();torch.nn.utils.clip_grad_norm_(model.parameters(),5);optimizer.step();updates+=1
            for h in HEADS:supervised[h]+=counts[h]
            row=dict(step=offset+updates,loss=float(loss.detach().cpu()),head_losses=heads,valid_pixels=counts,batch=batch_audit,elapsed_seconds=time.perf_counter()-start)
            history.append(row);log.write(json.dumps(row)+'\n');log.flush()
            if updates==1 or updates%10==0:print(json.dumps(row),flush=True)
            improved=False
            if updates%50==0 or updates==args.steps:
                model.eval();values=[]
                with torch.inference_mode():
                    for image,truth,mask in cached:
                        v,_,_=masked_loss(model(torch.from_numpy(image[None]).to(device)),torch.from_numpy(truth[None]).to(device),torch.from_numpy(mask[None]).to(device),args.loss_style)
                        if v is not None:values.append(float(v.cpu()))
                model.train();criterion=sum(values)/len(values) if values else float('inf')
                event=dict(event='full_development_selection',step=offset+updates,objective=criterion,patches=len(values),independent_validation=False)
                log.write(json.dumps(event)+'\n');log.flush();print(json.dumps(event),flush=True)
                improved=criterion<best
                if improved:best=criterion
            if updates%10==0 or updates==args.steps or improved:
                checkpoint=dict(architecture=ARCHITECTURE,label_contract=LABEL_CONTRACT,input_normalization='uint8_rgb_div255',
                  model=model.state_dict(),optimizer=optimizer.state_dict(),trainedSteps=offset+updates,best_loss=best,
                  training_policy=manifest['policy'],dataVersion=dataset_version,dataset_sha256=audit['dataset_sha256'],
                  loss_style=args.loss_style,
                  selection_version='full_development_v2',
                  training_scope='development_only_not_independent_accuracy',rng_state=torch.get_rng_state(),augmentation_rng=rng.bit_generator.state,
                  seed=args.seed,math_compatibility='image-preprocessor-v2-python-1.4.5',heads=list(HEADS),config=config,initialization=initialization)
                save_checkpoint(run/'last.pt',checkpoint)
                if improved:save_checkpoint(run/'best.pt',checkpoint)
    final=parameter_hash(model)
    report=dict(**audit,trainedSteps=offset+updates,optimizer_updates_this_run=updates,skipped_batches=skipped,
       initial_parameter_sha256=initial,final_parameter_sha256=final,parameters_changed=initial!=final,
       first_loss=history[0]['loss'],last_loss=history[-1]['loss'],best_loss=best,supervised_pixels=supervised,
       elapsed_seconds=time.perf_counter()-start,peak_process_working_set_bytes=peak_memory(),
       peak_cuda_allocated_bytes=torch.cuda.max_memory_allocated() if device=='cuda' else None,
       checkpoint_sha256=sha256(run/'last.pt'),checkpoint_bytes=(run/'last.pt').stat().st_size,
       weights_bytes=sum(v.numel()*v.element_size() for v in model.state_dict().values()))
    write_json(run/'training_report.json',report);draw_curve(history,run/'loss_curve.png')
    if not report['parameters_changed']:raise RuntimeError('Optimizer did not update model parameters')
    print(json.dumps(dict(ok=True,report=str(run/'training_report.json'),trainedSteps=offset+updates)),flush=True)
    return report
