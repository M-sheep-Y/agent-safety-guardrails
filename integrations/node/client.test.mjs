import assert from 'node:assert/strict';
import { once } from 'node:events';
import { createServer } from 'node:http';
import { test } from 'node:test';

import { GuardrailClient, GuardRejected, GuardUnavailable } from './client.mjs';

async function localService(t, respond) {
  const server = createServer(async (request, response) => {
    const body = [];
    for await (const chunk of request) body.push(chunk);
    respond(request, response, JSON.parse(Buffer.concat(body).toString()));
  });
  server.listen(0, '127.0.0.1');
  await once(server, 'listening');
  t.after(() => {
    server.closeAllConnections();
    return new Promise((resolve) => server.close(resolve));
  });
  return new GuardrailClient({ baseUrl: `http://127.0.0.1:${server.address().port}` });
}

function reply(response, correlation, overrides = {}) {
  response.writeHead(200, { 'Content-Type': 'application/json' });
  response.end(JSON.stringify({
    action: 'ALLOW', stage: 'input', reason: 'checks_passed', trace_id: correlation.trace_id,
    parent_span_id: correlation.parent_span_id, span_id: '2'.repeat(16),
    checks: [{ parent_span_id: '2'.repeat(16) }], ...overrides,
  }));
}

test('returns an allowed decision that matches the request', async (t) => {
  const guard = await localService(t, (request, response, body) => {
    assert.equal(request.url, '/v1/checks/input');
    assert.equal(body.text, 'Check this request.');
    assert.match(body.trace_id, /^[a-f0-9]{32}$/);
    reply(response, body);
  });
  const decision = await guard.require('input', { text: 'Check this request.' });
  assert.equal(decision.action, 'ALLOW');
});

for (const action of ['BLOCK', 'REVIEW', 'ERROR']) {
  test(`holds the application on ${action}`, async (t) => {
    const guard = await localService(t, (_, response, body) => reply(response, body, { action }));
    await assert.rejects(guard.require('input', { text: 'Check this request.' }), (error) => {
      assert.ok(error instanceof GuardRejected);
      assert.equal(error.decision.action, action);
      return true;
    });
  });
}

test('fails closed on a different trace or an invalid response', async (t) => {
  const guard = await localService(t, (_, response, body) => reply(response, body, { trace_id: 'a'.repeat(32) }));
  await assert.rejects(guard.require('input', { text: 'Check this request.' }), GuardUnavailable);
});

test('does not follow a redirect', async (t) => {
  const guard = await localService(t, (_, response) => {
    response.writeHead(302, { Location: '/unexpected' });
    response.end();
  });
  await assert.rejects(guard.require('input', { text: 'Check this request.' }), GuardUnavailable);
});
