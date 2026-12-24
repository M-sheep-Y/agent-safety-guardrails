# 护栏接入独立工单 API

应用将已批准的工单和状态写入 Scope，并将 Agent 提议独立提交检查。通过工具检查后，调用方执行真实的本地 HTTP 请求。工单服务使用进程内记录并返回结构化回执，应用核验后才会发布正文。两个服务都绑定回环地址。

终端一启动护栏，终端二启动工单 API。

```sh
python -m uvicorn agent_guardrails.checks.api:app --host 127.0.0.1 --port 8820
python -m uvicorn examples.tool_api.service:app --host 127.0.0.1 --port 8822
```

第三个终端执行以下任一业务路径。

| 命令 | 结果 |
| --- | --- |
| `python -m examples.tool_api.consumer --approve` | 工具调用一次，回执通过，发布已批准状态 |
| `python -m examples.tool_api.consumer` | `tool_approval`，退出码 2 |
| `python -m examples.tool_api.consumer --approve --proposed-status open` | `tool_scope`，退出码 2 |

示例将命令行的批准参数当作受信的人工确认。生产应用在自己的后端建立 Scope，工具 API 限制为受信应用可达。 [接入信任边界](../../docs/design/guardrail-engine.md)

[调用方](consumer.py) · [工具端](service.py) · [实跑调用次数](../../docs/evidence/tool-api-integration.json) · [回归测试](../../tests/test_checks.py)
