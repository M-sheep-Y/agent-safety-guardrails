# 可部署策略

| 文件 | 使用场景 | 启用的控制 |
| --- | --- | --- |
| [default.json](default.json) | 通用检查与工单工具接入 | 工具黑白名单、参数和回执合同、写批准及关键参数绑定、凭据扫描、两个小模型和可选语义复核 |
| [knowledge-readonly.json](knowledge-readonly.json) | 纯规则的知识库读取 | 只允许登记的知识搜索 API，来源固定为已登记知识库，发布必须提供并匹配批准文本 |

启动独立服务时，默认加载 `default.json`。也可通过环境变量 `GUARDRAILS_CHECK_POLICY_PATH` 指向另一份策略文件。策略由服务部署方维护，检查请求无法改变名单或模型路由。

## 登记新工具

1. 将工具名称加入 `tool_allow`，按权限要求配置 `tool_deny`。命中黑名单优先处理。
2. 在 `tool_contracts` 定义工具类型、资源字段、请求参数和回执结构。根对象须声明 `additionalProperties: false`。
3. 写工具声明 `approval_arguments`，调用前受信 Scope 须固定这些已批准字段。
4. 在应用侧保留固定的工具 API 映射，以及由用户权限生成的 Scope。验证工具拒绝时执行器的调用计数为零。

[接口字段](../docs/integration/check-api.md) · [从输入到发布的防护方案](../docs/integration/patterns.md)
