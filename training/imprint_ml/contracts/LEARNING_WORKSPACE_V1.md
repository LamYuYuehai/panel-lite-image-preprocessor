# Jet / Drain 与三头分割的独立合同

现有 `annotations.py`、三头模型与 Classic 日用入口保持兼容。新工作区显式调用 `learning_workspace.validate_annotation`。类别固定为 `unknown`、`Jet`、`Drain`；`unknown` 表示弃权或未标注，不是背景，也不是第三个负类别。

```json
{
  "physical_role": "Drain",
  "physical_role_annotation": {
    "label": "Drain",
    "state": "candidate",
    "supervision": false,
    "provenance": {"source": "unresolved", "actor": "local-ui-draft"},
    "reference_sample": {
      "enabled": false,
      "normal_status": "unknown",
      "condition": "unknown"
    }
  }
}
```

`physical_role_prediction` 单独保留模型建议，不覆盖用户类别。类别确认不确认存在、中心、外缘、正常性或同照片其他实例。`visual_class`、`appearance_mode`、`physical_role` 不互相推断。不按大小、灰度或颜色规则指定 Jet / Drain。

真实用户截图标记经原图配准后，可用 `user_accepted` 与 `confirmation.kind=user_supplied_reference_annotation` 确认**类别**。确认必须绑定附件 SHA、registration proof SHA、mark ID、原 RGB SHA、photo ID、stable instance ID 与源坐标。只有独立的 class provenance 校验接受此种动作；移入 outer / presence / ROI 会被旧合同拒绝。`class_references.apply_user_class_reference` 要求服务器可信登记表，不读取客户端 `registered=true`。截图、十字、文字、旧轮廓都不作为网络 RGB 输入。

独立分类器是 2-logit RGB context CNN（Jet / Drain），与三头分割权重分开。输出低于默认 `.8` 或两类差值低于 `.2` 时保留 unknown；分数未校准，不能证明对象存在或授予外轮廓。原三桶 final / outer-review / source-position 均可提供源坐标上下文；没有完整外缘的对象也可训练类别，但不能因此训练 foreground / boundary。

当前新分类候选架构为 `imprint-instance-rgb-cnn-16-32-64-center-context-v2`：中央目标特征与全局上下文分开池化，避免相邻实例混成一个全局平均。旧 `...-v1` checkpoint 仍加载原运算；转换新架构时保留旧 global 权重、将新增 center 权重置零，另记录转移来源并使用新优化器。实际 127 输入已证明旧 loader 与零初始化输出不变；这不是泛化准确率证明。

准备器只读取明确开启的类别监督：可信确认类别，或以实际确认同类参考为依据、可追溯的诊断伪标签。两类任一缺失时仍输出待确认清单，训练器明确拒绝，绝不凭未知样本生成假分类成绩。按 panel 分组，同板不能跨 split；目前真实参考仅同一照片、unknownSamePanel / development，无独立准确率。

手画圆/椭圆保存 `manual_geometry` 的源坐标控制量与 `approximate=true`。准备器实际读取这些控制量，而不继续使用旧 polygon 或旧候选中心。近似图形只可提供独立允许的弱中心/内部前景；边界及不确定带忽略，不把理想圆当精确外缘。独立已确认中心保持其原证据。ROI 外始终 ignore；删除/拒绝对象的原范围也 ignore，不自动成为背景。非人工负区须附当前原图 SHA 和明确 blank-source 复核理由；旧 AI 对灰胞元“背景”的意见不构成可靠负监督。

正常参考分布只来自独立确认的 normal 状态与类别；手画近似尺寸、实际照片外缘面积分开，不能因类别已确认便推断“正常”。当前真实 64 类参考的正常性均 unknown。

## 命令

```powershell
python -m imprint_ml prepare_classifier --manifest manifest.json --output new_dataset --policy verified_supervision
python -m imprint_ml train_classifier --dataset new_dataset/index.json --run-dir new_run --steps 400 --threads 4
python -m imprint_ml predict_classifier --checkpoint new_run/inference.pt --image original.png --instances annotation.json --output roles.json
python -m imprint_ml export_classifier --checkpoint new_run/inference.pt --dataset new_dataset/index.json --out-dir new_onnx
python -m imprint_ml classifier_select --registry model_registry.json --checkpoint new_run/inference.pt
python -m imprint_ml classifier_select --registry model_registry.json --rollback
```

分类器选择不改分割模型选择，缓存以真实 checkpoint SHA 固定。`--resume` 要求原优化器和同一数据集；`--init-checkpoint` 只加载真实权重，启用新优化器，另外记录源 trained steps 与 SHA。本次新优化步数独立记录。两种方式互斥。

## 类别无关的更多搜索位置

```powershell
python -m imprint_ml.source_proposals --image original.png --output unknown_positions.json --scales 4 8 12 16 24 40 --threshold-mad 1 --max-candidates 2048
```

此例为显式“更广搜索”，双极性原图响应只能产生 unknown、nonowning、center-only 待核位置。预算截断会明确记录；密集纹理与反光也可能产生候选。它不赋 Drain / Jet，不闭合多边形、不生成面积或标签，不改变 Classic 检测阈值。
