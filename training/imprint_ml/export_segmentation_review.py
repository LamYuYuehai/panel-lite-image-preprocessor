"""Export a genuinely trained ImprintUNet for the local browser review workspace.

Run from the training package:
  python -m imprint_ml.export_segmentation_review --checkpoint run/best.pt \
    --image example.jpg --output segmentation_export

The output contains ONNX and public metadata only. No source image, annotation,
optimizer, executable pickle, or claimed independent accuracy is exported.
"""
from __future__ import annotations
import argparse
import hashlib
import json
import re
import tempfile
from pathlib import Path

import numpy as np
import torch

from .common import HEADS, ARCHITECTURE
from .inference import read_rgb_source
from .model import load_checkpoint, ProbabilityWrapper

SCHEMA = "imprint-segmentation-review-v1"
BOUNDARIES = ("outer_visible_including_dark_ring", "unverified_or_mixed")


def _sha(blob: bytes) -> str:
    return hashlib.sha256(blob).hexdigest()


def _clean_protobuf(message):
    """Remove incidental doc strings and metadata, not graph operations or weights."""
    for field, value in list(message.ListFields()):
        if field.name in ("doc_string", "metadata_props"):
            message.ClearField(field.name)
        elif field.type == field.TYPE_MESSAGE:
            if field.is_repeated:
                for child in value:
                    _clean_protobuf(child)
            else:
                _clean_protobuf(value)


