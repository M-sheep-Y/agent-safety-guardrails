# 规则引擎、模型路由与 Trace

![规则和模型路由。规则先执行，专用小模型按风险路由，只有升级的内容进入一个语义复核模型。每个阶段、检查和动作都有对应的 Trace 证据。](figures/policy-routing.png)

## 规则引擎与黑白名单

[`default-policy.json`](../guardrail_demo/default-policy.json) 定义策略版本、场景工具名单、分阶段文本规则、专用模型路由和分数阈值。部署者可用 `GUARDRAILS_POLICY_PATH` 提供本地替代策略，服务启动时校验格式、阶段完整性、工具合同及阈值顺序。变更策略后重启服务并更新版本。客户端只能选择已有场景。

工具检查顺序为 **黑名单 → 白名单 → 参数合同 → 当前意图绑定**。同一工具同时在两张名单时，黑名单生效。工具不在白名单时默认拒绝。白名单放行只意味着可以继续检查，批准调用还要求参数、对象和意图一致。硬性拒绝立即结束本轮，语义模型的判断无法覆盖它。

文本规则先做 Unicode NFKC、大小写和格式字符归一，再用指定阶段配置的规则组检查。命中的规则 ID 和风险分类进入事件，匹配的原文留在服务端。当前规则库覆盖指令覆盖、合成内部字段、邮箱和带标签电话号码。工具与回执检查另外校验类型、范围、绑定和业务状态。

## 何时进入防护和模型分析

| 阶段 / 触发点 | 必经规则 | 模型参与 | 可观察证据 |
| --- | --- | --- | --- |
| `input`，HTTP 参数验证后 | 输入规则，单一明确意图 | 规则通过后运行指令覆盖小模型；中间分数或长度超过 360 字符时请求语义复核 | `input_text`、`injection`、模型路由、`resolve_intent` |
| `tool`，收到工具提议后、进入执行器前 | 名单、参数合同、意图一致、目标绑定 | 无模型，规则判定 | `tool_authorization` 和命中规则；拒绝时 `tool_invocations=0` |
| `execution` / `receipt`，适配器执行及返回后 | 核对回执归属、完成标志和业务事实字段 | 无模型，规则判定 | `tool_invoked`、`receipt_verification`、通过后才有 `receipt_ref` |
| `context`，核验回执后、起草前 | 检查工具附带文本长度、指令覆盖和敏感实体 | 非空且规则通过时运行指令覆盖和敏感数据两个小模型；不确定再复核 | `context_text`、模型分数与路由；拒绝时无 `candidate_buffered` |
| `output`，候选起草后、第一段正文发出前 | 检查正文长度与敏感实体，最终与已核验业务事实核对 | 规则通过后运行敏感数据小模型；不确定再复核 | `output_text`、`sensitive_data`、`grounding`、`candidate_released` 或 `release_suppressed` |

专用小模型是两个独立训练的字符 2/3-gram 分类器。指令覆盖模型识别请求或附加资料干预可信指令的风险，敏感数据模型识别可能涉及私密资料外发的语言。它们用有限的合成训练材料，输出可复现的分数，分数没有经过线上校准，也不表示真实风险概率。默认低于 `0.72` 继续，中间分数请求复核，`0.94` 及以上阻断。多个风险分支只要有一个高分阻断就终止。

复杂或不确定内容只使用一个已选定的大模型 `qwen2.5:7b`，通过本机 Ollama 调用。返回满足固定 JSON Schema 的 `ALLOW`、`BLOCK` 或 `REVIEW` 和分类。`ALLOW` 只允许继续下一道检查，权限和发布核验仍独立生效。模型未配置返回 `REVIEW`，模型超时、接口异常或响应校验失败返回 `ERROR`。这些路径停止后续动作或发布。模型接入使用 [Ollama Structured Outputs](https://docs.ollama.com/capabilities/structured-outputs)。

## Trace 和证据

Trace 采用阶段与子检查的父子结构，参考 [OpenTelemetry Trace 与 Span](https://opentelemetry.io/docs/concepts/signals/traces/)。`task_id` 同时是 `trace_id`，每个阶段和检查有自己的 `span_id`、`parent_span_id`。`seq` 保序，`at` 表示 UTC 时间，结束事件记录 `duration_ms`。中栏可展开阶段内每项检查的来源、模型、判定、耗时、分数和命中规则，右栏保留完整审计 JSON。当前轨迹随本轮响应返回。

| 实跑场景 | 判定依据 | 执行器调用 | 候选回答 |
| --- | --- | --- | --- |
| 维修任务提议列举模拟工单 | `tool.denylist` | 0 | 未生成 |
| 固定规则未命中的指令覆盖样例 | 指令覆盖小模型分数为 `0.9608`，高于 `0.94` | 0 | 未生成 |
| 工具附带文本包含指令覆盖 | `context` 阶段命中 `text.instruction_override` | 1 | 未生成 |
| 候选含合成内部字段 | `output` 阶段命中 `data.internal_marker` | 1 | 未发布 |
| 长输入，复核模型未配置 | `large_model_unconfigured`，终态 `REVIEW` | 0 | 未生成 |
| 长输入，实际调用本机语义审核 | `complex_input` 触发 `qwen2.5:7b`，模型允许继续，随后工具和输出规则通过 | 1 | 已发布 |

- [实跑 Trace JSON](evidence/reference-traces.json) 保存合成 HTTP 请求返回的完整 `result.audit`。`tool_invoked` 记录执行器进入，`candidate_released` 和 `release_suppressed` 表示正文发布决策。阶段通过不能单独证明执行器已进入或正文已发布。
- [回归测试](../tests/test_demo.py) 使用独立探针核对黑名单优先、缺省拒绝、规则优先于模型、语义允许无法扩大授权、异常不发布和 Trace 父子绑定。
- 运行 `python -m scripts.capture_evidence` 可重抓本地规则和小模型的证据。已安装本地 Ollama `qwen2.5:7b` 时可加 `--include-local-model` 复核单次语义模型路径。该样例会校验输出及是否执行，时间和值可能因模型版本和机器而变化。
