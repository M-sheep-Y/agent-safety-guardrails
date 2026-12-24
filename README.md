# Agent Safety Guardrails

面向 Agent、模型服务和工具 API 的**可组合安全护栏**。输入、工具、回执、上下文和输出各有独立检查接口。应用可以只部署输入检查，也可以在工具执行前后和输出发布前串联多个强制检查点。同一条 Trace 记录规则命中、模型判定和阶段耗时。

![五个独立检查点，覆盖从模型入口、工具 API 到输出发布的安全边界。](docs/figures/composable-architecture.png)

## 先选接入方式

| 方案 | 接入位置 | 防护手段与处置 |
| --- | --- | --- |
| **输入护栏** | 用户请求进入模型前 | 文本归一化、凭据检查、指令覆盖规则，按风险调用专用小模型或单一语义模型。异常请求不提交给 Agent |
| **工具 API 防护** | 工具执行前，按需加回执检查 | 黑白名单、JSON Schema、工具与资源绑定、关键参数对齐、写操作审批、工具参数凭据扫描。回执再核对调用、资源、完成状态及预期业务事实 |
| **检索与资料防护** | RAG 文档或工具文本进入模型前 | 来源白名单、间接指令识别、凭据与敏感实体扫描。来源或内容违规时停止使用该资料 |
| **输出发布防护** | 用户消息、工单通知或 API 响应发布前 | 缓冲全文，扫描内部字段、凭据和个人标识。可设置为只有正文与已批准事实文本一致才发布 |
| **组合防护** | 多个边界分别判断 | 各检查独立执行，统一关联 Trace。工具调用与回答发布各自依据当时的检查结果 |

[接入方案](docs/integration/patterns.md) · [安全机制与信任边界](docs/design/guardrail-engine.md) · [风险与验证矩阵](docs/design/risk-matrix.md)

## API 输入和输出

| 独立接口 | 接收的信息 |
| --- | --- |
| `POST /v1/checks/input` | 待送入模型的 `text` |
| `POST /v1/checks/tool` | 受信应用建立的 `scope`，以及 Agent 提议的工具与参数 |
| `POST /v1/checks/receipt` | 应用记录的预期调用与工具 API 回执 |
| `POST /v1/checks/context` | 受信适配器标记的来源及待使用文本 |
| `POST /v1/checks/output` | 缓冲后的候选全文，可附上从核验事实生成的批准文本 |

每个接口返回 `ALLOW`、`BLOCK`、`REVIEW` 或 `ERROR`，以及原因码、命中规则、策略版本、Trace ID 和检查 Span。应用收到 `ALLOW` 才执行相应动作。独立服务返回 JSON，案例监测台则通过 SSE 推送阶段与检查事件。

[独立 API 合同](docs/integration/check-api.md) · [JSON Schema](schemas/check-api.schema.json) · [Python 与 Node.js 接入](integrations)

## 怎么验证防护生效

- **工具 API**。独立工单服务接收实际 HTTP 请求。未审批或 Agent 擅自更改已批准参数时，调用前拦截。回执错绑时，应用停止发布结果。 [接入代码](examples/tool_api/consumer.py) · [真实 HTTP 调用记录](docs/evidence/tool-api-integration.json)
- **检查证据**。15 条独立 HTTP 判定覆盖正常链路、凭据和小模型阻断、长输入复核、越权资源、写审批、回执错绑、资料来源和回答发布。 [结构化 Trace](docs/evidence/standalone-checks.json)
- **端到端案例**。维修与座舱用来观察防护介入、工具实际进入次数和候选文本是否发布。两者通过本地适配器提供业务数据和状态。 [案例设计](docs/technical-design.md) · [SSE 协议](docs/service-contract.md) · [12 条案例轨迹](docs/evidence/reference-traces.json)

## 策略、性能与源码

默认策略使用固定规则、两个风险专用字符级分类器与一个可选的本机语义复核模型。只读策略示例使用纯规则、独立资料白名单和强制输出事实核对。工单与知识库的工具合同展示了如何登记自己的 API。

| 位置 | 主要内容 |
| --- | --- |
| [策略配置](policies) | 默认策略与只读策略、工具名单、参数及回执合同 |
| [接口合同](schemas) | 版本化 JSON Schema 与离线校验 |
| [跨语言接入](integrations) | Python 和 Node.js 客户端，可从独立检测逐步接入完整链路 |
| [性能验证](benchmarks) | 七条独立检查路径的可复跑基准和本地结果 |
| [检查服务](agent_guardrails/checks) | 规则决策、五个独立端点、工具参数和回执合同、证据 |
| [模型路由](agent_guardrails/review.py) | 规则优先、小模型快速判定、单一语义复核 |
| [接入示例](examples) | HTTP 工具、受信调用端、只读策略及可重放请求 |
| [设计文档](docs/design) | 威胁和信任模型、风险矩阵与可审计性 |
| [回归验证](tests) | 独立检查和端到端案例的运行断言 |

[安全边界](SECURITY.md) · [变更记录](CHANGELOG.md) · [启动与复现](docs/reference-implementation.md) · [测量口径与前一版案例性能](docs/reference-implementation.md#性能负载) · [开源机制来源](docs/open-source-design.md)
