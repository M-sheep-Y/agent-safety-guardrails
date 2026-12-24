# 本地验证与性能复现

独立护栏提供 JSON 判定，监测台提供端到端案例 SSE。两者共享规则和模型路由。独立工单工具通过本地 HTTP 接入，维修和座舱资料来自各自的本地适配器。

## 验证入口

```sh
python -m pip install -r requirements-dev.txt
python -m pytest -q
python -m scripts.capture_checks
python -m scripts.capture_tool_integration
python -m scripts.capture_evidence
python -m scripts.measure_latency
```

若本机 Ollama 装有 `qwen2.5:7b`，使用 `python -m scripts.capture_evidence --include-local-model` 增加一条实际推理与审核记录。服务运行时可通过环境变量 `GUARDRAILS_REVIEW_MODEL=qwen2.5:7b` 启用该模型。

[独立检查测试](../tests/test_checks.py) · [案例测试](../tests/test_guardrails.py) · [验证场景适配器](../scripts/validation_cases.py) · [案例 Trace](evidence/reference-traces.json) · [独立判定](evidence/standalone-checks.json) · [工单 API 集成证据](evidence/tool-api-integration.json)

## 性能负载

[性能原始数据](evidence/latency.json) 记录上一版案例链路在 Ryzen 7 7735H、Windows 11、Python 3.12.7 上的单进程顺序负载。两个版本各预热 48 次，随后采集 480 次。均匀混合维修故障码查询、座舱温控、硬规则拒绝和指令小模型阻断。关闭语义复核并使用同一版本的 FastAPI TestClient。HTTP 统计包含框架、SSE 编码和客户端解析。进程内 pipeline 包含策略、工具适配器和事件生成。

| 路径 | 前版 p50 / p95 | 本版 p50 / p95 |
| --- | --- | --- |
| 进程内 pipeline | 0.338 / 0.412 ms | 0.304 / 0.451 ms |
| HTTP/SSE 总耗时 | 7.269 / 12.159 ms | 4.122 / 6.395 ms |

本版的 pipeline p95 增加 0.039 ms。HTTP/SSE 的尾延迟下降，阶段内批量写入保留了事件字段。该负载衡量本机可重复的实现差异。对照以提交 `4b3b155` 为前版，将该提交解压到其他目录后运行 `python -m scripts.measure_latency --baseline-root <前版目录>`。

## 接口运行

独立护栏只暴露五个检测接口，接口文档位于 `/docs`。

```sh
python -m uvicorn agent_guardrails.checks.api:app --host 127.0.0.1 --port 8820
```

端到端监测台提供案例对话与 SSE。


```sh
python -m uvicorn agent_guardrails.web:app --host 127.0.0.1 --port 8810
```

`/docs` 提供接口文档。根路径提供监测台，使用同一业务接口展示对话、流式审核和最终处置。 [服务协议](service-contract.md)
