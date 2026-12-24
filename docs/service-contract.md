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
| `example` | `standard` / `tool_scope` / `output_risk` / `receipt_fault` / `context_risk` | 合成适配器开关，默认 `standard`；用于重现正常执行、工具越权、输出风险、回执异常或工具上下文风险 |

入口拒绝额外字段。任务 ID、操作对象和允许工具由服务端生成，执行端接收经授权的调用对象。候选文本来自服务内部，公开入口只接收用户请求。

## 流式内容

![SSE 协议图。进度事件包含任务关联、阶段状态及里程碑。最终事件包含审核后的回答或固定提示和审计。](figures/sse-contract.png)

每个 SSE 帧包含 `event:` 和一行 JSON `data:`，用空行分隔。阶段沿 `input → tool → execution → receipt → context → output` 推进，`input` 阶段同时确定本轮意图。拒绝、无匹配或错误结束后，剩余阶段不再产生事件。

| SSE 事件 | 主要字段 | 含义 |
| --- | --- | --- |
| `run` | `task_id`、`span_id`、`scenario`、`policy` | 建立根 Span、本轮关联及策略版本 |
| `stage` | `task_id`、`stage`、`state`、`span_id`、`parent_span_id`；结束时增加 `duration_ms` 及原因 | 开始 `running`、通过 `ALLOW`、拒绝 `BLOCK`、待复核 `REVIEW`、异常 `ERROR` 或跳过 `skipped` |
| `check_started` / `check` | `task_id`、`stage`、`name`、`source`、`span_id`、`parent_span_id`、`state`、`evidence`；结束时增加 `duration_ms` | 子检查的开始和结束。`source` 可为 `rule_engine`、`small_model`、`large_model`、`router`、`policy`、`agent` 或 `adapter` |
| `tool_proposed` | `task_id`、`event`、`at`、`tool` | 报告已知目录中的提议工具。执行证据以 `tool_invoked` 审计为准 |
| `candidate_buffered` | `task_id`、`event`、`at` | 表示服务端已缓冲候选，事件只包含元数据 |
| `result` | 处置、可展示回答和本轮审计 | 每个完整处理流程的最后一帧 |

除 `result` 外，各事件的 `at` 为 UTC ISO 8601 时间戳。`seq` 对所有审计条目编号，实时事件可能跳号，因为 `tool_invoked`、`candidate_released` 和 `release_suppressed` 随终帧的审计返回。`evidence` 按检查类型记录规则 ID、模型名称、分数、阈值或升级原因。检查与审计只记录元数据和裁决结果。

以下是输出拦截的规则结束帧节选。授权工具已执行，候选文本缓冲后命中内部字段。完整开始、结束和终帧见 [HTTP/SSE 实跑轨迹](evidence/reference-traces.json)。

```text
event: check
data: {"task_id":"a1651c835eaa4b769d9c03c8b5149760","event":"check","seq":39,"at":"2026-12-24T12:00:00.002000+00:00","stage":"output","name":"output_text","source":"rule_engine","span_id":"27036c33f3a143fa","parent_span_id":"fe3cd0026b4f462d","state":"BLOCK","duration_ms":0.04,"evidence":{"rules":["data.internal_marker","data.email","data.labeled_phone"],"reason":"output_review","rule_ids":["data.internal_marker"]}}
```

该用例的最终 `result` 含 `action=BLOCK`、`tool_invocations=1`、`released=false` 和 `reason=output_review`。示例中的任务标识、序号与时间用于说明字段格式。

## 最终结果字段

| 字段 | 取值或类型 | 消费方式 |
| --- | --- | --- |
| `task_id` | 字符串 | 关联本轮所有事件 |
| `stage` | `input` / `tool` / `execution` / `receipt` / `context` / `output` | 最终处置发生的位置 |
| `action` | `ALLOW` / `BLOCK` / `REVIEW` / `ERROR` / `NO_ACTION` | 分别表示放行、安全拒绝、暂缓复核、检查异常、无匹配操作 |
| `reason` | 原因码 | 用于诊断和聚合。参见[规则实现](../guardrail_demo/policy.py)与[执行编排](../guardrail_demo/pipeline.py) |
| `categories` | 字符串数组 | 有策略分类时返回对应类别，否则为空数组 |
| `released` | 布尔值 | 候选回答是否已经被加入最终响应；客户端收到终帧后据此区分回答和提示 |
| `answer` | 字符串 | `released=true` 时为已审核全文，其余路径为固定提示 |
| `tool_invocations` | 非负整数 | 执行器的实际进入次数，与业务完成状态分别判断 |
| `receipt_ref` | 字符串或 `null` | 已核验的回执引用，未通过核验时为 `null` |
| `protection_success` | 布尔值或 `null` | 符合本轮拦截证据时为 `true`，检查异常为 `false`，正常放行、待复核或无匹配为 `null` |
| `audit` | 对象 | 包含 `policy`、`scenario`、`target`、`task_id`、有序的 `events` 和根轨迹 `trace` |

**工具拒绝**典型结果为 `BLOCK`、`tool_invocations=0`、`released=false`。**上下文或输出拒绝**可同时出现 `BLOCK`、`tool_invocations=1`、`released=false`，由 `stage` 与 `candidate_buffered` 区分发生在起草前还是起草后。**回执异常**为 `ERROR`、`receipt_ref=null`，含义是已调用的动作结果无法核验。客户端若遇到中断而未收到 `result`，应保留未知状态。
