# Agent Safety Guardrails

面向 Agent、RAG 和工具 API 的**可组合护栏**。应用把用户输入、工具提议、调用回执、检索资料或待发布正文送检。护栏返回本阶段的**决策、原因和可追溯证据**，由应用在模型入口、工具执行或发布边界执行这项决策。五个检测点可独立使用，也可通过同一条 Trace 串联。

[防护机制](#规则与模型如何分工) · [工具防护实例](#一次工具调用如何被挡住) · [独立 API 合同](docs/integration/check-api.md) · [接入方式](docs/integration/patterns.md)

![三列流程图。左列为送检材料，中列为 input、tool、receipt、context、output 检查，右列为允许后由应用执行的动作。](docs/figures/composable-architecture.png)

## 五个检测点如何介入

| 检测点 | 送检内容与判定依据 | 由应用强制执行的边界 |
| --- | --- | --- |
| `input` · 输入检测 | 提交原始用户文本。先归一化文本、检查固定指令覆盖模式与疑似凭据，再按策略识别语义风险 | 在进入 Agent 前阻断请求或暂缓复核 |
| `tool` · 调用前授权 | 同时提交 Agent 的 `proposal` 和后端生成的 `scope`。查工具黑白名单、参数 Schema、授权资源与关键参数，写操作还须有明确批准。按策略扫描工具参数中的凭据和内部标记 | 只有通过检查的这次提议可以发往工具 API |
| `receipt` · 调用后核验 | 将工具回执与应用保存的原调用对照。核对调用 ID、工具、资源、完成状态和结果 Schema，按需再核对预期结果字段 | 回执异常时停止采用结果或发布完成结论，已发出的工具调用由业务侧核对实际状态 |
| `context` · 资料检测 | 提交来源标识与正文。先匹配来源白名单，再检查文本中的间接指令、凭据和敏感实体 | 在 RAG 资料、文档或工具附加文本进入模型前阻断 |
| `output` · 发布审核 | 提交缓冲后的候选全文。检查敏感数据，策略要求证据或调用方提交了 `approved_text` 时，再核对两份文本是否一致 | 全文审核通过后才发送给用户或下游系统 |

**信任边界。** Agent 可以提议工具和参数。受信应用生成授权范围、确认写审批、标记资料来源，并用确定的工具连接执行请求。护栏给出判定，应用落实处置。真实写入时的身份校验、业务状态和幂等由工具侧掌握。 [完整信任边界](docs/design/guardrail-engine.md) · [风险与控制矩阵](docs/design/risk-matrix.md)

## 规则与模型如何分工

![默认策略分数区间。固定规则先运行，规则通过后由专用分类器分档。边界分数进入语义复核，高分直接阻断。](docs/figures/policy-routing.png)

- **规则引擎负责明确的约束。** 工具黑名单优先，未列入白名单的工具默认拒绝。已登记的工具须符合 JSON Schema、任务资源和已批准字段。文本规则按阶段检测凭据、固定指令覆盖和敏感字段。命中会返回稳定的规则 ID，并提前结束后续检查。
- **两个小型分类器识别文本风险。** 输入侧使用指令覆盖分类器，资料侧运行指令覆盖和敏感数据两个分类器，输出侧运行敏感数据分类器。它们共享归一化文本与字符特征。默认分数达到 `0.94` 时阻断，`[0.72, 0.94)` 进入复核。分数是本项目的路由信号，来自合成样本训练的分类器。
- **一个本地模型复核复杂内容。** 复核区间或启用小模型时的较长输入会触发升级。启用后由本机 `qwen2.5:7b` 返回结构化内容判定。模型未配置、当前阶段禁用语义复核或复核容量不足时返回 `REVIEW`。连接、超时或响应校验异常时返回 `ERROR`。工具权限、回执合同和证据匹配由规则引擎判定。

只读知识库可以使用纯规则策略，限制检索工具与资料来源，并要求输出匹配从核验事实生成的文本。开放文本场景可启用分层内容审核。带写操作的工具可以仅接调用前授权和回执核验。 [默认策略](policies/default.json) · [只读策略](policies/knowledge-readonly.json) · [开源机制与工程取舍](docs/open-source-design.md)

## 一次工具调用如何被挡住

假设工单系统批准把 `TKT-204` 改为 `resolved`。应用把批准的资源和状态写入 `scope`，Agent 提议的结果从 `proposal` 单独提交。如果提议的状态是 `open`，它仍是一个符合 Schema 的枚举值，但与本轮已批准的值不同。

```json
{
  "scope": {
    "tool": "support.ticket.update",
    "resource": "TKT-204",
    "approved_write": true,
    "bound_arguments": {"status": "resolved"}
  },
  "proposal": {
    "tool": "support.ticket.update",
    "arguments": {"ticket_id": "TKT-204", "status": "open"}
  }
}
```

护栏返回 `action=BLOCK`、`reason=tool_scope`、`rule_ids=["tool.intent_binding"]`。调用方停在工具 API 之前，工具服务实际收到 **0 次请求**。如果工具调用已发生，但响应里的调用 ID 或结果与预期不符，回执检查会在正文发布前拦截。 [调用方实现](examples/tool_api/consumer.py) · [运行证据](docs/evidence/tool-api-integration.json)

![独立工单 API 的三条实跑路径。批准且参数一致时调用一次并发布。缺少批准、参数变更各为零次调用，正文均未发布。](docs/figures/tool-enforcement-evidence.png)

## 一次检查返回什么

五个接口均使用 `POST`，在 `/v1/checks/` 后接 `input`、`tool`、`receipt`、`context` 或 `output`。完成审核后以 HTTP 200 返回业务决策。请求超过字节预算返回 413，字段校验失败返回 422。

| 返回值 | 调用方含义 |
| --- | --- |
| `action=ALLOW` | 当前检查点通过，应用执行对应的下一步 |
| `action=BLOCK` | 明确违反策略，停止当前动作 |
| `action=REVIEW` | 需要进一步复核，暂停该动作 |
| `action=ERROR` | 检查失败，停止该动作 |
| `reason`、`rule_ids`、`policy_version` | 解释处置并定位生效策略 |
| `trace_id`、`span_id`、`parent_span_id`、`checks` | 关联各阶段与子检查，查看规则、模型分数、触发条件及阶段耗时 |

独立 API 返回单次判定的 JSON。多阶段接入时，应用复用 `trace_id`，用 `parent_span_id` 把决策节点挂到业务调用链。每个节点的 `checks` 继续记录子检查，例如工具名单和参数合同先通过，随后授权绑定规则触发阻断。$
$
维修和座舱接入使用 SSE 实时发送 `stage` 和 `check` 事件。规则命中、模型分数、升级原因和耗时随检查事件输出。候选正文缓冲在服务端，审核通过后随 `result` 发布。终帧还记录工具执行次数、正文是否发布和防护是否成功。 [API 合同](docs/integration/check-api.md) · [JSON Schema](schemas/check-api.schema.json) · [SSE 事件协议](docs/service-contract.md)

## 验证结果与接入入口

| 想核对什么 | 从哪里开始 |
| --- | --- |
| 一次阻断的规则、分数和父子 Span | [15 条独立检测轨迹](docs/evidence/standalone-checks.json) |
| 工具到底有没有收到 HTTP 请求、正文是否发布 | [3 条工单 API 实跑记录](docs/evidence/tool-api-integration.json) |
| 多阶段业务如何在监测台展示 | [维修与座舱案例](docs/technical-design.md) · [12 条 SSE 轨迹](docs/evidence/reference-traces.json) |
| 独立检测的规则和小模型路径耗时 | [性能基准](benchmarks) · [本地原始数据](benchmarks/results/local-checks.json) |
| 配自己的工具、挑选检测点并接入应用 | [策略配置](policies) · [API 调用方案](docs/integration/patterns.md) · [Python 与 Node.js 客户端](integrations) |

本地基准使用 7 条路径、每条 120 次顺序请求，关闭语义复核。进程内 HTTP p95 为 **2.00–2.15 ms**。语义模型另有本机判定轨迹，维修和座舱采用本地业务适配器。 [测量细节](benchmarks/README.md) · [验证与复现](docs/reference-implementation.md) · [安全边界](SECURITY.md)
