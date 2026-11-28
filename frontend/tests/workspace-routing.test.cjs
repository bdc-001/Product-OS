const { test } = require("node:test");
const assert = require("node:assert/strict");
const fs = require("fs");
const path = require("path");
const ts = require("typescript");
const vm = require("vm");

/** Loads a TypeScript file from lib/ (its `./x` imports resolve to other lib/ files). */
function load(name) {
  const source = fs.readFileSync(path.join(__dirname, `../lib/${name}.ts`), "utf8");
  const sandbox = { exports: {}, module: { exports: {} }, URLSearchParams, require: (spec) => load(spec.replace(/^\.\//, "")) };
  sandbox.module.exports = sandbox.exports;
  vm.runInNewContext(
    ts.transpileModule(source, { compilerOptions: { module: ts.ModuleKind.CommonJS, target: ts.ScriptTarget.ES2020 } }).outputText,
    sandbox,
  );
  return sandbox.exports;
}

const { splitPath, workspacePath, wsHref } = load("workspace-path");
const { routeSignedIn, routeLocal, routeNative, enterUrl } = load("workspace-routing");

test("workspace URLs have the /workspace/<slug>/<page> shape", () => {
  assert.equal(workspacePath("zenith"), "/workspace/zenith");
  assert.equal(workspacePath("zenith", "/launches"), "/workspace/zenith/launches");
  assert.equal(workspacePath("zenith", "/jira?board=PS"), "/workspace/zenith/jira?board=PS");
  assert.equal(wsHref("zenith", "/settings/pipelines/daily-sync"), "/workspace/zenith/settings/pipelines/daily-sync");
  assert.equal(wsHref("zenith", "/"), "/workspace/zenith");
  // Left alone: API calls, external links, links already in a workspace, and no workspace yet.
  assert.equal(wsHref("zenith", "/api/me"), "/api/me");
  assert.equal(wsHref("zenith", "https://example.com"), "https://example.com");
  assert.equal(wsHref("zenith", "/workspace/zenith/releases"), "/workspace/zenith/releases");
  assert.equal(wsHref("", "/launches"), "/launches");
});

test("splitPath reads the workspace and the page", () => {
  assert.deepEqual({ ...splitPath("/workspace/zenith/settings/members") }, { workspace: "zenith", page: "/settings/members" });
  assert.deepEqual({ ...splitPath("/workspace/zenith") }, { workspace: "zenith", page: "/" });
  assert.deepEqual({ ...splitPath("/enter") }, { workspace: "", page: "/enter" });
  assert.deepEqual({ ...splitPath("/zenith/launches") }, { workspace: "", page: "/zenith/launches" }); // the old shape is not a workspace URL
});

const signedIn = (pathname, extra = {}) => routeSignedIn({ pathname, search: "", active: "zenith", fresh: false, internalSlug: "internal", ...extra });

test("pages of the open workspace load; / and /workspace go to its home", () => {
  assert.deepEqual({ ...signedIn("/workspace/zenith/launches") }, { kind: "next" });
  assert.deepEqual({ ...signedIn("/") }, { kind: "redirect", to: "/workspace/zenith" });
  assert.deepEqual({ ...signedIn("/workspace") }, { kind: "redirect", to: "/workspace/zenith" });
});

test("old links move to the /workspace prefix", () => {
  assert.deepEqual({ ...signedIn("/launches", { search: "?feature=3" }) }, { kind: "redirect", to: "/workspace/zenith/launches?feature=3" });
  assert.deepEqual({ ...signedIn("/settings/connections") }, { kind: "redirect", to: "/workspace/zenith/settings/connections" });
  assert.deepEqual({ ...signedIn("/zenith/releases") }, { kind: "redirect", to: "/workspace/zenith/releases" });
});

test("a link to another workspace never switches: it lands on the open one with a note", () => {
  assert.deepEqual({ ...signedIn("/workspace/acme/launches") }, { kind: "redirect", to: "/workspace/zenith?other_workspace=acme" });
  assert.deepEqual({ ...signedIn("/workspace/ACME") }, { kind: "redirect", to: "/workspace/zenith?other_workspace=acme" });
  // An old-style link to another workspace takes the same path (first the prefix, then this rule).
  assert.deepEqual({ ...signedIn("/acme/launches") }, { kind: "redirect", to: "/workspace/acme/launches" });
});

test("/enter only opens right after sign-in", () => {
  assert.deepEqual({ ...signedIn("/enter") }, { kind: "redirect", to: "/workspace/zenith" }); // already in a workspace
  assert.deepEqual({ ...signedIn("/enter", { fresh: true }) }, { kind: "next" }); // a new sign-in
  assert.deepEqual({ ...signedIn("/enter", { active: "" }) }, { kind: "next" }); // signed in, nothing open yet
});

test("a new sign-in always asks for the workspace, whatever the URL", () => {
  for (const url of ["/", "/workspace/zenith/launches", "/workspace/acme", "/launches"]) {
    assert.deepEqual({ ...signedIn(url, { fresh: true }) }, { kind: "enter", fresh: true }, url);
  }
  assert.equal(enterUrl({ kind: "enter", fresh: true }), "/enter?fresh=1");
});

test("with no workspace open, a workspace link goes through Enter with that workspace", () => {
  const decision = signedIn("/workspace/acme/releases", { active: "", search: "?job=4" });
  assert.deepEqual({ ...decision }, { kind: "enter", next: "/releases?job=4", workspace: "acme" });
  assert.equal(enterUrl(decision), "/enter?workspace=acme&next=%2Freleases%3Fjob%3D4");
});

test("internal staff may open any workspace (support access)", () => {
  assert.deepEqual({ ...signedIn("/workspace/acme/launches", { active: "internal" }) }, { kind: "next" });
});

test("local mode sends / and old links through Enter and keeps workspace URLs", () => {
  assert.deepEqual({ ...routeLocal({ pathname: "/" }) }, { kind: "enter" });
  assert.deepEqual({ ...routeLocal({ pathname: "/launches" }) }, { kind: "enter", next: "/launches" });
  assert.deepEqual({ ...routeLocal({ pathname: "/workspace/local/notes" }) }, { kind: "next" });
  assert.deepEqual({ ...routeLocal({ pathname: "/local/notes" }) }, { kind: "redirect", to: "/workspace/local/notes" });
  assert.deepEqual({ ...routeLocal({ pathname: "/sign-in" }) }, { kind: "redirect", to: "/enter" });
});

test("native sign-in: without a session every page goes to sign-in, and back after it", () => {
  const out = (pathname, search = "") => routeNative({ pathname, search, signedIn: false, active: "" });
  assert.deepEqual({ ...out("/") }, { kind: "redirect", to: "/sign-in" });
  assert.deepEqual({ ...out("/enter") }, { kind: "redirect", to: "/sign-in" });
  assert.deepEqual({ ...out("/workspace/acme/launches", "?tab=1") },
    { kind: "redirect", to: "/sign-in?redirect_url=%2Fworkspace%2Facme%2Flaunches%3Ftab%3D1" });
  assert.deepEqual({ ...out("/create-workspace") }, { kind: "redirect", to: "/sign-in?redirect_url=%2Fcreate-workspace" });
  for (const page of ["/sign-in", "/sign-up", "/verify-email", "/forgot-password", "/reset-password", "/accept-invite", "/sso-callback"]) {
    assert.deepEqual({ ...out(page, "?token=x") }, { kind: "next" }, page);
  }
});

test("native sign-in: a session with no workspace enters one; an entered one stays there", () => {
  const none = (pathname) => routeNative({ pathname, signedIn: true, active: "" });
  assert.deepEqual({ ...none("/") }, { kind: "enter" });
  assert.deepEqual({ ...none("/enter") }, { kind: "next" });
  assert.deepEqual({ ...none("/create-workspace") }, { kind: "next" });
  assert.deepEqual({ ...none("/workspace/acme/releases") }, { kind: "enter", next: "/releases", workspace: "acme" });
  const acme = (pathname) => routeNative({ pathname, signedIn: true, active: "acme" });
  assert.deepEqual({ ...acme("/enter") }, { kind: "redirect", to: "/workspace/acme" });
  assert.deepEqual({ ...acme("/workspace/acme/releases") }, { kind: "next" });
  assert.deepEqual({ ...acme("/workspace/globex") }, { kind: "redirect", to: "/workspace/acme?other_workspace=globex" });
  assert.deepEqual({ ...acme("/launches") }, { kind: "redirect", to: "/workspace/acme/launches" });
  assert.deepEqual({ ...routeNative({ pathname: "/workspace/globex", signedIn: true, active: "internal" }) }, { kind: "next" });
});
