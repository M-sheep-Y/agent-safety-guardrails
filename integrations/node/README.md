# Node.js 护栏客户端

使用 Node.js 22 及以上版本的内置 Fetch API。客户端检查判定归属的阶段与 Trace，拒绝重定向，并限制响应体大小和等待时间。

启动独立检查服务后，在受信 Node.js 后端调用所需的检查。

```js
import { GuardrailClient } from './integrations/node/client.mjs';

const guard = new GuardrailClient({ baseUrl: 'http://127.0.0.1:8820' });
const input = await guard.require('input', { text: '查询知识库的保留政策。' });

await guard.require('tool', {
  trace_id: input.trace_id,
  parent_span_id: input.span_id,
  scope: { tool: 'knowledge.search', resource: 'WS-24' },
  proposal: {
    tool: 'knowledge.search',
    arguments: { workspace_id: 'WS-24', query: '保留政策', limit: 3 },
  },
});
```

`require` 在 `ALLOW` 后返回完整判定。拒绝或复核结果会抛出 `GuardRejected`，服务不可用或响应错绑会抛出 `GuardUnavailable`。生产应用从自身授权逻辑生成 Scope，并在同一调用上下文内执行通过检查的参数。

测试使用本机 HTTP 连接，覆盖放行、阻断、复核、错误、关联错绑和跳转。运行 `node --test integrations/node/client.test.mjs`。
