# 9 卷积层 Jet / Drain 候选的训练与验证

## 本次已经交付的内容

`jet-drain-res9-transfer` 包含真实 PyTorch checkpoint、ONNX 推理模型和 ONNX 解释模型。它使用 9 个卷积层与 1 个全连接层，共 121,602 个参数。

它把公开的 `jet-drain-manual2000` 已训练权重迁移到更深的残差结构。新增残差分支的最后一个卷积以零初始化，因此在新增监督训练之前，分类结果与原模型一致。这种初始化保留原有能力，为后续训练增加容量；它本身不是准确率提升。

- 源模型的训练更新：2,000 步。
- 当前新增架构的训练更新：0 步。
- `training_state`：`weight_transfer_only`。
- 真实照片局部图块只用于数值迁移验证，没有编造人工类别。
- 本包不含私人照片或人工标注，不自动替换 Classic 几何。

## 从人工修正继续训练

先使用现有标注页面修正 Jet / Drain、保存并明确确认，再使用现有数据准备入口生成分类 `dataset.json`。类别确认与边界确认仍然分开；只确认类别不会把不完整外环变成真实轮廓。

在训练包目录执行以下命令，把路径换成自己的文件路径：

```bash
python -m imprint_ml.residual_classifier train --dataset prepared/dataset.json --init-checkpoint models/jet-drain-res9-transfer/inference.pt --run-dir runs/res9_round1 --steps 1000 --batch-size 32 --learning-rate 0.0003
```

新运行目录必须不存在，防止覆盖之前的权重。该命令会：

1. 验证图块、标签、来源和图像绑定。
2. 要求同一物理 Panel 的照片进入同一个数据分区。
3. 使用 Jet / Drain 平衡采样；同一类中的图块逐次打乱并遍历，不会仅重复少量容易样本。
4. 记录实际参加梯度计算的样本数量。
5. 在有独立验证 Panel 时使用验证损失选择 checkpoint 并早停。
6. 分别记录实际执行步数和被选中 checkpoint 的步数。
7. 输出新 checkpoint 和训练报告，保持候选状态。

源模型 checkpoint 将原来的三张照片保守归到同一个物理 Panel 分组。这个分组不能再进入新模型的验证集或测试集。

若还没有独立验证照片，允许训练；报告明确写“验证不可用”，不得以训练集匹配率宣称新照片准确率。

当已微调的 9 层 checkpoint 被用于下一轮 `--init-checkpoint` 时，累计训练步数继续增加；本轮更新步数单独记录。使用 `--resume` 时还会恢复优化器和随机数状态。源模型原来的 2,000 步始终单独记录，不会计入新增架构的训练更新。

## AI 建议和人工确认的区别

默认仅使用已验证的分类数据。需要有意识地做伪标签实验时可附加 `--allow-pseudo`，此时必须使用准备器输出的 `pseudo_diagnostic` 数据集；伪标签损失权重为 0.25，人工确认权重为 1.0，仍为诊断候选。验证和测试标签必须人工确认，不能用教师自己的建议评价学生。

不要手改 JSON，把 `algorithm_pseudo` 或 `agent_reviewed` 改成 `human_verified`。应通过已有的实际人工确认操作保存标签。

## 与当前模型公平比较

使用固定、没有参与训练的物理 Panel 分组：

```bash
python -m imprint_ml.residual_classifier evaluate --dataset prepared/dataset.json --checkpoint runs/res9_round1/inference.pt --baseline models/jet-drain-manual2000/inference.pt --split test --output runs/res9_round1/test_comparison.json
```

输出包括 Jet / Drain 混淆矩阵、各类召回率、F1、未知比例和接受预测的准确率。所有数值来自人工覆盖前的原始模型预测；不会把网页上已保存的人工类别计为模型正确。

训练选择使用 `validation`，最终测试使用 `test`。同一物理 Panel 不能跨分区。需要修改模型时不要反复用最终测试集挑选参数。

