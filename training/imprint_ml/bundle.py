"""Build a local-only portable source/candidate archive, without photos or stores.

Run: python -m imprint_ml.bundle --output imprint_ml/model_packages/NAME.zip
Add --include-models to include the explicitly diagnostic v4 weights/ONNX.
The recipient creates their own isolated Python environment; none is copied.
"""
from __future__ import annotations
import argparse,hashlib,json,zipfile
from pathlib import Path

ROOT=Path(__file__).resolve().parent.parent
ML=ROOT/'imprint_ml'
def digest(blob):return hashlib.sha256(blob).hexdigest()

def static_resources(folder,suffixes,*,names=()):
    result=set()
    for p in folder.rglob('*'):
        if not p.is_file()or '__pycache__'in p.parts:continue
        if p.suffix.lower()not in suffixes and p.name not in names:
            raise ValueError('Unexpected resource type; do not silently bundle private inputs: '+str(p))
        result.add(p)
    return result

def collect(include_models):
    paths=set(ML.glob('*.py'))|set(ML.glob('*.md'))|set(ML.glob('requirements*.txt'))
    paths|={p for p in (ROOT/'.gitignore',ML/'.gitignore',ML/'data/.gitignore')if p.is_file()}
    paths|=static_resources(ML/'web',{'.html','.js','.css','.md'})
    paths|=static_resources(ML/'classic_reference',{'.py','.json','.md'})
    for folder,names in {'data':('__init__.py','prepare_dataset.py','image_sources.py'),
                         'contracts':('__init__.py','annotations.py','predictions.py','INSTANCE_EVALUATION.md')}.items():
        paths|={ML/folder/n for n in names}
    paths.add(ML/'experiments/run_fixed_case.py')
    paths.add(ROOT/'web_static/jpeg-source.js')
    paths|=static_resources(ROOT/'web_static/vendor/jpeg',{'.js','.json','.wasm'},names={'LICENSE'})
    evidence=[ML/'tests/actual_cua_revision9_completion_receipt.json',ML/'tests/actual_cua_three_originals_receipt.json',
        ML/'experiments/final_delivery/INDEPENDENT_AUDIT_zh.md',ML/'experiments/final_delivery/independent_audit_v4.json']
    paths|={p for p in evidence if p.is_file()}
    if include_models:
        train=ML/'experiments/development_cpu_v4_audited256'
        paths|={train/n for n in ('last.pt','training_report.json','config.json','train.jsonl','loss_curve.png')}
        paths|={train/'source_snapshot'/n for n in ('training.py','model.py','common.py')}
        model=ML/'browser_runtime/model_v4'
        paths|={model/n for n in ('model.onnx','inference_weights.pt','model_manifest.json','package_receipt.json')}
        actual=digest((train/'last.pt').read_bytes())
        report=json.loads((train/'training_report.json').read_text('utf8'))
        if actual!=report['checkpoint_sha256'] or report['trainedSteps']!=500:
            raise ValueError('The declared real 500-step diagnostic checkpoint changed')
        exported=json.loads((model/'model_manifest.json').read_text('utf8'))
        if exported['checkpoint_sha256']!=actual or exported['trainedSteps']!=500:
            raise ValueError('Export metadata does not bind the packaged trained checkpoint')
        for filename,key in [('model.onnx','onnx'),('inference_weights.pt','inference_weights')]:
            resource=model/filename
            if digest(resource.read_bytes())!=exported[key+'_sha256']or resource.stat().st_size!=exported[key+'_bytes']:
                raise ValueError('Packaged inference resource drifted: '+filename)
        receipt=json.loads((model/'package_receipt.json').read_text('utf8'))
        if receipt['promoted']or receipt['formal_default']!='classic':raise ValueError('Do not promote diagnostic weights while packaging')
        if receipt['browser_actual_receipt']['model_sha256']!=actual:raise ValueError('Actual browser receipt belongs to another checkpoint')
    for p in paths:
        if not p.resolve().is_relative_to(ROOT)or not p.is_file():raise ValueError('Missing/outside package resource: '+str(p))
    return sorted(paths)

