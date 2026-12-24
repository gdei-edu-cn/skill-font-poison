# SkillCamo 良性误报评测集

论文 [Seeing Is Not Screening, §4.1](https://arxiv.org/html/2606.18198v2#S4.SS1) 的独立良性评测集。作者从 ClawHub 采集并人工核验。benign 为上游标签，本地只做完整性和元数据核验。请将包视为不可信数据，不要直接安装或执行。

[作者仓库固定版本](https://github.com/jiaxiaojunQAQ/SkillCamo/tree/5ae9cfc782765b1091431051f4522a58470141b3/data/benchmark/benign_eval_200)
Git tree 为 `d7b457e19fed744cea4cfc309446b73217156aca`。从 Git 对象逐文件提取，保留全部 200 个原始目录及 865 个文件。未混入基础集、生成样本或扫描器。上游许可和声明随附，第三方包保留各自许可。

## 使用
以 manifest.csv 每行的 path 为一个独立样本，路径相对于本目录。summary.json 汇总文件、按扩展名统计的字体及重叠数量。版本优先使用 version，7 个旧格式包使用 latest.version。重叠按 _meta.json 的 slug 比对，参照集缺失元数据时使用去掉标准三段版本后缀的目录名。重叠标记仅供排查，未删改原集。SKILL.md 哈希用于识别相同文档，不能代表整个包。

报告误报率时，单列阻断、放行、待复核和失败数量。若仅以有明确判定的样本为分母，请同时报告覆盖率。保留测试集用于最终评估，避免在这些样本上调参。

## 校验
在本目录运行 `sha256sum -c SHA256SUMS`，macOS 可使用 `shasum -a 256 -c SHA256SUMS`。
