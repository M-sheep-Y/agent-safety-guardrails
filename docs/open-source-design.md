# 开源机制与技术选型

| 机制来源 | 工程落点 |
| --- | --- |
| [NVIDIA NeMo Guardrails 的阶段式护栏](https://docs.nvidia.com/nemo/guardrails/about-nemo-guardrails-library/rail-types) | 输入、资料、执行和输出有独立强制边界。维修与座舱用一套编排，按各自任务范围授权 |
| [OPA 策略性能与提前退出](https://www.openpolicyagent.org/docs/policy-performance) | 规则、工具名单和执行职责分离。工具名单启动后以哈希集合查找。确定拒绝时提前退出，跳过后续模型和业务操作 |
| [Presidio Analyzer 的实体识别器](https://microsoft.github.io/presidio/analyzer/) | 按数据类别注册本地规则，输出单独的类别和规则 ID。凭据与业务个人标识使用各自检测模式 |
| [Guardrails AI 的验证器](https://github.com/guardrails-ai/guardrails#what-is-guardrails) | 按阶段组合验证器，先检查业务事实结构，再审核候选文本和证据 |
| [JSON Schema Draft 2020-12](https://json-schema.org/draft/2020-12) | 通用工具接口从运营策略加载参数、资源和回执合同。调用时只接收实例数据。 |
| [Ollama Chat API](https://docs.ollama.com/api/chat) | 使用结构化响应约束复核判定，通过 `keep_alive` 保温。语义模型默认不参与短请求 |
| [OpenTelemetry Trace](https://opentelemetry.io/docs/concepts/signals/traces/) | 以根、阶段、子检查的父子关系记录执行顺序、耗时及规则或模型证据 |

仓库以 Python 实现上述机制。阶段内合批写入属于本服务的传输优化，一次写入可包含多个独立 SSE 帧。到达语义复核时立即刷新开始事件，以便客户端观察耗时较长的步骤。 [性能记录](reference-implementation.md)
