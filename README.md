# SafetyMind Guardrails

面向 Agent 工作流的安全监测与执行拦截演示。Repair Agent 和座舱助手使用确定性模拟后端与合成数据。服务在工具执行前校验授权，在回答发给用户前审核候选内容，并用 SSE 推送同一任务的审核进度和处置证据。

![安全决策与执行链路。从输入审核进入工具授权、模拟执行和回执核验，再审核并发布候选回答。](docs/figures/architecture.png)

## 本地运行

需要 Python 3.12。安装依赖后，运行演示只需要本机 Python 进程。

Windows PowerShell

```powershell
python -m venv .venv
.\.venv\Scripts\python -m pip install -r requirements.txt
.\.venv\Scripts\python -m uvicorn guardrail_demo.web:app --host 127.0.0.1 --port 8810
```

macOS / Linux

```sh
python3.12 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python -m uvicorn guardrail_demo.web:app --host 127.0.0.1 --port 8810
```

打开 <http://127.0.0.1:8810/>。左栏发起对话，中栏查看实时审核事件，右栏查看处置、执行器调用次数、回答发布状态及本轮审计。交互入口无需 API 密钥。接口详情位于同一服务的 `/docs`。

## 拦截点

![双拦截点时序。工具授权位于执行前，回答审核位于最终 SSE 事件前。](docs/figures/runtime-sequence.png)

- **执行前**由服务创建任务范围，校验 Agent 提议的工具和参数，生成绑定任务、调用和操作对象的 `AuthorizedCall`。审计中的 `tool_invoked` 由模拟执行器进门后记录。
- **发布前**校验回执与授权调用的绑定及完成状态。候选回答在服务进程内缓冲，发布检查通过后写入最终 SSE 事件。拦截或异常时，最终事件只包含固定提示和结构化审计。
- **服务端证据**用同一个 `task_id` 关联策略版本、阶段判定、执行器调用、回执编号以及候选回答发布状态。`protection_success` 在已验证拦截时为 `true`，检查异常时为 `false`，正常放行或无匹配操作时为 `null`。

## 演示场景

![六个合成场景及其执行证据。正常查询执行一次并发布回答，越权工具执行零次，输出拦截执行一次但未发布。](docs/figures/verification.png)

座舱演示还支持上次停车位置查询和 18–26 °C 的模拟温度设置。输入 30 °C 可观察参数合同如何拦截调用。

## 替换为真实 Agent 的接入位置

1. 在 Agent 编排层的工具 dispatch 前接入 [`authorize_tool`](guardrail_demo/policy.py)，用会话身份、业务目标和资源授权创建服务端任务。实际适配器只接收授权后的调用，并返回可以校验归属与完成状态的回执。
2. 在聊天后端的 HTTP、WebSocket 或 SSE 输出前接入 `review_candidate`。真实模型输出先存入服务端缓冲区，审核通过后再发送正文。审核阶段可以先独立发送结构化进度。
3. [`run_turn`](guardrail_demo/pipeline.py) 展示两处接线。替换 [`agent.py`](guardrail_demo/agent.py) 的提议、执行和起草适配器时，保留统一的任务标识、审核结果和实际执行事件。

演示限制包括单轮任务、确定性模拟 Agent、固定示例规则和仅随本轮响应返回的审计。输出一致性用候选文本与模拟回执逐字比对。真实部署需要接入会话鉴权、租户和资源范围、适配器可信回执、面向真实内容的输出审核，以及持久审计。

## 验证

在虚拟环境中运行 `python -m pip install -r requirements-dev.txt` 和 `python -m pytest -q`。测试通过 HTTP 获取 SSE 响应，并校验工具执行器是否被调用、被拦截内容是否出现在事件流，以及检查异常后的处置。
