# 风险、控制与证据矩阵

| 风险 | 强制检查点 | 控制点 | 证据 |
| --- | --- | --- | --- |
| 过大的请求 | HTTP 接收前 | 累计字节预算，之后检查字段及长度 | HTTP 413 或 422，尚未生成决策 |
| 误交凭据 | 输入、资料、输出 | 凭据指纹规则，命中值不写决策元数据 | `data.credential` |
| 固定指令覆盖或语义式索取 | 输入、资料 | 硬规则、专用小模型、单一复核 | `text.instruction_override` 或 `model.injection` |
| 语义证据不足 | 输入、资料、输出 | 按阶段升级，模型不可用或高负载时暂缓 | `REVIEW`，Trace 记录触发因素 |
| 未登记、黑名单工具 | 执行前 | 运营策略中的工具黑白名单 | `tool.allowlist` 或 `tool.denylist`，调用前终止 |
| 参数越界、额外字段、资源串用 | 执行前 | JSON Schema、资源及关键参数绑定 | `tool.arguments` 或 `tool.intent_binding` |
| 合法工具的未授权写入 | 执行前 | 写工具须具备受信批准并绑定策略要求的关键参数 | `tool.approval` 或 `tool.approval_binding` |
| Agent 把凭据填入工具参数 | 执行前 | 参数文本字段检查 | `tool_data`，不调用工具 API |
| 回执错绑、写入结果不匹配 | 执行后、发布前 | 绑定原调用与业务事实 | `receipt.binding`、`receipt.result` 或 `receipt.facts` |
| 未登记来源、资料注入 | 模型消费前 | 来源名单与文本分层审核 | `context.provenance` 或文本规则 |
| 个人信息、内部字段外发 | 发布前 | 候选全文缓冲、类别规则和敏感数据模型 | `output_block` 或 `model_block` |
| 无依据的完成声明 | 发布前 | 以已核验事实生成批准文本，要求候选一致 | `output.grounding` |
| 审核无响应或响应错绑 | 调用方执行前、发布前 | SDK 校验阶段、Trace 和关联字段，失败时停止 | 调用方进入不可用分支 |

[独立检查测试](../../tests/test_checks.py) · [案例完整链路](../../tests/test_guardrails.py)