def export_review(checkpoint_path, image_path, output_dir, *, tile_size=256,
                  overlap=None, threads=2, boundary_definition=None,
                  expected_image_sha256=None):
    import onnx
    import onnxruntime as ort
    if type(tile_size) is not int or not 64 <= tile_size <= 512 or tile_size % 8:
        raise ValueError("tile_size must be a multiple of 8 from 64 to 512")
    overlap = tile_size // 2 if overlap is None else overlap
    if type(overlap) is not int or not 8 <= overlap < tile_size:
        raise ValueError("overlap must be 8 .. tile_size-1 pixels")
    if type(threads) is not int or not 1 <= threads <= 16:
        raise ValueError("threads must be 1 .. 16")
    if boundary_definition is not None and boundary_definition not in BOUNDARIES:
        raise ValueError("Unknown boundary definition")
    if expected_image_sha256 is not None and not re.fullmatch(r"[0-9a-f]{64}", str(expected_image_sha256)):
        raise ValueError("expected_image_sha256 must be a lowercase SHA-256 digest")
    torch.set_num_threads(threads)
    model, checkpoint = load_checkpoint(checkpoint_path)
    scope = checkpoint.get("training_scope")
    if not isinstance(scope, str) or not scope or re.search(r"synthetic_contract_only|random|untrained", scope, re.I):
        raise ValueError("A real training provenance scope is required; test weights cannot be exported")
    policy = checkpoint["training_policy"]
    target = boundary_definition or checkpoint.get("boundary_definition", "unverified_or_mixed")
    if target not in BOUNDARIES:
        target = "unverified_or_mixed"
    declaration_source = "operator_declaration" if boundary_definition is not None else (
        "checkpoint_metadata" if "boundary_definition" in checkpoint else "not_recorded")
    # Checkpoint loading alone establishes no guarantee about the annotation.
    # A declared target is preserved separately from independent validation.
    # read_rgb_source hashes the same immutable byte buffer it decodes. A workflow
    # can therefore bind parity to its frozen original without exporting the photo.
    rgb, source_sha256 = read_rgb_source(image_path)
    if expected_image_sha256 is not None and source_sha256 != expected_image_sha256:
        raise ValueError("Parity image differs from the frozen training snapshot")
    if rgb.dtype != np.uint8 or rgb.ndim != 3 or rgb.shape[2] != 3 or min(rgb.shape[:2]) < 1:
        raise ValueError("A real readable RGB image is required for backend parity")
    h,w = rgb.shape[:2]
    patches=[]
    for x,y in ((0,0),(max(0,(w-tile_size)//2),max(0,(h-tile_size)//2)),(max(0,w-tile_size),max(0,h-tile_size))):
        a=rgb[y:min(y+tile_size,h),x:min(x+tile_size,w)]
        mode="reflect" if min(a.shape[:2])>1 else "edge"
        a=np.pad(a,((0,tile_size-a.shape[0]),(0,tile_size-a.shape[1]),(0,0)),mode=mode)
        patches.append(a.transpose(2,0,1)[None].astype(np.float32)/255)
    wrapper=ProbabilityWrapper(model).eval()
    output=Path(output_dir)
    if output.exists() and any(output.iterdir()):
        raise ValueError("Output folder must be new or empty; existing model packages are not overwritten")
    output.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="imprint_seg_export_") as temporary:
        path=Path(temporary)/"model.onnx"
        tensor=torch.from_numpy(patches[0])
        torch.onnx.export(wrapper,(tensor,),str(path),input_names=["rgb"],
                          output_names=["prob_"+h for h in HEADS],opset_version=18,
                          dynamo=False,external_data=False)
        graph=onnx.load(path)
        _clean_protobuf(graph)
        onnx.checker.check_model(graph)
        onnx.save(graph,path)
        options=ort.SessionOptions();options.intra_op_num_threads=threads;options.inter_op_num_threads=1
        session=ort.InferenceSession(str(path),sess_options=options,providers=["CPUExecutionProvider"])
        rows=[]
        for index,patch in enumerate(patches):
            with torch.inference_mode():reference=[a.numpy() for a in wrapper(torch.from_numpy(patch))]
            actual=session.run(["prob_"+h for h in HEADS],{"rgb":patch})
            errors={}
            for head,a,b in zip(HEADS,reference,actual):
                if b.shape!=(1,1,tile_size,tile_size) or not np.isfinite(b).all() or b.min()<0 or b.max()>1:
                    raise ValueError("ONNX probability tensor contract failed")
                error=np.abs(a-b)
                errors[head]={"max_abs":float(error.max()),"mean_abs":float(error.mean())}
                if error.max()>2e-4:
                    raise ValueError("Native PyTorch/ONNX mismatch exceeds 2e-4")
            rows.append({"patch":index,"heads":errors})
        raw=path.read_bytes()
        if len(raw)>134217728:
            raise ValueError("Model exceeds the browser package size limit")
        floats=sum(int(np.prod(x.dims)) for x in graph.graph.initializer if x.data_type==onnx.TensorProto.FLOAT)
        model_id="imprint-unet-review-"+checkpoint["_loaded_checkpoint_sha256"][:12]
        info={"schema_version":SCHEMA,"model_id":model_id,"architecture":ARCHITECTURE,
              "weights":"model.onnx","onnx_sha256":_sha(raw),"onnx_bytes":len(raw),
              "checkpoint_sha256":checkpoint["_loaded_checkpoint_sha256"],
              "trained_steps":checkpoint["trainedSteps"],"training_policy":policy,"training_scope":scope,
              "test_only":False,"diagnostic_only":True,"auto_accept_geometry":False,
              "boundary_definition":target,"boundary_definition_source":declaration_source,
              "heads":list(HEADS),"outputs":{h:"prob_"+h for h in HEADS},
              "input_name":"rgb","input_shape":[1,3,tile_size,tile_size],"input_layout":"NCHW",
              "input_normalization":"uint8_rgb_div255","tile_size":tile_size,"overlap":overlap,
              "output_shape":[1,1,tile_size,tile_size],"output_transform":"sigmoid_in_graph",
              "native_resolution":True,"padding":"reflect_or_edge","blending":"positive_floor_Hann_0.02",
              "probabilities_calibrated":False,"independent_accuracy":None,
              "parameters":sum(p.numel() for p in model.parameters()),"float_initializer_values":floats,
              "convolution_modules":17,"longest_output_path_convolutions":15,
              "opset":18,"export_runtime":{"torch":str(torch.__version__),"onnx":onnx.__version__,"onnxruntime":ort.__version__},
              "parity":{"passed":True,"max_abs":max(v["max_abs"] for r in rows for v in r["heads"].values()),
                        "tolerance":2e-4,"patch_count":len(rows),"scope":"same real-image tensors; numerical parity is not accuracy",
                        "frozen_source_binding_verified":expected_image_sha256 is not None, "details":rows},
              "private_source_files_included":False,"training_resume_supported":False,
              "label_policy":"Keep unreviewed pixels ignored. Class-only and center-only labels cannot certify outer boundaries.",
              "restriction":"Candidate masks only; human review and independent photo validation are required before measurement."}
        (output/"model.onnx").write_bytes(raw)
        (output/"segmentation-manifest.json").write_text(json.dumps(info,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
        (output/"README.txt").write_text(
            "Local Training creates this segmentation_review folder when ONNX export is enabled.\n"
            "Download segmentation-manifest.json and model.onnx from the training task artifacts.\n"
            "Open tools/preprocessor/seg-review.html through the running website.\n"
            "Use '2 - Import trained model' and select those two files together.\n"
            "Use a rectified, native-resolution RGB image without overlays.\n"
            "Match the training ROI and pixel scale; this page does not correct perspective.\n"
            "This package is diagnostic. It does not change Classic geometry or manual labels.\n"
            "The outer-boundary declaration is not an independent accuracy result.\n"
            "Original photos and annotations are not included.\n\n"
            "中文：本地训练开启 ONNX 导出后，从任务产物下载 segmentation_review 文件夹中的\n"
            "segmentation-manifest.json 与 model.onnx。在神经网络分割复核页面的第 2 步同时选择这两个文件，\n"
            "再导入与训练像素尺度一致、不带轮廓覆盖的校正彩色图，运行候选。结果仍需人工复核。\n\n"
            "日本語：ONNX出力を有効にして学習した後、segmentation_review 内の\n"
            "segmentation-manifest.json と model.onnx をタスク成果物から取得します。\n"
            "分割確認ページの手順2で両方を選択し、学習時の画素スケールに合う補正済みRGB画像で実行します。\n"
            "結果は確認が必要な候補です。\n",encoding="utf-8")
    return info


def main(argv=None):
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--checkpoint",required=True)
    p.add_argument("--image",required=True)
    p.add_argument("--output",required=True)
    p.add_argument("--tile-size",type=int,default=256)
    p.add_argument("--overlap",type=int)
    p.add_argument("--threads",type=int,default=2)
    p.add_argument("--expected-image-sha256",help="Bind parity to the encoded original in the frozen training snapshot")
    p.add_argument("--boundary-definition",choices=BOUNDARIES,
                   help="Explicit operator declaration; default uses checkpoint metadata, else unverified")
    a=p.parse_args(argv)
    report=export_review(a.checkpoint,a.image,a.output,tile_size=a.tile_size,overlap=a.overlap,
                         threads=a.threads,boundary_definition=a.boundary_definition,
                         expected_image_sha256=a.expected_image_sha256)
    print(json.dumps({"ok":True,"model_id":report["model_id"],"onnx_sha256":report["onnx_sha256"],
                      "training_policy":report["training_policy"],"boundary_definition":report["boundary_definition"],
                      "independent_accuracy":None},ensure_ascii=False))
    return report


if __name__=="__main__":main()