STARTER='''@echo off
chcp 65001 >nul
setlocal
set "PYTHONUTF8=1"
set "PYTHONIOENCODING=utf-8"
cd /d "%~dp0"
if not exist ".venv-imprint-ml\\Scripts\\python.exe" (
  echo Create the isolated environment first. See START_HERE_zh.md.
  pause
  exit /b 1
)
".venv-imprint-ml\\Scripts\\python.exe" -m imprint_ml.launch %*
if errorlevel 1 pause
'''
START_HERE='''# 本地学习候选包

解压到一个普通本地文件夹。在该文件夹用 Python 3.14 创建环境：

```powershell
python -m venv .venv-imprint-ml
.\\.venv-imprint-ml\\Scripts\\python.exe -m pip install -r imprint_ml/requirements-training-lock.txt
.\\run_imprint_learning.bat
```

这是需要 NumPy/Pillow/PyTorch/SciPy/OpenCV/Shapely 的独立本地学习环境，
不是旧的“只需标准库”的浏览器预处理启动包；没有复制虚拟环境或新增 EXE。
浏览器打开控制台打印的 localhost 地址。默认英文，日文/中文可选。
导入原始 JPEG/PNG；运行 Classic reference 或显式选择本地已训练候选运行 Hybrid。
照片、标注和任务写入本包内新建的 imprint_ml/local_data，不上传外部服务。

包中若含 development_cpu_v4_audited256/last.pt，是实际500次更新的伪标签
诊断模型，不是跨板验证合格的正式模型。Classic 仍是正式默认；源存在与完整
外缘确认分开。未知外缘不应给正式面积或实例标签。

不包含原始照片、人工标注、旧local_data、registry、训练NPZ或虚拟环境。
主README中的原工作机实验路径/三图结果不会凭空在新电脑出现。训练新模型
需要先导入原图并完成可追踪标注、导出新的数据清单；没有有效监督会拒绝训练。
包含的历史配置/日志和模型元数据保留原出处，里面的绝对路径不是新机器配置。
fixed_compare需要用户自己提供完整的source case；日常native_process不需要case。

更详细命令见 imprint_ml/README_zh.md 和 imprint_ml/NATIVE_PROCESS_zh.md。
manifest记录包内每个文件的SHA，不含任何原始图片输入；实际原工作机完整结果
另保留在项目工作区。请不要把本候选包称为已通过任意照片零错误检测。
'''

def main(argv=None):
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--output',type=Path,required=True);p.add_argument('--include-models',action='store_true');a=p.parse_args(argv)
    out=a.output.resolve()
    if not out.is_relative_to(ROOT)or out.suffix.lower()!='.zip':raise ValueError('Output must be a ZIP inside the current preprocessor project')
    if out.exists():raise ValueError('Use a new archive path; existing deliveries are preserved')
    out.parent.mkdir(parents=True,exist_ok=True)
    entries={p.relative_to(ROOT).as_posix():p.read_bytes()for p in collect(a.include_models)}
    entries['run_imprint_learning.bat']=STARTER.replace('\n','\r\n').encode('utf8')
    entries['START_HERE_zh.md']=START_HERE.encode('utf8')
    manifest=dict(scope='Local experimental source/model package; no raw photos, annotations, datasets or virtual environment',
        model_included=a.include_models,formal_default='classic',neural_promoted=False,
        files=[dict(path=n,bytes=len(v),sha256=digest(v))for n,v in sorted(entries.items())])
    entries['bundle_manifest.json']=json.dumps(manifest,ensure_ascii=False,indent=2).encode('utf8')
    with zipfile.ZipFile(out,'x',compression=zipfile.ZIP_DEFLATED,compresslevel=6)as z:
        for name,data in sorted(entries.items()):z.writestr(name,data)
    with zipfile.ZipFile(out)as z:
        if z.testzip()is not None:raise ValueError('Archive CRC verification failed')
        if any(digest(z.read(row['path']))!=row['sha256']for row in manifest['files']):raise ValueError('Archive file SHA verification failed')
    receipt=dict(archive=str(out),archive_sha256=digest(out.read_bytes()),bytes=out.stat().st_size,
        entries=len(entries),manifest_verified=True,contains_original_photos=False,contains_virtual_environment=False,
        model_included=a.include_models,formal_default='classic')
    out.with_suffix('.receipt.json').write_text(json.dumps(receipt,indent=2),'utf8')
    print(json.dumps(receipt));return receipt

if __name__=='__main__':main()
