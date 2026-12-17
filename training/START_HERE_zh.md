# Panel Lite 本机训练 V2.6

1. 解压整个 ZIP 到可写目录。首次安装 Python 3.14 x64（含 Python launcher），双击 setup_training.bat，联网安装依赖。
2. 双击 run_imprint_learning.bat。浏览器打开本机地址，原图、标注和训练权重保存在 imprint_ml/local_data。
3. 图像页 → 导入网页 / GitHub 备份。选择 .plbackup 并输入备份密码，或选择已解密的 .plreview.json。
4. 核对标注 → 仅确认类型 → 模型训练 → 高级设置 → 勾选“使用可靠 Jet / Drain 类别标签”。在“分类器基础模型”选择 `pretrained/jet-drain-res9-transfer/inference.pt`，架构保留“跟随基础模型”，然后使用已确认数据重新训练。
5. 至少要有 Jet 和 Drain 两类可靠样本。同一实体板的不同照片须使用同一个 Panel ID，放在同一数据分组。新增九层模型继承旧三层模型的分类函数，六个新增卷积尚未接受新标签训练；初始输出相同，不代表精度已提高。
6. 此包包含源码、公开的三层分类权重和九层迁移分类权重，不含原图、人工标签、备份密码或私有数据。旧三张照片的预训练来源统一标记为 `github-manual-same-panel-conservative-20261216`，这块板不能再作为独立测试板。
7. 分割训练需要经过确认的中心／外轮廓监督。训练成功后，从任务产物下载 `segmentation_review/segmentation-manifest.json` 与 `model.onnx`。在公开网页的“神经网络边界实验室”中同时导入这两个文件，再导入透视校正后的 RGB 原图。导出的是待复核候选，不自动覆盖 Classic 或人工轮廓。
8. 迁移旧环境时先保留旧目录及其 `imprint_ml/local_data` 副本；在新目录启动并使用已有的标注导入／备份功能迁移数据。原有 Windows Python 3.14 安装脚本和依赖锁沿用旧版；本轮新增模型计算实际验证环境记录在 `RESIDUAL_DEPENDENCIES_TESTED.json`，本轮未在 Windows 原生执行安装。

完整计算与操作说明：https://lamyuyuehai.github.io/panel-lite-image-preprocessor/tools/preprocessor/calculation.html

原图和标注的 GitHub 备份密码无法通过 GitHub 登录找回。保留本机数据目录的副本。
