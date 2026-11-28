const { test } = require("node:test");
const assert = require("node:assert/strict");
const fs = require("fs");
const path = require("path");
const ts = require("typescript");
const vm = require("vm");

const source = fs.readFileSync(path.join(__dirname, "../app/access.ts"), "utf8");
const sandbox = { exports: {}, module: { exports: {} } };
sandbox.module.exports = sandbox.exports;
vm.runInNewContext(
  ts.transpileModule(source, { compilerOptions: { module: ts.ModuleKind.CommonJS, target: ts.ScriptTarget.ES2020 } }).outputText,
  sandbox,
);
const { levelOf, atLeast, pageModule, viewableLinks, landingPath, accessSummary, sectionLevel } = sandbox.exports;

// The same shape as PRIMARY, OUTPUTS and SETTINGS_LINKS in app/navigation.ts.
const LINKS = [
  { href: "/", module: "product.briefing" },
  { href: "/week", module: "product.briefing" },
  { href: "/jira", also: ["/issues", "/support"], module: "product.jira" },
  { href: "/codebase", module: "product.codebase" },
  { href: "/releases", module: "marketing.releases" },
  { href: "/launches", module: "marketing.launches" },
  { href: "/competitors", module: "marketing.market_watch" },
  { href: "/sales/tasks", module: "sales.opportunities" },
  { href: "/sales", except: ["/sales/tasks"], module: "sales.opportunities" },
  { href: "/notes", module: "knowledge.notes" },
  { href: "/settings" },
  { href: "/settings/members" },
  { href: "/settings/sales", module: "sales.opportunities" },
];

// Built-in Sales role (backend/app/access.py).
const SALES = { "sales.opportunities": "edit", "marketing.launches": "view", "marketing.market_watch": "view", "knowledge.notes": "edit" };

test("owners and admins manage every module; other roles get their map, missing modules none", () => {
  assert.equal(levelOf({}, "owner", "product.jira"), "manage");
  assert.equal(levelOf(undefined, "admin", "sales.opportunities"), "manage");
  assert.equal(levelOf(SALES, "sales", "sales.opportunities"), "edit");
  assert.equal(levelOf(SALES, "sales", "product.jira"), "none");
  assert.equal(levelOf({ "product.jira": "bogus" }, "custom:3", "product.jira"), "none");
  assert.equal(atLeast("edit", "view"), true);
  assert.equal(atLeast("view", "edit"), false);
  assert.equal(atLeast(undefined), false);
});

test("pageModule maps pages, aliases and detail pages to their module", () => {
  const cases = {
    "/": "product.briefing", "/week": "product.briefing", "/issues/AC-1": "product.jira", "/support": "product.jira",
    "/sales/tasks": "sales.opportunities", "/sales/42": "sales.opportunities", "/settings/sales": "sales.opportunities",
    "/launches/features/3": "marketing.launches", 
  };
  for (const [page, module] of Object.entries(cases)) assert.equal(pageModule(page, LINKS), module, page);
  for (const page of ["/settings", "/settings/members", "/console", "/onboarding", "/notesx"]) assert.equal(pageModule(page, LINKS), undefined, page);
});

test("viewableLinks hides modules below View and keeps pages without a module", () => {
  const level = (module) => levelOf(SALES, "sales", module);
  assert.deepEqual(
    [...viewableLinks(LINKS, level).map((link) => link.href)],
    ["/launches", "/competitors", "/sales/tasks", "/sales", "/notes", "/settings", "/settings/members", "/settings/sales"],
  );
  assert.equal(viewableLinks(LINKS, null).length, LINKS.length); // access unknown: nothing hidden yet
});

test("landingPath prefers the first page the role can edit, then view, then Settings", () => {
  assert.equal(landingPath(LINKS, (module) => levelOf(SALES, "sales", module)), "/sales/tasks");
  assert.equal(landingPath(LINKS, (module) => levelOf({ "marketing.releases": "view", "knowledge.notes": "view" }, "custom:1", module)), "/releases");
  assert.equal(landingPath(LINKS, () => "none"), "/settings");
});

test("accessSummary and sectionLevel describe a role per section", () => {
  const catalogue = [
    { id: "sales", label: "Sales", modules: [{ id: "sales.opportunities", label: "Opportunities & tasks", description: "" }] },
    { id: "marketing", label: "Marketing", modules: [
      { id: "marketing.launches", label: "Launches", description: "" },
      { id: "marketing.market_watch", label: "Market watch", description: "" },
      { id: "marketing.releases", label: "Releases", description: "" },
    ] },
    { id: "product", label: "Product", modules: [{ id: "product.jira", label: "Jira", description: "" }] },
  ];
  assert.equal(accessSummary(SALES, catalogue), "Sales: Edit · Marketing: View launches, market watch · Product: No access");
  assert.equal(sectionLevel(SALES, ["marketing.launches", "marketing.market_watch"]), "view");
  assert.equal(sectionLevel(SALES, ["marketing.launches", "marketing.releases"]), "");
});
