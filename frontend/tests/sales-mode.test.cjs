const { test } = require("node:test");
const assert = require("node:assert/strict");
const fs = require("fs");
const path = require("path");
const ts = require("typescript");
const vm = require("vm");

function load(file) {
  const source = fs.readFileSync(path.join(__dirname, file), "utf8");
  const sandbox = { exports: {}, module: { exports: {} } };
  sandbox.module.exports = sandbox.exports;
  vm.runInNewContext(ts.transpileModule(source, { compilerOptions: { module: ts.ModuleKind.CommonJS, target: ts.ScriptTarget.ES2020 } }).outputText, sandbox);
  return sandbox.module.exports;
}

const { isSalesPage, withoutSales } = load("../app/sales-mode.ts");
const { marketingOnlyOutputs } = load("../app/marketing-mode.ts");

// The same shape as OUTPUTS and SETTINGS_LINKS in app/navigation.ts.
const OUTPUTS = [
  { href: "/week", group: "Product", pm: true },
  { href: "/releases", group: "Product", category: "product" },
  { href: "/launches", group: "Marketing" },
  { href: "/competitors", group: "Marketing" },
  { href: "/sales/tasks", group: "Sales", sales: true },
  { href: "/sales", group: "Sales", except: ["/sales/tasks"], sales: true },
  { href: "/notes", group: "Knowledge" },
];
const SETTINGS = [
  { href: "/settings", group: "Workspace" },
  { href: "/settings/connections", group: "Automation" },
  { href: "/settings/sales", group: "Sales", sales: true },
];
const ALL = [...OUTPUTS, ...SETTINGS];

test("Sales pages: the section, deal pages, tasks and Settings → Sales", () => {
  for (const page of ["/sales", "/sales/12", "/sales/tasks", "/settings/sales"]) assert.equal(isSalesPage(page, ALL), true, page);
  for (const page of ["/", "/launches", "/salesforce", "/settings", "/settings/connections", "/settings/salesx"]) assert.equal(isSalesPage(page, ALL), false, page);
});

test("Sales off drops only the Sales links", () => {
  assert.deepEqual([...withoutSales(OUTPUTS, false).map((l) => l.href)], ["/week", "/releases", "/launches", "/competitors", "/notes"]);
  assert.deepEqual([...withoutSales(SETTINGS, false).map((l) => l.href)], ["/settings", "/settings/connections"]);
  assert.equal(withoutSales(OUTPUTS, true).length, OUTPUTS.length);
});

test("marketing-only mode keeps Sales, after Marketing", () => {
  const links = marketingOnlyOutputs(OUTPUTS);
  const groups = links.map((l) => l.group).filter((g, i, all) => g !== all[i - 1]);
  assert.deepEqual([...groups], ["Marketing", "Sales", "Knowledge"]);
});
