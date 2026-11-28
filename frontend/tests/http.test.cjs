const { test } = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');
const ts = require('typescript');
function client() {
  let calls = 0;
  let fail = false;
  const session = { nativeAuth: false, CSRF_HEADERS: { 'X-Requested-With': 'productos' }, signInUrl: () => '/sign-in' };
  const paths = { currentWorkspaceSlug: () => '' };
  const sandbox = { exports: {}, require: (name) => (name === '@/lib/session' ? session : name === '@/lib/paths' ? paths : require(name)), fetch: async () => {
    calls++;
    return { ok: !fail, status: fail ? 503 : 200, statusText: 'Unavailable',
      text: async () => 'Internal server error', json: async () => ({ revision: calls }) };
  }};
  const source = fs.readFileSync(require('node:path').join(__dirname, '../lib/http.ts'), 'utf8');
  vm.runInNewContext(ts.transpileModule(source, { compilerOptions: { module: ts.ModuleKind.CommonJS, target: ts.ScriptTarget.ES2020 } }).outputText, sandbox);
  return { api: sandbox.exports, calls: () => calls, fail: () => { fail = true; } };
}
test('live campaign review bypasses cached data and updates the workspace cache', async () => {
  const { api, calls } = client();
  assert.equal((await api.httpJson('/api/marketing')).revision, 1);
  assert.equal((await api.httpJson('/api/marketing')).revision, 1);
  assert.equal(calls(), 1);
  assert.equal((await api.httpJson('/api/marketing', { cache: 'no-store' })).revision, 2);
  assert.equal(api.peekGet('/api/marketing').revision, 2);
});
test('explicit review retry surfaces failure instead of returning old success', async () => {
  const { api, fail } = client();
  await api.httpJson('/api/marketing/campaigns/1');
  fail();
  await assert.rejects(api.httpJson('/api/marketing/campaigns/1', { cache: 'no-store' }), /Please retry/);
});
test('switching workspace drops cached responses from the previous one', async () => {
  const { api, calls } = client();
  api.setHttpScope('acme');
  await api.httpJson('/api/marketing');
  api.setHttpScope('acme');
  await api.httpJson('/api/marketing');
  assert.equal(calls(), 1);
  api.setHttpScope('globex');
  assert.equal(api.peekGet('/api/marketing'), undefined);
  assert.equal((await api.httpJson('/api/marketing')).revision, 2);
});
test('the chosen repository is sent only on the Codebase, PRD and Prototypes calls', () => {
  const { api } = client();
  assert.equal(api.withRepository('/api/codebase/status'), '/api/codebase/status');  // nothing chosen yet
  api.setRepositoryChoice(7);
  assert.equal(api.withRepository('/api/codebase/status'), '/api/codebase/status?repository=7');
  assert.equal(api.withRepository('/api/prototypes?offset=20'), '/api/prototypes?offset=20&repository=7');
  assert.equal(api.withRepository('/api/prd/3'), '/api/prd/3?repository=7');
  assert.equal(api.withRepository('/api/marketing/features'), '/api/marketing/features');  // every repository
  assert.equal(api.withRepository('/api/codebase/ask?repository=2'), '/api/codebase/ask?repository=2');
});
test('a refused field shows its own message, never the raw validation list', () => {
  const { api } = client();
  const raw = [{ type: 'value_error', loc: ['body', 'linkedin'], msg: 'Value error, Use a LinkedIn profile link, like https://www.linkedin.com/in/name' }];
  assert.equal(api.validationMessage(raw), 'Use a LinkedIn profile link, like https://www.linkedin.com/in/name');
  assert.equal(api.validationMessage([]), 'Some fields are not valid. Check them and try again.');
});
