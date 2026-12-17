# Imprint 本地学习闭环（开发候选）

此模块在现有 Image Preprocessor 内独立开发。原 Classic 默认路径、Studio V5 和其他项目 HTML 不改动。程序把照片、标注、权重和任务日志写入配置的本地目录；没有实现云上传、LLM API 或团队账户。

**目前模型是伪标签诊断实验。不能据此声称无漏检、无误拟合或跨板泛化。** 三张开发照片同属保守分组 `unknownSamePanel/development`。当前没有独立封存、人工确认的新板测试集。Classic 仍为正式默认；选择学习模型只选择本地诊断候选。

## 打开标注及训练页面

双击项目根目录 `run_imprint_learning.bat`，浏览器打开控制台打印的本机地址（优先 9031，端口已被其他数据仓占用时自动选 9033–9036）。启动器只复用同一数据仓的服务。页面默认英文，可切换日文、中文。它是独立本地服务，不是 GitHub Pages 上的训练器。默认数据仓为 `imprint_ml/local_data`；关闭该控制台停止服务。

1. 导入原始照片。可直接点击 **Run Classic reference**，或明确选择已训练模型后点击 **Run Hybrid candidate**。任务从原始文件重新开始；完成后可导入本次候选。已有候选也能单独导入，但必须校验原图来源；候选为 `algorithm_pseudo`，导入照片本身不会启动训练。
2. 放大一个局部，修正中心、完整外缘、内部主体或可见的局部开放弧段。无法观察的位置标 unknown/ignore，不用连线补面积。
3. 局部“完整审核区域”必须把该区域每个可见对象和真实背景都交代清楚。不要把算法没找到的地方自动标成真实缺印。
4. 保存版本。只有实际审核者明确确认后才记录 `human_verified`；Codex 的视觉检查属于 `agent_reviewed`。
5. 导出数据清单，准备数据，训练，查看实际日志，再推理与旧模型比较。模型选择和回退均为显式操作。回退到 Classic 会清除下一次任务的模型选择，已完成结果与标注历史仍保留。

## 单独安装环境

不要将 PyTorch 塞入生产 Pyodide，也不要替换旧 `.venv-reference`。在项目目录用可用的 Python 3.14 执行：

```powershell
python -m venv .venv-imprint-ml
.\.venv-imprint-ml\Scripts\python.exe -m pip install -r imprint_ml/requirements-training-lock.txt
```

此工作机已实测 Python 3.14.5、PyTorch 2.15.0+cpu、NumPy 2.5.5、Pillow 13.0.0、ONNX 1.23.2、ONNX Runtime Python 1.32.0。未检测到可用 CUDA，首轮实测使用 CPU。完整锁文件另含 Hybrid 所需的 SciPy/OpenCV/Shapely。旧“仅标准库启动浏览器”包与本训练环境用途不同。

## 实际可运行的 CLI

下列命令在项目根目录执行，`$ml` 仅为当前 PowerShell 窗口变量。

```powershell
$ml = '.\.venv-imprint-ml\Scripts\python.exe'
& $ml -m imprint_ml prepare_dataset --manifest imprint_ml/data/development/manifest.json --output imprint_ml/experiments/my_dataset --patch-size 256 --policy pseudo_diagnostic
& $ml -m imprint_ml train --dataset imprint_ml/experiments/my_dataset/index.json --run-dir imprint_ml/experiments/my_run --steps 500 --batch-size 2 --patch-size 256 --threads 4 --loss-style valid_image_mean_v2
& $ml -m imprint_ml predict --checkpoint imprint_ml/experiments/my_run/last.pt --image validation/multiview_20261212/inputs/photo2.png --out-dir imprint_ml/experiments/my_predictions --tile-size 256 --overlap .5
& $ml -m imprint_ml evaluate --checkpoint imprint_ml/experiments/my_run/last.pt --dataset imprint_ml/experiments/my_dataset/index.json --output imprint_ml/experiments/my_run/evaluation.json
& $ml -m imprint_ml export_onnx --checkpoint imprint_ml/experiments/my_run/last.pt --image validation/multiview_20261212/inputs/photo2.png --out-dir imprint_ml/experiments/my_onnx --tile-size 128
& $ml -m imprint_ml compare_runs --reports imprint_ml/experiments/my_run/evaluation.json imprint_ml/experiments/development_cpu_v1/development_evaluation.json --output imprint_ml/experiments/comparison.json
& $ml -m imprint_ml model_select --registry imprint_ml/local_data/models.json --checkpoint imprint_ml/experiments/my_run/last.pt
& $ml -m imprint_ml model_select --registry imprint_ml/local_data/models.json --rollback
& $ml -m imprint_ml model_select --registry imprint_ml/local_data/models.json --classic
```

