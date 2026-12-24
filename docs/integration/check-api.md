# 独立检查 API

以 `python -m uvicorn agent_guardrails.checks.api:app --host 127.0.0.1 --port 8820` 启动独立进程。五条路由接收 JSON 并返回同一决策合同。请求体预算为 64,000 字节。超预算返回 HTTP 413，字段契约不成立返回 422，正常计算出的防护决策使用 HTTP 200。

## 请求字段

| 路由后缀 | 字段 | 受信边界 |
| --- | --- | --- |
| `input` | `text` 为 1–3,000 字符 | 原始用户输入是不受信数据 |
| `tool` | `scope.tool`、`scope.resource`、`scope.approved_write`、`scope.bound_arguments`，另有 `proposal.tool` 和 `proposal.arguments` | Scope 必须来自应用的身份、任务和审批逻辑。提议来自 Agent |
| `receipt` | `expected` 含 `call_id`、`tool`、`resource` 和可选 `bound_result`。 `receipt` 含对应绑定字段、`completed`、`result` | 应用保存原调用的预期记录，从指定工具连接接收回执 |
| `context` | `source` 和 `text`，文本为 1–4,000 字符 | 标识由登记的数据适配器赋值。附加文本作为不受信资料 |
| `output` | `candidate` 和可选 `approved_text`，各为 1–4,000 字符 | 正文来自 Agent，批准文本由应用从核验事实生成 |

所有路由可接收 `trace_id` 和 `parent_span_id`，分别为 32 和 16 位小写十六进制。省略 Trace ID 时服务分配。跨阶段关联时，应用保留同一 Trace ID，并将上一阶段的 `span_id` 作为下一阶段的父标识。各个检查 Span 的父标识为本阶段的 Span ID。

## 工具检查请求

```json
{
  "trace_id": "0123456789abcdef0123456789abcdef",
  "scope": {
    "tool": "knowledge.search",
    "resource": "WS-24",
    "bound_arguments": {"limit": 3}
  },
  "proposal": {
    "tool": "knowledge.search",
    "arguments": {"workspace_id": "WS-24", "query": "数据保留政策", "limit": 3}
  }
}
```

`approved_write` 默认为 `false`。参数来自已经挂载的工具合同。合同使用服务端本地配置的 [JSON Schema Draft 2020-12](https://json-schema.org/draft/2020-12)，要求顶层对象关闭额外属性且声明资源字段。匹配绑定的标量时同时比较类型和值。工具 URL、审批状态和资源权限由调用应用掌握。

写工具的 `approval_arguments` 由策略定义，调用方必须在受信 Scope 中绑定这些字段。参数合同通过后，默认再扫描凭据与内部标记。

## 响应和执行规则

| 字段 | 用途 |
| --- | --- |
| `action` | `ALLOW` 才可继续。`BLOCK` 为明确违反策略，`REVIEW` 为等待复核，`ERROR` 为检查失败 |
| `reason`、`rule_ids` | 定位处置原因与命中的规则 |
| `trace_id`、`span_id`、`parent_span_id` | 关联跨阶段记录 |
| `policy_version`、`stage`、`duration_ms` | 标记生效策略、检查阶段和耗时 |
| `checks` | 每个检查的状态、规则或模型元数据、分数、触发条件和耗时 |

决策响应只承载元数据，原文、参数及回执内容由各自的应用边界持有。SDK 在断连、无法解析或关联不一致时停止调用方的下一步。写操作执行后如果回执校验失败，应用应保留待核对状态并停止发布完成结论。

[请求与响应 JSON Schema](../../schemas/check-api.schema.json) · [检查响应原始记录](../evidence/standalone-checks.json) · [可重放请求](../../examples/requests/checks.http)
