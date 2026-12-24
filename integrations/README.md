# 应用接入

| 接入方式 | 实现 |
| --- | --- |
| Node.js | [原生 HTTP 客户端](node/client.mjs)与[接入示例](node/README.md) |
| Python | [内置客户端](../agent_guardrails/sdk/client.py)与[工单 API 调用链](../examples/tool_api/README.md) |
| 其他语言 | [HTTP 合同](../docs/integration/check-api.md)、[机器可读 Schema](../schemas/check-api.schema.json)和[可发送请求](../examples/requests/checks.http) |

调用方在模型入口、工具执行点或发布前发起对应检查，收到匹配当前请求的 `ALLOW` 后继续。工具与资源的授权范围由后端建立。发生超时、无效响应、`REVIEW` 或 `BLOCK` 时，调用方停在当前边界。
