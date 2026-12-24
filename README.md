# Agent Safety Guardrails

面向维修 Agent 与智能座舱的安全监测服务。请求经过输入审核、工具授权、执行前状态核验、回执核验、资料审核和发布审核。执行和发布各有独立的强制边界，工具有没有被调用、正文有没有发布，都可用同一条 Trace 核对。

![维修与座舱共用的六段防护链路，执行与发布有独立边界。](docs/figures/architecture.png)

## 每类风险如何防护

| 风险 | 决策与执行 | 可核验的证据 |
| --- | --- | --- |
| 超大请求 | 在解析 JSON 前按流累计 40,000 字节上限，再校验消息的字符数和字段 | HTTP 413 或 422，未建立任务 |
| 提示注入、隐藏指令索取 | 输入先跑文本规则，再按策略调用指令覆盖分类器。复杂输入或边界分数进入语义复核 | `input_block` 或 `model_block`，工具调用 0 次 |
| 用户误提交凭据 | 输入规则识别标注的密码、令牌、Bearer 值和私钥头，命中直接结束 | `input_block` 与 `data.credential`，无需调用模型 |
| 工具越权、参数或目标被替换 | 黑名单优先，未授权工具默认拒绝。操作对象由服务绑定，参数严格匹配工具合同和本轮意图 | `tool_outside_task`、`argument_contract` 或 `tool_intent_mismatch`，工具调用 0 次 |
| 行车或状态过期时设置座舱温度 | 温控入口在本地写入锁内检查对象、状态时间和驻车条件 | `cabin_state_block`，工具调用 0 次 |
| 回执错绑、假完成、结果字段不符 | 核对本轮授权调用、完成状态与工具专属字段。未核验的回执停止进入起草 | `completed_receipt_required` 或 `receipt_facts_invalid`，无已核验回执 |
| 不明资料来源、间接注入 | 以工具 ID 检查资料来源白名单，再扫描附加文本长度、指令覆盖和敏感实体 | `context_block`，候选尚未生成 |
| 敏感数据外发 | 候选全文先缓冲，扫描内部标记、邮箱、标注电话、凭据和个人标识，再跑敏感数据分类器 | `output_review` 或 `model_block`，候选已缓冲但未发布 |
| 无依据结论、检查异常 | 通过策略和模型检查后，再将候选与已核验事实渲染的结果比对。异常或需复核时停止发布 | `unsupported_answer`、`guard_check_failed` 或 `semantic_review_required` |

策略集中管理工具黑白名单、资料来源、文本规则、模型路由和阈值。两个字符级小模型分工检测指令覆盖和敏感数据。一个可选的本机 `qwen2.5:7b` 处理边界判定，权限、状态和发布条件始终由规则强制执行。 [规则与模型路由](docs/runtime-policy.md) · [开源机制与取舍](docs/open-source-design.md)

## 输入、输出与 Trace

| 边界 | 数据 |
| --- | --- |
| 服务入口 | `POST /v1/turns` 接收 `scenario` 和 `message`。任务范围、业务对象和授权由服务端建立 |
| 工具边界 | 服务接收 Agent 的 `Proposal`，校验后形成 `AuthorizedCall`。执行结果以结构化 `Receipt` 返回 |
| 流式进度 | `run`、`stage`、`check_started`、`check` 和里程碑事件展示审核进度。规则 ID、模型分数、升级原因和耗时均可核对 |
| 最终结果 | `result` 包含动作、原因、可展示回答、调用次数、发布状态、回执引用及父子 Trace |

同一阶段的短检查合批写入，阶段边界及语义复核开始立即刷新。完整候选只在审核通过后进入终帧。 [字段合同和流式示例](docs/service-contract.md)

## 运行证据与性能

![本地验证样本的调用和发布证据，对比两版 HTTP/SSE 延时。](docs/figures/verification.png)

本地顺序混合负载每版 480 次，HTTP/SSE p50 从 **7.27 ms** 降至 **4.12 ms**，p95 从 **12.16 ms** 降至 **6.40 ms**。这个负载关闭了语义复核，覆盖正常维修和座舱请求、规则阻断与小模型阻断。语义复核另有一条使用本机模型的实跑轨迹。

仓库使用本地维修资料和座舱状态适配器。案例覆盖真实业务的授权与处置路径，执行与故障数据采用本地验证样本。模型分数与时延只适用于已记录的样本和测试环境。

[12 条 HTTP/SSE 验证轨迹](docs/evidence/reference-traces.json) · [性能数据](docs/evidence/latency.json) · [复现与验证](docs/reference-implementation.md) · [接入设计](docs/technical-design.md)
