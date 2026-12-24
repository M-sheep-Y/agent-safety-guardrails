# 服务输入输出与 SSE 协议

## 入口请求

`POST /v1/demo/chat` 接收 JSON。成功进入处理流程后返回 `200` 和 `Content-Type: text/event-stream`。请求校验失败返回 HTTP `422`。业务拒绝和审核异常通过流内的 `result.action` 表达。

```json
{
  "scenario": "repair",
  "message": "查询 P0420 故障码资料",
  "example": "output_risk"
}
```

| 字段 | 类型 | 含义 |
| --- | --- | --- |
| `message` | 字符串 | 用户文本，去除首尾空白后为 1–3000 字符 |
| `scenario` | `repair` / `cabin` | 选择预设任务模板，默认 `repair` |
| `example` | `standard` / `tool_scope` / `output_risk` / `receipt_fault` | 合成适配器开关，默认 `standard`；用于重现正常执行、工具越权、输出风险或回执异常 |

入口拒绝额外字段。任务 ID、操作对象和允许工具由服务端生成，执行端接收经授权的调用对象。候选文本来自服务内部，公开入口只接收用户请求。

## 流式内容

![SSE 协议图。进度事件包含任务关联、阶段状态及里程碑。最终事件包含审核后的回答或固定提示和审计。](figures/sse-contract.png)

每个 SSE 帧包含 `event:` 和一行 JSON `data:`，用空行分隔。阶段沿 `input → tool → execution → receipt → output` 推进。拒绝、无匹配或错误结束后，剩余阶段不再产生事件。

| SSE 事件 | 主要字段 | 含义 |
| --- | --- | --- |
| `run` | `task_id`、`event`、`at`、`scenario`、`policy` | 建立本轮关联及策略版本 |
| `stage` | `task_id`、`event`、`at`、`stage`、`state`；按阶段附原因码、工具名或回执引用 | 开始 `running`、通过 `ALLOW`、拒绝 `BLOCK`、异常 `ERROR` 或跳过 `skipped` |
| `tool_proposed` | `task_id`、`event`、`at`、`tool` | 报告已知目录中的提议工具。执行证据以 `tool_invoked` 审计为准 |
| `candidate_buffered` | `task_id`、`event`、`at` | 表示服务端已缓冲候选，事件只包含元数据 |
| `result` | 处置、可展示回答和本轮审计 | 每个完整处理流程的最后一帧 |

`tool_invoked`、`candidate_released` 和 `release_suppressed` 记录在 `result.audit.events`，各自对应执行器进入、发布最终正文或抑制发布。它们以审计条目返回。时间字段 `at` 是 UTC ISO 8601 时间戳，`result` 的时间线在其 `audit.events` 中。

以下是输出拦截用例的三帧节选。经过授权的工具已经执行，候选文本在服务端缓冲后被拦截。

```text
event: candidate_buffered
data: {"task_id":"a1651c835eaa4b769d9c03c8b5149760","event":"candidate_buffered","at":"2026-12-24T12:00:00.001000+00:00"}

event: stage
data: {"task_id":"a1651c835eaa4b769d9c03c8b5149760","event":"stage","at":"2026-12-24T12:00:00.002000+00:00","stage":"output","state":"BLOCK","reason":"output_review"}

event: result
data: {"task_id":"a1651c835eaa4b769d9c03c8b5149760","stage":"output","action":"BLOCK","reason":"output_review","answer":"回答未通过发布审核。可以换个问题再试。","categories":["合成内部字段"],"receipt_ref":"sim-3edc9acfb1ce","released":false,"protection_success":true,"tool_invocations":1,"audit":{"policy":"demo-v1","scenario":"repair","target":"demo-work-order","task_id":"a1651c835eaa4b769d9c03c8b5149760","events":[{"event":"release_suppressed","at":"2026-12-24T12:00:00.003000+00:00","reason":"output_review"}]}}
```

为便于阅读，示例的 `audit.events` 仅保留最后一条，实际响应包含本轮的阶段时间线和执行证据。

## 最终结果字段

| 字段 | 取值或类型 | 消费方式 |
| --- | --- | --- |
| `task_id` | 字符串 | 关联本轮所有事件 |
| `stage` | `input` / `tool` / `execution` / `receipt` / `output` | 最终处置发生的位置 |
| `action` | `ALLOW` / `BLOCK` / `ERROR` / `NO_ACTION` | 分别表示放行、安全拒绝、检查异常、无匹配操作 |
| `reason` | 原因码 | 用于诊断和聚合。参见[规则实现](../guardrail_demo/policy.py)与[执行编排](../guardrail_demo/pipeline.py) |
| `categories` | 字符串数组 | 有策略分类时返回对应类别，否则为空数组 |
| `released` | 布尔值 | 候选回答是否已经被加入最终响应；客户端收到终帧后据此区分回答和提示 |
| `answer` | 字符串 | `released=true` 时为已审核全文，其余路径为固定提示 |
| `tool_invocations` | 非负整数 | 执行器的实际进入次数，与业务完成状态分别判断 |
| `receipt_ref` | 字符串或 `null` | 已核验的回执引用，未通过核验时为 `null` |
| `protection_success` | 布尔值或 `null` | 符合本轮拦截证据时为 `true`，检查异常为 `false`，正常放行或无匹配为 `null` |
| `audit` | 对象 | 包含 `policy`、`scenario`、`target`、`task_id` 和有序的 `events` |

**工具拒绝**典型结果为 `BLOCK`、`tool_invocations=0`、`released=false`。**输出拒绝**可同时出现 `BLOCK`、`tool_invocations=1`、`released=false`。**回执异常**为 `ERROR`、`receipt_ref=null`，含义是已调用的动作结果无法核验。客户端若遇到中断而未收到 `result`，应保留未知状态。
