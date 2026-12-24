# 独立检查 JSON Schema

[check-api.schema.json](check-api.schema.json) 可随客户端离线发布，使用 JSON Schema Draft 2020-12。按接口选择根引用，把该引用与文件中的 `$defs` 一起交给校验器。

| 请求路径 | 请求 Schema |
| --- | --- |
| `/v1/checks/input` | `#/$defs/InputRequest` |
| `/v1/checks/tool` | `#/$defs/ToolRequest` |
| `/v1/checks/receipt` | `#/$defs/ReceiptRequest` |
| `/v1/checks/context` | `#/$defs/ContextRequest` |
| `/v1/checks/output` | `#/$defs/OutputRequest` |

各接口的响应共同使用 `#/$defs/Decision`。字段结构通过校验后，服务继续按已部署的策略检查工具权限、资料来源和候选回答。

修改 API 数据模型后，用 `python -m schemas.export` 更新文件。回归测试检测 Schema 与运行时代码是否同步，并用服务实跑响应验证导出的响应合同。

[接口合同](../docs/integration/check-api.md) · [一致性测试](../tests/test_schema_export.py)
