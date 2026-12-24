# 参考实现与本地验证

公开仓库用合成数据和单轮任务复现技术方案的核心控制点。服务、模拟 Agent 和模拟执行器运行在同一进程中。建议先阅读[技术设计](technical-design.md)和[服务协议](service-contract.md)。

## 代码入口

| 模块 | 职责 |
| --- | --- |
| [`policy.py`](../guardrail_demo/policy.py) | 任务范围、输入规则、工具授权、回执绑定与输出审核 |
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
