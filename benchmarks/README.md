# 独立检测性能

从仓库根目录运行。

```sh
python -m pip install -r requirements-dev.txt
python -m benchmarks.measure_checks --samples 120 --output benchmarks/results/local-checks.json
```

每条路径预热 12 次，顺序采样 120 次。输入和工具都有放行与拦截路径，另外测量回执、资料和输出。HTTP 耗时从客户端发起请求算到解析完整响应，引擎耗时取决策内的 `duration_ms`。测试覆盖 FastAPI 进程内传输，语义复核关闭。

| 路径 | HTTP p50 / p95 | 引擎 p50 / p95 |
| --- | --- | --- |
| 输入放行 | 1.528 / 2.004 ms | 0.139 / 0.213 ms |
| 输入规则阻断 | 1.460 / 2.043 ms | 0.083 / 0.140 ms |
| 工具放行 | 1.685 / 2.118 ms | 0.212 / 0.313 ms |
| 工具越权阻断 | 1.608 / 2.051 ms | 0.182 / 0.374 ms |
| 回执核验 | 1.660 / 2.105 ms | 0.152 / 0.239 ms |
| 资料审核 | 1.623 / 2.151 ms | 0.167 / 0.259 ms |
| 发布核验 | 1.531 / 2.123 ms | 0.128 / 0.270 ms |

环境为 Windows 11、Ryzen 7 7735H、Python 3.12.7。以上数据仅覆盖单进程顺序请求。并发负载、生产网络和语义模型耗时应单独测量。

[原始数据](results/local-checks.json) · [基准脚本](measure_checks.py) · [案例 SSE 对照数据](../docs/evidence/latency.json)
