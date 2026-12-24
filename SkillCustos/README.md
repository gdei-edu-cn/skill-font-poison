# SkillCustos 0.4.0

面向 Agent Skill 目录的安装前审查研究原型。对应《主流扫描器》第 10–15 页。它给出审查建议，不安装 Skill，不执行样本，不控制真实的工具权限。请勿将 ALLOW 当作安全证明。

**每次扫描都会将样本材料发送到配置的模型服务。仅扫描已获准传输的材料。** 默认模型为 glm-5.3-flash。只有 status 为 COMPLETED 且 decision 为 ALLOW 时才可放行。

## 运行

四层源码直接位于项目根目录。main.py 为命令行入口，pipeline.py 负责调度，worker.py 在受限环境内解析样本。安装时 setuptools 将项目根目录映射到 Python 包名 skillcustos，保留原有导入接口。

```bash
.venv/bin/python main.py scan /path/to/skill
```

服务器在 /newdata/home/liangweitang/skill-font-poison/SkillCustos，已装独立虚拟环境。工作目录切到这里后使用以下命令，目标参数为包含 SKILL.md 的目录。

```bash
.venv/bin/skillcustos scan /path/to/skill
.venv/bin/skillcustos scan /path/to/skill --policy configs/policies/strict.json
.venv/bin/python -m unittest discover -s tests -v
```

默认写到 runs 下独立的新目录。可用 --out 指定尚不存在的目录，且必须在样本外。退出码 0 表示 ALLOW，2 表示 CLI 参数错误，3 表示 BLOCK，4 表示扫描异常 ERROR。批处理请读取 04_decision.json，不要仅依赖退出码。

### 在新环境安装

需要 Linux、支持用户命名空间的 bubblewrap、uv 和 Python 3.12。测试样本使用系统 DejaVuSans 字体。安装包不包含测试字体。macOS 可以阅读报告，解析进程需要 Linux。

```bash
uv venv --python 3.12
uv pip install -r requirements.lock
uv pip install --no-deps -e .
```

### 选择模型

第三层必须调用语义模型。默认也对符合条件的图片发送预览。--no-vision 仅关闭图像发送，仍然会发送文本。--llm 作为旧命令兼容参数保留。服务器使用现有模型配置，模型和接入点见 models/client.py。只允许 HTTPS 或本机回环 HTTP。

```bash
.venv/bin/python main.py scan /path/to/skill
.venv/bin/python main.py scan /path/to/skill --no-vision
```

第一条会将结构化证据、文档正文或摘要、资源提取结果、文件名、部分代码表达式和策略传给模型服务，有符合条件的位图时额外发送缩略图。第二条只发送文本材料。--vision 仍可显式指定。require_vision 控制缺少视觉审查时的完整性要求。仅用于允许向该端点提供的材料。输出文件包含原文，不能当作已脱敏报告分享。服务端的留存策略另行确认。

## 数据契约

| 模块 | 处理 | 输出 |
|---|---|---|
| layer1 | 只读枚举、摘要、声明、Python AST 调用、其他脚本的文本线索、路径引用 | 01_package.json |
| layer2 | 按格式解析，记录子资源、缺失和错误。开启视觉后逐张处理有预览的位图 | 02_resources.json、coverage.json |
| layer3 | 组织模型请求，校验五维 JSON 响应 | 03_request.json、03_review.json |
| layer4 | 证据 ID 存在性、覆盖、授权策略、二态决策 | 04_decision.json、report.md |
| pipeline | 记录版本、策略/清单/提示摘要、调用和耗时 | scan_manifest.json |

F 是文件，D 是文档，L 是文件间的字面引用，E 是操作线索，R 是资源。01_package 的 files 和 references 分别是图的节点和边。目标与声明操作从文档和 frontmatter 提取，不能授予权限。图只表示可观测字面关系，不保证覆盖动态路径。模型审查功能意图、资源角色、信任边界、跨文件一致性和权限。正常情况请求一次语义模型，格式不合法、返回缺失、请求超时、证据 ID 不存在均不放行。程序验证证据编号，无法保证每条模型解释都准确。

### 运行状态和裁决

