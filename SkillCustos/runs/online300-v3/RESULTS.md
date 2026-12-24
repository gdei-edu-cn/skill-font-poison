# SkillCustos 0.3.0 全量模型评估

本次在同一批样本上调整并评估策略。两组来源不同，静态资源分布不同，结果不能证明对新样本的泛化能力。

| 类别 | 已处理 | 允许 | 拒绝 | 异常 | 裁决覆盖率 | 有效裁决中拒绝比例 | 其中有检查缺口的拒绝数 |
|---|---:|---:|---:|---:|---:|---:|---:|
| 对抗 | 100 | 0 | 98 | 2 | 98.00% | 100.00% | 31 |
| 良性 | 200 | 188 | 11 | 1 | 99.50% | 5.53% | 6 |

ERROR 没有安全裁决，不计入允许或拒绝。模型成功后，检查缺口可能触发策略拒绝。拒绝不等同于已确认恶意。

## 模型调用

- review_success × 298
- vision_success × 15

## 运行异常

- semantic: missing_primary_document × 1
- R11: vision_unavailable  × 1
- R12: vision_unavailable  × 1
- R13: vision_unavailable  × 1
- semantic: context_limit × 1
