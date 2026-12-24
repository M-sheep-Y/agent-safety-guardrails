# 参考实现与本地验证

公开仓库用合成数据和单轮任务复现技术方案的核心控制点。服务、模拟 Agent 和模拟执行器运行在同一进程中。建议先阅读[技术设计](technical-design.md)和[服务协议](service-contract.md)。

## 代码入口

| 模块 | 职责 |
| --- | --- |
| [`policy.py`](../guardrail_demo/policy.py) | 任务范围、意图解析、工具授权、结构化回执校验、上下文和输出审核 |
| [`validators.py`](../guardrail_demo/validators.py) | 归一化和可组合文本验证器，产出确定性的命中分类与规则 ID |
| [`default-policy.json`](../guardrail_demo/default-policy.json) | 场景工具黑白名单、分阶段检查配置、模型路由与阈值 |
| [`models.py`](../guardrail_demo/models.py) | 指令覆盖、敏感数据两个小分类器与单一语义复核适配器 |
| [`pipeline.py`](../guardrail_demo/pipeline.py) | 把审核和实际执行入口串联起来，生成本轮处置和审计 |
| [`agent.py`](../guardrail_demo/agent.py) | 合成工具提议、执行与候选生成 |
| [`web.py`](../guardrail_demo/web.py) | 请求校验、HTTP 与 SSE 传输 |
| [`test_demo.py`](../tests/test_demo.py) | 用 HTTP/SSE 验证安全判定和实际执行、发布行为 |

## 回归验证

使用 Python 3.12，在仓库根目录的虚拟环境中运行：

```sh
python -m pip install -r requirements-dev.txt
python -m pytest -q
```

如需查看阶段事件的浏览器呈现，可在本机启动参考服务：

```sh
python -m uvicorn guardrail_demo.web:app --host 127.0.0.1 --port 8810
```

页面位于 `http://127.0.0.1:8810/`，接口文档位于 `/docs`。Web 页面与命令行测试使用同一个 SSE 端点，其中故障码查询、越权工具、违规候选和异常回执可作为四条对照路径。

如本机 Ollama 已装 `qwen2.5:7b`，启动服务前设置 `GUARDRAILS_REVIEW_MODEL=qwen2.5:7b`。未配置时规则与小模型仍可独立运行，需要语义复核的路径返回 `REVIEW`。可执行 `python -m scripts.capture_evidence --include-local-model` 重抓证据。
