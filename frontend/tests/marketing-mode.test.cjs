const { test } = require("node:test");
const assert = require("node:assert/strict");
const fs = require("fs");
const path = require("path");
const ts = require("typescript");
const vm = require("vm");

const source = fs.readFileSync(path.join(__dirname, "../app/marketing-mode.ts"), "utf8");
const sandbox = { exports: {}, module: { exports: {} } };
sandbox.module.exports = sandbox.exports;
vm.runInNewContext(
  ts.transpileModule(source, { compilerOptions: { module: ts.ModuleKind.CommonJS, target: ts.ScriptTarget.ES2020 } }).outputText,
  sandbox,
);
const { hiddenInMarketingOnly, marketingOnlyOutputs, marketingOnlySettings, HIDDEN_PIPELINES } = sandbox.exports;

// The same shape as OUTPUTS and SETTINGS_LINKS in app/navigation.ts.
const OUTPUTS = [
  { href: "/week", group: "Product", pm: true },
  { href: "/jira", group: "Product", also: ["/issues", "/support"], pm: true },
  { href: "/cliq", group: "Product", also: ["/signals"], pm: true },
  { href: "/releases", group: "Product", category: "product" },
  { href: "/prototype", group: "Product", pm: true },
  { href: "/prd", group: "Product", pm: true },
  { href: "/roadmap", group: "Product", pm: true },
  { href: "/launches", group: "Marketing" },
  { href: "/avatar", group: "Marketing" },
  { href: "/artifacts", group: "Marketing" },
  { href: "/comms", group: "Marketing" },
  { href: "/competitors", group: "Marketing" },
  { href: "/codebase", group: "Knowledge" },
  { href: "/notes", group: "Knowledge" },
  { href: "/lms", group: "Knowledge" },
];
const SETTINGS = [
  { href: "/settings/briefing", group: "You", pm: true },
  { href: "/settings", group: "Workspace" },
  { href: "/settings/people", group: "Workspace", pm: true },
  { href: "/settings/pipelines", group: "Automation" },
  { href: "/settings/connections", group: "Automation" },
];
const ALL = [...OUTPUTS, ...SETTINGS];

test("marketing-only navigation keeps Marketing (with Releases after Features) and Knowledge", () => {
  const links = marketingOnlyOutputs(OUTPUTS);
  assert.deepEqual([...links.map((l) => l.href)], ["/launches", "/releases", "/avatar", "/artifacts", "/comms", "/competitors", "/codebase", "/notes", "/lms"]);
  const releases = links.find((l) => l.href === "/releases");
  assert.equal(releases.group, "Marketing");
  assert.equal(releases.category, "marketing");
  // One block per group, so the sidebar shows each group header once.
  const groups = links.map((l) => l.group).filter((g, i, all) => g !== all[i - 1]);
  assert.deepEqual([...groups], ["Marketing", "Knowledge"]);
  assert.equal(OUTPUTS.find((l) => l.href === "/releases").group, "Product"); // the input is not changed
});

test("marketing-only settings drop Your briefing and People", () => {
  assert.deepEqual([...marketingOnlySettings(SETTINGS).map((l) => l.href)], ["/settings", "/settings/pipelines", "/settings/connections"]);
});

test("hidden pages: Home, product-management pages, their aliases and hidden pipeline pages", () => {
  for (const page of ["/", "/week", "/jira", "/issues/AC-1", "/support", "/cliq", "/signals", "/prototype/4", "/prd", "/roadmap",
    "/settings/briefing", "/settings/people", "/settings/pipelines/briefing"]) {
    assert.equal(hiddenInMarketingOnly(page, ALL), true, page);
  }
  for (const page of ["/launches", "/releases", "/codebase", "/artifacts", "/comms", "/competitors", "/notes", "/lms", "/settings", "/settings/pipelines",
    "/settings/pipelines/daily-sync", "/settings/pipelines/codebase", "/settings/connections", "/settings/repositories", "/onboarding", "/prdx"]) {
    assert.equal(hiddenInMarketingOnly(page, ALL), false, page);
  }
  assert.ok(HIDDEN_PIPELINES.includes("copilot") && !HIDDEN_PIPELINES.includes("codebase"));
});