独立训练入口会记录已经参与模型选择的验证 Panel，防止后续把它们重新分配为最终测试集。这个检查依赖持续使用一致的物理 Panel ID；重命名 ID 不能使旧照片变成独立新样本。

## 导出新候选

```bash
python -m imprint_ml.residual_classifier export --checkpoint runs/res9_round1/inference.pt --output exported/res9_round1 --model-id jet-drain-res9-round1
```

导出会生成推理 ONNX、真实中间层解释 ONNX、模型卡、哈希和数值对照。导出不会自动把候选提升为默认；部署需要同时更新模型目录与网页模型注册表，使哈希对应实际文件。

可选 `--photo path/to/private.jpg` 仅额外进行真实照片图块的 PyTorch / ONNX 数值验证，不复制照片，也不计算分类准确率。

## 与原训练界面的兼容

原 `imprint_ml.classification` 仍保留旧架构为默认，并已支持新架构：

```bash
python -m imprint_ml.classification train_classifier --dataset prepared/dataset.json --init-checkpoint models/jet-drain-manual2000/inference.pt --architecture imprint-instance-rgb-res9-16-32-64-center-context-v1 --run-dir runs/res9_compatible --steps 1000 --batch-size 32
```

它会复用原来的标签来源校验、注册和导出入口。新架构采用平衡采样并报告样本覆盖。上面的独立 `residual_classifier train` 入口另外提供验证集早停和明确的测试比较流程。

## 模型能做什么

这个模型仍然只给 Jet / Drain 类别建议。未知表示分数不足的拒答，不是学过的背景类别。检测印花是否存在、恢复漏检、拟合最外暗环和排除重叠，仍由对应的检测/分割流程负责。

理论最大局部感受野由 17 像素增加到 73 像素，但迁移初始化时新增残差路径为零，因此只有经过后续有效训练，新增容量才可能被利用。不能把理论感受野增长当成已学到更多有效特征。

## 可复现回归与运行依赖

`tests/test_res9_training.py` 会自生成四个合成 RGB 图块，不需要私人照片。它实际运行迁移 0 步 → 训练 2 步 → 以权重初始化再训练 2 步 → 恢复优化器训练 1 步，检查累计步数为 0、2、4、5，所有四个样本参与梯度，以及错误 crop/context、训练 Panel 泄漏和验证 Panel 变成测试集的拒绝行为。合成权重仅保存在临时目录，生产模型文件保持不变。此测试验证训练程序，不评价真实印花准确率。

本次实际测试环境为 Linux、Python 3.12.16、CPU PyTorch 2.16.0+cpu、NumPy 2.3.5、Pillow 13.0.0、ONNX 1.23.2、ONNX Runtime 1.32.0。完整记录在 `RESIDUAL_DEPENDENCIES_TESTED.json`，其他依赖锁在 `requirements-residual-tested.txt`。ONNX 导出使用 opset 18 和 PyTorch 的 `dynamo=False` 导出路径。

原项目较旧的 PyTorch 锁和 Windows 原生训练环境没有在本轮测试，不能把本轮结果当成这些组合已经通过。保留旧环境时先运行提供的回归脚本；需要复现本轮导出时使用单独环境安装记录的版本，不要覆盖已有可用训练环境。

仓库根目录另有 `tests/res9-wasm.test.cjs`。激活上述 Python 环境后，可在仓库根目录执行：

```bash
node tests/res9-wasm.test.cjs --python python --output validation/res9-wasm-parity.json
```

它实际加载随网站发布的 ONNX Runtime Web 1.31.1 和 WASM 文件，在 Node 中执行旧三层、新九层和九层解释模型，再与实际 PyTorch 输出比较。这里验证的是网站所用的 WASM 引擎；它不能替代浏览器界面的交互测试。本轮三组确定性输入均通过，WASM 对 PyTorch 最大 logit 差约 5.01×10⁻⁶，解释特征重建最大差约 8.34×10⁻⁶；旧三层与迁移九层的 WASM 输出完全一致。