重跑训练请换 `--run-dir`，不会悄悄覆盖已存在 checkpoint。继续训练必须给 `--resume`，架构、标签定义、归一化与损失口径需兼容。旧 v1 像素平均实验续训还需 `--loss-style pixel_mean_v1`。checkpoint 包括 optimizer 与 RNG；`last.pt` 用于继续训练，`best.pt` 只按明确的开发集目标选取，不能称为独立测试最优。

上述内置数据是可重跑的**伪标签诊断实验**。真实纠错后请使用网页导出的新 manifest 与 `verified_supervision` 策略。当前没有人类确认标签，严格策略会跳过这些未确认候选，而不会产生全背景训练样本。新板的封存测试行不会被训练器加载为训练张量。

直接处理新照片无需 Codex 创建 case 文件：

```powershell
& $ml -m imprint_ml native_process --image 'C:\Pictures\new_photo.jpg' --out-dir imprint_ml/experiments/new_classic --engine classic
& $ml -m imprint_ml native_process --image 'C:\Pictures\new_photo.jpg' --out-dir imprint_ml/experiments/new_hybrid --engine hybrid --checkpoint imprint_ml/experiments/development_cpu_v4_audited256/last.pt
```

每次用不存在的输出目录。可传 ROI/参数 JSON，严格模式用 `--strict-model`；默认模型缺失或不兼容会记录原因并明确回退 Classic。完整参数、状态和产物说明见 [NATIVE_PROCESS_zh.md](NATIVE_PROCESS_zh.md)。通用入口使用独立打包的 RC6 1.4.5 参考核；这没有升级原安装生产网页，也没有把未验收候选发布到线上。

每个头拥有自己的有效掩膜。未审、遮挡、未知、截断与填充区域不自动设为负例；没有监督的 batch 跳过。完整前景只来自明确口径的完整轮廓；本次算法候选只在 `pseudo_diagnostic` 策略下使用。训练日志记录实际有效像素、损失、优化器步数、参数哈希和耗时。

## 模型与坐标

共享编码器 U-Net，24/48/96/192 通道、三个下采样层，**1,097,715 参数**，RGB/255 输入。三个 logits 头为 center、foreground、boundary；推理输出 `prob_center/prob_foreground/prob_boundary`，均为连续 float32 概率，未经概率校准。没有虚构反光/物理角色分类头。

整图采用原像素重叠滑窗、反射边缘填充和正下限 Hann 权重融合，不缩成小图。输出保留唯一矫正坐标系、整数像素中心约定、H/H_inverse、crop 和哈希。当前整图实验使用 upright 全图 identity ROI；这不等于物理板面已经标定为正方形。无物理标尺不输出物理测量单位。

固定中心 A/B/C 适配器位于 `classic_bridge.py`、`hybrid.py`。A 使用哈希锁定的 RC6 数学源，B 是学习概率及最小后处理诊断，C 只将学习证据加入 Joint 图像代价，保留同一中心/尺度/邻居分界/几何检查。完整拟合阶段与单独 Joint 核对照的 scope 分开记录。已有 Native 亮主体分支未调用 Joint 时，会记录实际覆盖，不谎称已用神经网络。

网络高概率不自动成为正式实例。外缘未确认的对象保留稳定 ID、位置和开放弧段，`finalArea=null`，不进入 accepted mask/instance labels。学习概率 PNG 均冠以 `diagnostic_`，不是正式选择 mask。真实凹口、局部 U 形不补成圆或强行闭合。

## 本轮证据

- `experiments/m0_inventory/inventory.json`：安装版本、最新冻结 RC6、任务与源码哈希。
- `data/development128/prepared/index.json`：26 个真实照片 patch；三图同板开发分组；逐头 ignore。
- `experiments/overfit_cpu_v1/`：真实单 patch 拟合，80 次更新，链路验证。
- `experiments/development_cpu_v1/`：首轮 400 次真实更新、日志、曲线、checkpoint、三图原尺寸重载预测。
- `experiments/development_cpu_v2_imagebalanced/`：针对稀疏负例淹没问题的每图等权控制实验，另存，不覆盖 v1。
- `experiments/development_cpu_v3_scale256/`：从 v2 续训 200 次、累计 600 次更新。窗口扩大至 256，增加温和模糊/压缩增强；这些共同变化不称为单变量消融。
- `experiments/development_cpu_v4_audited256/`：当前固定诊断模型。从固定种子重新初始化，256 像素窗口、500 次真实更新、350.93 秒 CPU 训练；修复来源/SHA/头口径检查和增强饱和区 ignore。checkpoint SHA-256 为 `58d1aff944e1415dd0ffe0a33c3dc89a7efc3d1f1091ff371b414eb96b1f4bac`。
- v1–v3 是真实训练的历史实验，但含旧增强信息丢失区域未同步 ignore 的问题。保留用于追溯，不作为当前推荐模型。
- `experiments/overfit_audited_v4_chain/`：修复后另做 600 次单 patch 实际拟合，已监督中心峰位置误差 0 像素；仅证明训练链路可拟合，不能替代新照片准确度。
- `experiments/bridge_runs/photo2_real_checkpoint_ABC/`：实际固定原始观测拟合、并排图、最终 mask/labels 与未知状态。
- `browser_runtime/model/`、`browser_runtime/receipts/`：真正训练模型的 ONNX Python/WASM 数值对照。Python ORT 1.32.0；官方 npm 实际可用浏览器包 1.31.1，保留各版本哈希。WebGPU 未验证。
- `browser_runtime/model_v3/`：600 次更新模型的 ONNX、约 4.4 MB 独立推理权重和模型元数据。完整训练 checkpoint 另含 optimizer；推理权重包不用于续训。
- `browser_runtime/model_v4/`：当前 500 次更新模型的真实 ONNX 与推理权重包。实际浏览器 WASM 384×384 滑窗对照最大概率误差 `5.484e-5`，0.5 阈值无分歧；只证明后端数值一致，不证明检测准确。
- `experiments/full_hybrid_v4/`：同一固定模型从三张原图运行的完整 Hybrid 回归，具体完成状态以各图 `summary.json` 与最终交付记录为准。没有完成记录的任务不记为通过。

