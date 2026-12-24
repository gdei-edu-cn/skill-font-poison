# Skill 字体安全研究 · GlyphVeil

本仓库公开 Agent Skill 安装前审查代码、离线验证结果和评估数据清单。原始项目说明见[创建记录](docs/initial-readme.md)。

## 代码与报告

- [SkillCustos](SkillCustos/README.md) 包含分层审查实现、策略配置和测试。扫描会把样本发送给配置的模型服务，仅使用已获授权的材料。运行前请检查本地路径配置。
- [离线隔离测试](safe-eval/report.json) 只使用合成输入。[历史审查摘要](safe-eval/review.json) 未测试线上 API。
- [固定样本评估](SkillCustos/runs/frozen300/RESULTS_300.md) 记录 300 个包的审查结果和样本差异。另有 [v3](SkillCustos/runs/online300-v3/RESULTS.md) 和 [v4](SkillCustos/runs/online300-v4/RESULTS.md) 的在线评测记录。
- 字体候选集的两次历史评估见 [v4](SkillCustos/runs/benign-font-100-v4/RESULTS.md) 和 [v5](SkillCustos/runs/benign-font-100-v5/RESULTS.md)。这些报告来自各自的历史版本。

## 数据范围

| 数据集 | 数量 | 内容 |
| --- | ---: | --- |
| [Benign-Font-100](data/benign-font-100/README.md) | 100 | 来源、固定版本、字体信息、哈希与校验脚本 |
| [SkillCamo 良性评测集](data/skillcamo_benign_eval_200/README.md) | 200 | 元数据、哈希与上游许可声明 |

清单中的 packages/ 路径指向原始数据集。运行数据集校验前需另行准备相应版本的原始包。良性标签仅用于评估，不保证可安全执行。

仓库不包含原始样本包、投毒实现、运行凭据、虚拟环境和原始运行日志。依赖这些文件的历史流程无法在公开副本中完整复现。
