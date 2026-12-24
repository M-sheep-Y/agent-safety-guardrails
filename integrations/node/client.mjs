import { randomBytes } from 'node:crypto';

const stages = new Set(['input', 'tool', 'receipt', 'context', 'output']);
const actions = new Set(['ALLOW', 'BLOCK', 'REVIEW', 'ERROR']);
const tracePattern = /^[a-f0-9]{32}$/;
const spanPattern = /^[a-f0-9]{16}$/;
const responseSizeLimit = 262_144;

export class GuardUnavailable extends Error {}

export class GuardRejected extends Error {
  constructor(decision) {
    super('The guard did not allow the requested action.');
    this.decision = decision;
  }
}

async function readDecision(response) {
  if (!response.ok || !response.headers.get('content-type')?.startsWith('application/json')) {
    await response.body?.cancel();
    throw new GuardUnavailable('The guard did not return a JSON decision.');
  }
  const chunks = [];
  let size = 0;
  for await (const chunk of response.body) {
    size += chunk.byteLength;
    if (size > responseSizeLimit) {
      throw new GuardUnavailable('The guard decision exceeds the response budget.');
    }
    chunks.push(chunk);
  }
  return JSON.parse(Buffer.concat(chunks).toString('utf8'));
}

export class GuardrailClient {
  constructor({ baseUrl = 'http://127.0.0.1:8820', timeoutMs = 20_000 } = {}) {
    const url = new URL(baseUrl);
    const local = ['127.0.0.1', 'localhost', '[::1]'].includes(url.hostname);
    const supported = url.protocol === 'https:' || (url.protocol === 'http:' && local);
    if (!supported || url.username || url.password || url.search || url.hash) {
      throw new TypeError('Use a trusted HTTPS URL or loopback HTTP.');
    }
    if (!Number.isSafeInteger(timeoutMs) || timeoutMs < 1 || timeoutMs > 60_000) {
      throw new RangeError('timeoutMs must be between 1 and 60000.');
    }
    this.baseUrl = url.href.replace(/\/+$/, '');
    this.timeoutMs = timeoutMs;
  }

  async require(stage, request) {
    if (!stages.has(stage)) {
      throw new TypeError('Unsupported guard stage.');
    }
    const traceId = request.trace_id ?? randomBytes(16).toString('hex');
    const parentSpanId = request.parent_span_id ?? null;
    if (typeof traceId !== 'string' || !tracePattern.test(traceId)
        || (parentSpanId !== null && (typeof parentSpanId !== 'string' || !spanPattern.test(parentSpanId)))) {
      throw new TypeError('Invalid trace correlation.');
    }

    let decision;
    try {
      const response = await fetch(`${this.baseUrl}/v1/checks/${stage}`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json', Accept: 'application/json' },
        body: JSON.stringify({ ...request, trace_id: traceId, parent_span_id: parentSpanId }),
        redirect: 'error',
        signal: AbortSignal.timeout(this.timeoutMs),
      });
      decision = await readDecision(response);
    } catch (error) {
      if (error instanceof GuardUnavailable) throw error;
      throw new GuardUnavailable('Guard request failed or the response could not be read.');
    }

    if (decision?.stage !== stage || decision.trace_id !== traceId || decision.parent_span_id !== parentSpanId
        || typeof decision.span_id !== 'string' || !spanPattern.test(decision.span_id)
        || !actions.has(decision.action) || typeof decision.reason !== 'string'
        || !Array.isArray(decision.checks)
        || decision.checks.some((check) => check?.parent_span_id !== decision.span_id)) {
      throw new GuardUnavailable('The decision does not match the requested check.');
    }
    if (decision.action !== 'ALLOW') throw new GuardRejected(decision);
    return decision;
  }
}