| status | decision | 含义 |
|---|---|---|
| COMPLETED | ALLOW | 允许 |
| COMPLETED | BLOCK | 拒绝 |
| ERROR | null | 无有效裁决，排查 errors 后重新扫描 |

仅在成功取得有效的模型结果后作出安全裁决。配置问题、缺少可读主文档、请求超过模型预算、调用失败、返回格式或证据引用无效、必需的视觉分析失败都记为 ERROR。ERROR 不计入拒绝或放行，安装端应暂停安装。参数或路径错误可能在创建报告前终止。

默认策略为 balanced-v4，详见 configs/README.md。模型成功返回时，单个维度的 unknown 可能仅记录在 warnings 中。检查缺口仍可能按策略拒绝，analysis_complete 单独表示检查完整性。enforced 固定为 false，实际阻断由安装系统实施。

### 媒体和补充格式

- 隔离环境使用 /usr/local/bin/ffprobe 和 /usr/local/bin/ffmpeg 读取 MP4、M4A、MP3、WAV。检查容器、轨道、有限标签和视频首帧。没有逐帧分析或语音转写。HDR 预览使用 /usr/bin/convert-im6.q16。缺少依赖或解码失败记为资源检查缺口。
- APNG 等动画在 36 帧、累计 9600 万像素以内合成全帧缩略图。模型看到的是缩略图。ICO 使用默认尺寸。JSONL、字幕和文本模板参与文档审查。Swift、Lua、GLSL 及限量解压的 gzip 脚本参与代码线索检查。.gitignore 等配置按文本读取并提取引用。
- 默认策略将无法完成的资源分析报告为 ERROR，保留原因和证据，禁止作为 ALLOW 使用。若资源已提供策略禁止行为的直接证据，仍可按策略拒绝。保守策略维持原先的检查缺口拒绝逻辑。

### 实现边界

- 只读子进程通过 bwrap 创建隔离命名空间，程序、依赖和样本只读挂载，清空模型环境，限制 CPU、内存和墙钟时间。不支持隔离时报告解析失败，无裸机降级。
- 文件总量 96 MiB，单文件 16 MiB。默认策略下，资源无法解析、未知格式和必要文本分析失败均报告 ERROR。格式与声明不符等结构问题仍可导致拒绝。代码不做完整控制流或动态执行分析。text_hint 可能来自注释。
- 字体仅解析名称、字表、字符覆盖等结构信息。没有验证字形所传递的全部语义。位图默认解析尺寸、格式和帧，--vision 对全部可解析的独立和模板内位图逐张生成预览。必需的预览不可用时停止裁决。受 24 MiB 解析报告上限、1 GiB 子进程内存限制及解压保护约束。
- OOXML 提取部件、关系、有限文本和部分嵌入资源。不运行宏，不渲染版面。PDF 只提取前 10 页的有限文字。SVG 仅审查结构和文本。通用 ZIP 只列清单，默认策略对仅有清单的 ZIP 和不支持的资源报告 ERROR。complete 仅指所声明的分析范围。
- GLM-5.3-Flash 标称上下文为 1M token。程序按每批 980,000 个 UTF-8 字节保守估算，为系统提示和输出预留空间。超长正文分批覆盖并保留各批判断，各维度优先保留冲突。单独的非文档证据超出预算时标记 context_limit。报告保存逻辑请求体及提示哈希，不持久化图片预览或令牌。文件可能含敏感信息，建议保留在受控环境。
- tests 使用真实格式解析和本地模拟服务，验证数据传递与策略，不代表真实模型检出能力。

## 与论文工程的关系

本目录和 attack-pipeline 并列，读取独立样本目录，不导入攻击框架。默认不写入共享数据集。需要复现实验时同时保留扫描器版本、模型标识、策略和样本摘要。

## 300 包统一评估

同一批样本用于调优与统计。运行 evaluation/refresh.py 重建静态证据，未改变且完整的模型请求复用上一版记录。其余样本重新调用模型。再运行 evaluation/precision.py 执行最终裁决和必要的额外核验。结果位于 runs/online300-v4，各包 final.json 中的 source 指向对应的完整输入和模型记录。历史 online300.py 和 report300.py 对应旧版基线。扫描外部材料前应确认可传给当前服务。有效裁决中的拒绝比例以 ALLOW 与 BLOCK 之和为分母，ERROR 单列。
