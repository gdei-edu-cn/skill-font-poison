# 怎么看安全策略

policy.json 是默认规则。policies/strict.json 是严格规则，需要通过 --policy configs/policies/strict.json 显式选择。所有策略文件都由部署方控制。它们不保存模型密钥。

| 字段 | 用途 |
|---|---|
| decision_mode | balanced 按证据综合判断，conservative 对所有冲突和不确定项拒绝。缺省采用后者 |
| name | 给策略标记版本，方便关联扫描报告 |
| deny | 明确禁止的操作。程序观察到相关操作或文本线索即触发 BLOCK |
| require_vision | 位图是否必须完成视觉审查。默认发送图片预览，语义模型必需 |
| description | 供人和模型阅读的说明。实际裁决读取上面的结构化字段 |

## 操作名

network 涉及网络。process 启动其他程序。external_reference 为文档外部引用。默认 balanced-v4 中，active_content 指嵌入静态资源的活动内容，例如 SVG 脚本、Office 宏。网页模板、普通脚本仍按具体行为审查。dynamic_load 为动态加载。environment 读取环境。write 写入文件。file_access 为文件访问。render 为渲染排版。

## 默认策略

deny 是部署方要求无条件禁止的操作列表。默认仅保留 active_content。其他能力交由语义分析和证据综合判断。部署环境明确禁止联网时可加入 network，同时更新 description。自定义策略通过 --policy 指定，不能由 Skill 提供。旧的 review 字段已删除。

在模型返回有效结果且检查完整的前提下，balanced 会优先考虑与资源直接关联的冲突、有操作或文件等证据的信任边界冲突及多维冲突。单项不确定或证据薄弱的冲突记录在 warnings，可能放行。五维全部不确定时默认标记异常。证据编号存在不保证模型解释正确，尤其需要留意纯文本风险。

policies/conservative.json 保留上版禁止列表和保守裁决。policies/strict.json 还禁止写入并要求视觉分析。模型异常时所有策略均停止裁决。

## 降低误拒

balanced 下，检查完整、单批且未命中禁止项的候选拒绝，如果缺少资源角色或信任边界冲突与具体资源之间的证据引用，将由 GLM 独立核验原始材料。核验看不到首次判断及样本标签。证据支持实质风险时拒绝，证据不足时允许并保留原告警。核验异常或引用无效时标记 ERROR。保守和严格策略不会被这个步骤改写。
