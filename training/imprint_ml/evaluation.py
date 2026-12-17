"""Evaluation never upgrades pseudo/agent review to independent truth."""
from __future__ import annotations
import json,time
from pathlib import Path
import numpy as np
import torch
from .common import HEADS,sha256,write_json
from .model import load_checkpoint
from .training import read_dataset,load_sample

def evaluate(args):
    start=time.perf_counter();torch.set_num_threads(args.threads)
    path,manifest,records=read_dataset(args.dataset,load_splits=('train','development'));model,checkpoint=load_checkpoint(args.checkpoint)
    if not records:raise ValueError('No development supervision; use explicit instance evaluation for independently sealed test labels')
    diagnostics={h:dict(valid_pixels=0,bce_sum=0.,intersection=0,union=0,positive_pixels=0) for h in HEADS}
    with torch.inference_mode():
        for r in records:
            x,t,v=load_sample(path.parent,r);p=model(torch.from_numpy(x[None]))
            for i,h in enumerate(HEADS):
                prob=torch.sigmoid(p[h])[0,0].numpy();m=v[i];truth=t[i];pred=prob>=.5;actual=truth>=.5
                q=diagnostics[h];q['valid_pixels']+=int(m.sum());q['positive_pixels']+=int((actual&m).sum())
                q['bce_sum']+=float((-truth*np.log(np.maximum(prob,1e-7))-(1-truth)*np.log(np.maximum(1-prob,1e-7)))[m].sum())
                q['intersection']+=int((pred&actual&m).sum());q['union']+=int(((pred|actual)&m).sum())
    for h,q in diagnostics.items():
        q['masked_bce']=q.pop('bce_sum')/q['valid_pixels'] if q['valid_pixels'] else None
        q['pseudo_or_development_pixel_iou']=q['intersection']/q['union'] if q['union'] else None
    # No instance claims are inferred from pixel heads or old algorithm masks.
    result=dict(checkpoint_sha256=checkpoint['_loaded_checkpoint_sha256'],dataset_sha256=sha256(path),policy=manifest['policy'],
      scope='masked development agreement only; not independent object or boundary accuracy',patches=len(records),heads=diagnostics,
      independent_metrics={k:None for k in ('TP','FP','FN','precision','recall','F1','duplicates','false_splits','false_merges','center_error','boundary_error','mask_iou','area_relative_error')},
      independent_metrics_reason='No frozen independent human/user-verified test regions have been supplied or sealed',
      cross_panel_generalization=None,elapsed_seconds=time.perf_counter()-start)
    write_json(args.output,result);print(json.dumps(result),flush=True);return result

def compare_runs(args):
    reports=[json.loads(Path(p).read_text(encoding='utf-8')) for p in args.reports]
    result=dict(reports=[dict(path=str(Path(p).resolve()),sha256=sha256(p),content=r) for p,r in zip(args.reports,reports)],
      winner=None,reason='Compare actual evidence and identical evaluation scope; no automatic winner from pseudo agreement')
    write_json(args.output,result);return result