前景监督目前严重偏正例：有效 82,726 像素里 82,278 为伪前景、448 为明确的小负区。因此开发集前景 IoU 高不能证明定位准确；实际预测仍可能连片。缺少可信的新板完整审核区时，独立 TP/FP/FN、边界/面积准确度与跨板泛化保持空值。

这些数字属于 128 像素数据集；256 像素数据集的有效像素数不同，不混作同一评价分母。每个 run 保存数据清单 SHA、真实加载的训练源快照与对应曲线。概率图在 0.5 附近的少量后端差异不等于物理边界误差，另用同中心数学核检查实际几何变化。

固定中心消融及将来可信标签的实例评价还可独立运行：

```powershell
& $ml -m imprint_ml fixed_compare --case imprint_ml/experiments/bridge_inputs/photo2_rim_context384_v2 --probabilities imprint_ml/experiments/bridge_runs/photo2_predictions_v4/probabilities.npz --out imprint_ml/experiments/my_fixed_compare
& $ml -m imprint_ml evaluate_instances --predictions PATH_TO_PREDICTIONS_JSON --annotation PATH_TO_ANNOTATION_JSON --manifest PATH_TO_DATASET_MANIFEST_JSON --training-manifest PATH_TO_MODEL_TRAINING_MANIFEST_JSON --output imprint_ml/experiments/my_instance_evaluation.json
```

实例评价只在可追溯、完整审核的相应区域/监督头上计算；正式独立指标还要求封存的新板测试分组。没有满足条件的真值时输出空值及准确缺口，不用旧算法多边形充当真值。标签文件格式与指标定义见 `contracts/INSTANCE_EVALUATION.md`。

## 本地候选包与搬移

`imprint_ml/model_packages/Imprint_Learning_v4_Local_Diagnostic.zip` 是当前固定 v4
诊断候选的源码/权重包。附随的 `.receipt.json` 检查压缩包 CRC 与文件 SHA，
`.relocation.json` 记录实际新目录中的 CLI/Classic/Hybrid/候选导入执行结果。
这些收据验证搬移运行，不代表在另一台电脑重新安装依赖或检测准确率通过。

包不含原始照片、旧标注仓、训练 NPZ、模型 registry 或虚拟环境。接收方按包内
`START_HERE_zh.md` 创建自己的 Python 环境并安装依赖，再双击启动 BAT；没有新增
EXE。历史实验报告中的原工作机绝对路径只是出处，不是新电脑的配置。训练自己的
模型需要重新导入图片、完成可靠标注并导出自己的 manifest。

要重新生成当前固定 v4 候选包，可使用一个尚不存在的 ZIP 路径：

```powershell
& $ml -m imprint_ml.bundle --output imprint_ml/model_packages/my_v4_diagnostic.zip --include-models
```

`--include-models` 明确包含本次 500-step v4，不会自动把用户后来训练的模型提升
为正式版。不带该参数只打包运行源码；新的训练模型可使用前述 `export_onnx` 和
模型 registry 命令分别导出、选择及回退。

## 需要人工补充

优先审核亮芯/外暗环竞争、金属空隙误检、反光与手写线遮挡、相邻主体共界、小类与 U 形开放弧。当前统一案例索引见 `data/catalog_revision3/case_catalog.json`：保留早期 19 例，并新增 C4 实际发现的 4 个独立 stable ID；这些是待审核证据，不是新的人类真值或训练标签。早期目录保留但不混用不同 ID 命名空间。每个完整审核区同时明确真实背景；补充独立新板后按 panel 分组封存测试集，再评价收益。当前伪标签不能作为这个测试集。
