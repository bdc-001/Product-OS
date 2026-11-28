const { test } = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');
const ts = require('typescript');

function load() {
  const source = fs.readFileSync(path.join(__dirname, '../lib/session.ts'), 'utf8');
  const sandbox = { exports: {}, require, process: { env: {} }, URL, document: undefined, window: undefined };
  vm.runInNewContext(ts.transpileModule(source, { compilerOptions: { module: ts.ModuleKind.CommonJS, target: ts.ScriptTarget.ES2020 } }).outputText, sandbox);
  return sandbox.exports;
}

test('safeNext keeps same-site paths', () => {
  const { safeNext } = load();
  for (const ok of ['/enter', '/workspace/acme/launches?tab=2#top', '/a/b%20c']) assert.equal(safeNext(ok), ok);
});

test('safeNext refuses anything a browser could send to another site', () => {
  const { safeNext } = load();
  for (const bad of [null, undefined, '', 'https://evil.com', '//evil.com', '/\\evil.com', '/\t/evil.com', '/\n/evil.com',
    '/\r//evil.com', ' /evil', '/x\\y', 'javascript:alert(1)', '/ /evil.com', '/\u0000/evil.com']) {
    assert.equal(safeNext(bad), '', JSON.stringify(bad));
  }
});
