from __future__ import annotations
import json,time
from pathlib import Path
import numpy as np
import torch
from .common import HEADS,sha256,write_json
from .model import load_checkpoint,ProbabilityWrapper

def export_onnx(args):
    import onnx,onnxruntime as ort
    start=time.perf_counter();torch.set_num_threads(args.threads)
    model,checkpoint=load_checkpoint(args.checkpoint);wrapper=ProbabilityWrapper(model).eval()
    out=Path(args.out_dir);out.mkdir(parents=True,exist_ok=True)
    # Use a real photograph-derived tensor for parity, no synthetic answer masks.
    if not args.image:raise ValueError('--image is required for real-photo backend comparison')
    from .inference import read_rgb_source
    rgb,input_source_hash=read_rgb_source(args.image);size=args.tile_size
    patch=rgb[:size,:size]
    patch=np.pad(patch,((0,size-patch.shape[0]),(0,size-patch.shape[1]),(0,0)),mode='edge')
    x=torch.from_numpy(patch.transpose(2,0,1)[None].copy()).float()/255.
    names=['prob_'+h for h in HEADS]
    # Fixed spatial patch dimensions deliberately simplify portable browser ops.
    torch.onnx.export(wrapper,(x,),out/'model.onnx',input_names=['rgb'],output_names=names,
      opset_version=18,dynamo=True,external_data=False)
    onnx.checker.check_model(str(out/'model.onnx'))
    session=ort.InferenceSession(str(out/'model.onnx'),providers=['CPUExecutionProvider'])
    with torch.inference_mode():ref=[y.numpy() for y in wrapper(x)]
    actual=session.run(None,{'rgb':x.numpy()});comparison={}
    for name,a,b in zip(names,ref,actual):
        err=np.abs(a-b);comparison[name]=dict(max_abs=float(err.max()),mean_abs=float(err.mean()),threshold_disagreements=int(np.count_nonzero((a>=.5)!=(b>=.5))),pixels=a.size)
        if err.max()>2e-4:raise RuntimeError('ONNX parity exceeds declared 2e-4 tolerance')
    x.numpy().astype('<f4').tofile(out/'parity_input.f32')
    for name,a in zip(names,ref):a.astype('<f4').tofile(out/(name+'_torch.f32'))
    info=dict(checkpoint_sha256=checkpoint['_loaded_checkpoint_sha256'],trainedSteps=checkpoint['trainedSteps'],training_policy=checkpoint['training_policy'],
      dataVersion=checkpoint['dataVersion'],architecture=checkpoint['architecture'],onnx_sha256=sha256(out/'model.onnx'),
      onnx_bytes=(out/'model.onnx').stat().st_size,input_name='rgb',input_shape=list(x.shape),input_normalization='uint8_rgb_div255',
      outputs=names,opset=18,python_onnxruntime=ort.__version__,onnx_version=onnx.__version__,
      comparison=comparison,tolerance=2e-4,source_image_sha256=input_source_hash,elapsed_seconds=time.perf_counter()-start,
      browser_wasm_result=None,math_compatibility=checkpoint['math_compatibility'],label_contract=checkpoint['label_contract'],
      heads_semantics=dict(center='object-center/existence heatmap',foreground='complete outer target foreground probability',boundary='visible outer boundary probability'),
      normalization='RGB float32 / 255, no whole-image resize',physical_roles='unknown; not predicted',probabilities_calibrated=False,
      restriction='Diagnostic model; not validated for measurement or cross-panel accuracy')
    package={k:checkpoint[k] for k in ('architecture','label_contract','input_normalization','model','trainedSteps','training_policy','dataVersion','math_compatibility','heads','training_scope')}
    package['source_training_checkpoint_sha256']=checkpoint['_loaded_checkpoint_sha256'];package['training_resume_supported']=False
    package['source_training_dataset_sha256']=checkpoint.get('dataset_sha256')
    torch.save(package,out/'inference_weights.pt')
    info['inference_weights_sha256']=sha256(out/'inference_weights.pt');info['inference_weights_bytes']=(out/'inference_weights.pt').stat().st_size
    write_json(out/'model_manifest.json',info);print(json.dumps(info),flush=True);return info
