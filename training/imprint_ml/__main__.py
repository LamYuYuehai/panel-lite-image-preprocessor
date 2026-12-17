from __future__ import annotations
import argparse,json,sys

def main(argv=None):
    # ONNX exporter prints Unicode status marks even on Chinese Windows consoles.
    for stream in (sys.stdout,sys.stderr):
        if hasattr(stream,'reconfigure'):stream.reconfigure(encoding='utf-8',errors='replace')
    argv=list(sys.argv[1:] if argv is None else argv)
    # Keep the daily original-image runner's full argument contract in one place.
    if argv and argv[0]=='native_process':
        from .native_process import main as native_process
        return native_process(argv[1:])
    if argv and argv[0]=='source_search':
        from .source_proposals import main as source_search
        return source_search(argv[1:])
    if argv and argv[0] in ('prepare_classifier','train_classifier','predict_classifier','export_classifier','classifier_select'):
        from .classification import main as classification
        return classification(argv)
    p=argparse.ArgumentParser(description='Local Imprint learning loop; no cloud service or LLM API')
    sub=p.add_subparsers(dest='operation',required=True)
    sub.add_parser('native_process',help='Process the immutable original with Classic or a trained Hybrid candidate')
    q=sub.add_parser('prepare_dataset');q.add_argument('--manifest',required=True);q.add_argument('--annotations');q.add_argument('--output',required=True);q.add_argument('--patch-size',type=int,default=256);q.add_argument('--policy',default='pseudo_diagnostic')
    q=sub.add_parser('train');q.add_argument('--dataset',required=True);q.add_argument('--run-dir',required=True);q.add_argument('--steps',type=int,default=200);q.add_argument('--batch-size',type=int,default=2);q.add_argument('--patch-size',type=int,default=128);q.add_argument('--seed',type=int,default=20261212);q.add_argument('--threads',type=int,default=4);q.add_argument('--learning-rate',type=float,default=.001);q.add_argument('--device',choices=['cpu','cuda'],default='cpu');init=q.add_mutually_exclusive_group();init.add_argument('--resume');init.add_argument('--init-checkpoint');q.add_argument('--no-augment',action='store_true');q.add_argument('--loss-style',choices=['pixel_mean_v1','valid_image_mean_v2','center_localization_v3'],default='valid_image_mean_v2')
    q=sub.add_parser('predict');q.add_argument('--checkpoint',required=True);q.add_argument('--image',required=True);q.add_argument('--out-dir',required=True);q.add_argument('--tile-size',type=int,default=256);q.add_argument('--overlap',type=float,default=.5);q.add_argument('--batch-size',type=int,default=4);q.add_argument('--threads',type=int,default=4)
    q=sub.add_parser('evaluate');q.add_argument('--checkpoint',required=True);q.add_argument('--dataset',required=True);q.add_argument('--output',required=True);q.add_argument('--threads',type=int,default=4)
    q=sub.add_parser('export_onnx');q.add_argument('--checkpoint',required=True);q.add_argument('--out-dir',required=True);q.add_argument('--image',required=True);q.add_argument('--tile-size',type=int,default=256);q.add_argument('--threads',type=int,default=4)
    q=sub.add_parser('export_segmentation_review',help='Export a trained U-Net and manifest for the browser candidate review workspace');q.add_argument('--checkpoint',required=True);q.add_argument('--image',required=True);q.add_argument('--output',required=True);q.add_argument('--tile-size',type=int,default=256);q.add_argument('--overlap',type=int);q.add_argument('--threads',type=int,default=2);q.add_argument('--expected-image-sha256')
    q=sub.add_parser('compare_runs');q.add_argument('--reports',nargs='+',required=True);q.add_argument('--output',required=True)
    q=sub.add_parser('model_select');q.add_argument('--registry',required=True);q.add_argument('--checkpoint');q.add_argument('--classic',action='store_true');q.add_argument('--rollback',action='store_true')
    q=sub.add_parser('fixed_compare');q.add_argument('--case',required=True);q.add_argument('--out',required=True);q.add_argument('--probabilities');q.add_argument('--neural-weight',type=float,default=1.);q.add_argument('--classic-image-weight',type=float,default=1.)
    q=sub.add_parser('evaluate_instances');q.add_argument('--predictions',required=True);q.add_argument('--annotation',required=True);q.add_argument('--manifest');q.add_argument('--training-manifest');q.add_argument('--matching-rules');q.add_argument('--output',required=True)
    q=sub.add_parser('serve');q.add_argument('--port',type=int,default=9010);q.add_argument('--data-dir');q.add_argument('--ml-python')
    a=p.parse_args(argv)
    if a.operation=='prepare_dataset':
        from .data.prepare_dataset import prepare_dataset
        return prepare_dataset(a.manifest,a.annotations,a.output,a.patch_size,a.policy)
    if a.operation=='train':
        from .training import train
        if not 1<=a.steps<=1000000 or not 1<=a.batch_size<=64: p.error('Invalid steps/batch size')
        return train(a)
    if a.operation=='predict':
        from .inference import predict
        return predict(a)
    if a.operation in ('evaluate','compare_runs'):
        from . import evaluation
        return getattr(evaluation,a.operation)(a)
    if a.operation=='export_onnx':
        from .onnx_export import export_onnx
        return export_onnx(a)
    if a.operation=='export_segmentation_review':
        from .export_segmentation_review import export_review
        report=export_review(a.checkpoint,a.image,a.output,tile_size=a.tile_size,overlap=a.overlap,threads=a.threads,expected_image_sha256=a.expected_image_sha256)
        print(json.dumps(dict(ok=True,model_id=report['model_id'],onnx_sha256=report['onnx_sha256'],training_policy=report['training_policy'],boundary_definition=report['boundary_definition'],independent_accuracy=None),ensure_ascii=False))
        return report
    if a.operation=='serve':
        from .server import main as serve
        argv=['--port',str(a.port)]
        if a.data_dir:argv+=['--data-dir',a.data_dir]
        if a.ml_python:argv+=['--ml-python',a.ml_python]
        return serve(argv)
    if a.operation=='model_select':
        from .registry import select_model,rollback_model
        result=rollback_model(a.registry) if a.rollback else select_model(a.registry,a.checkpoint,a.classic)
        print(json.dumps(result));return result
    if a.operation=='fixed_compare':
        from .experiments.run_fixed_case import run
        return run(a)
    if a.operation=='evaluate_instances':
        from .evaluate_instances import main as evaluate
        forward=['--predictions',a.predictions,'--annotation',a.annotation,'--output',a.output]
        if a.manifest:forward+=['--manifest',a.manifest]
        if a.training_manifest:forward+=['--training-manifest',a.training_manifest]
        if a.matching_rules:forward+=['--matching-rules',a.matching_rules]
        return evaluate(forward)

if __name__=='__main__':main()
