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

const { SYNC_EVERYTHING, syncJobs, syncJobIds, addableJobs, syncRows, addablePipelines, canChangeSyncJobs, noJobIncluded } = load("../lib/sync-jobs.ts");

// Plain copies: values made in the test's VM have other prototypes than the module's.
const plain = (value) => JSON.parse(JSON.stringify(value));

const DEFAULT_FIVE = ["codebase", "release-notes", "feature-discovery", "sheet-sync", "market-watch"];
const pipeline = (id) => ({ id, name: id, category: "system" });
const CATALOG = [SYNC_EVERYTHING, ...DEFAULT_FIVE, "sales-sync", "storage-cleanup", "notes"].map(pipeline);

test("an older API without sync_everything: the sync components, all included, nothing to add", () => {
  const source = { pipelines: CATALOG, can_edit: true, sync_components: DEFAULT_FIVE };
  assert.deepEqual(plain(syncJobs(source)), DEFAULT_FIVE.map((id) => ({ id, included: true })));
  assert.deepEqual(plain(syncJobIds(source)), DEFAULT_FIVE);
  assert.deepEqual(plain(addableJobs(source)), []);
  assert.equal(canChangeSyncJobs(source), false);
  assert.deepEqual(plain(syncJobs({ pipelines: CATALOG })), []);
  assert.deepEqual(plain(syncJobs(null)), []);
});

test("the jobs keep the server's order and their Included flags", () => {
  const source = {
    pipelines: CATALOG,
    can_edit: true,
    sync_components: ["codebase", "sheet-sync", "storage-cleanup"],
    sync_everything: {
      jobs: [
        { id: "codebase", included: true },
        { id: "sheet-sync", included: false },
        { id: "storage-cleanup", included: true },
      ],
      addable: ["release-notes", "feature-discovery", "market-watch", "sales-sync"],
    },
  };
  assert.deepEqual(plain(syncJobs(source)), [
    { id: "codebase", included: true },
    { id: "sheet-sync", included: false },
    { id: "storage-cleanup", included: true },
  ]);
  // The catalog hides every job in the list, included or not.
  assert.deepEqual(plain(syncJobIds(source)), ["codebase", "sheet-sync", "storage-cleanup"]);
  assert.deepEqual(plain(syncRows(source).map((row) => [row.id, row.included, row.pipeline.id])), [
    ["codebase", true, "codebase"],
    ["sheet-sync", false, "sheet-sync"],
    ["storage-cleanup", true, "storage-cleanup"],
  ]);
  assert.equal(canChangeSyncJobs(source), true);
  assert.equal(canChangeSyncJobs({ ...source, can_edit: false }), false);
});

test("sync_everything wins over sync_components; a missing or odd flag reads as not included", () => {
  const source = { sync_components: DEFAULT_FIVE, sync_everything: { jobs: [{ id: "market-watch", included: false }, { id: "codebase" }, { id: "release-notes", included: "yes" }], addable: [] } };
  assert.deepEqual(plain(syncJobs(source)), [
    { id: "market-watch", included: false },
    { id: "codebase", included: false },
    { id: "release-notes", included: false },
  ]);
});

test("addable jobs: in the server's order, never one already in the list, never twice", () => {
  const source = {
    pipelines: CATALOG,
    sync_everything: { jobs: [{ id: "codebase", included: true }], addable: ["market-watch", "sales-sync", "codebase", "sales-sync", "storage-cleanup"] },
  };
  assert.deepEqual(plain(addableJobs(source)), ["market-watch", "sales-sync", "storage-cleanup"]);
  assert.deepEqual(plain(addablePipelines(source).map((p) => p.id)), ["market-watch", "sales-sync", "storage-cleanup"]);
  assert.deepEqual(plain(addableJobs({ ...source, sync_everything: { jobs: [], addable: [] } })), []);
});

test("rows and addable pipelines leave out ids the catalog does not show", () => {
  const source = {
    pipelines: CATALOG.filter((p) => p.id !== "sales-sync"),
    sync_everything: { jobs: [{ id: "codebase", included: true }, { id: "sales-sync", included: true }, { id: "codebase", included: false }], addable: ["sales-sync", "storage-cleanup"] },
  };
  assert.deepEqual(plain(syncRows(source).map((row) => row.id)), ["codebase"]);
  assert.equal(syncRows(source)[0].included, true, "the first copy of a repeated id wins");
  assert.deepEqual(plain(addablePipelines(source).map((p) => p.id)), ["storage-cleanup"]);
});

test("an empty list, and a list where no job is included", () => {
  assert.equal(noJobIncluded([]), false);
  assert.equal(noJobIncluded([{ id: "codebase", included: false }, { id: "market-watch", included: false }]), true);
  assert.equal(noJobIncluded([{ id: "codebase", included: false }, { id: "market-watch", included: true }]), false);
  const empty = { pipelines: CATALOG, can_edit: true, sync_components: [], sync_everything: { jobs: [], addable: ["codebase"] } };
  assert.deepEqual(plain(syncRows(empty)), []);
  assert.deepEqual(plain(addableJobs(empty)), ["codebase"]);
  assert.equal(canChangeSyncJobs(empty), true);
});

const { scheduleJobIds, schedulePipelines, dailyMinutes, orderHints } = load("../lib/sync-jobs.ts");

test("the daily schedules list every sync job in Loop's order, also those not in Sync everything", () => {
  const source = {
    pipelines: CATALOG,
    sync_everything: { jobs: [{ id: "release-notes", included: true }], addable: ["codebase", "sales-sync"], order: ["codebase", "release-notes", "sales-sync"] },
  };
  assert.deepEqual(plain(scheduleJobIds(source)), ["codebase", "release-notes", "sales-sync"]);
  assert.deepEqual(plain(schedulePipelines(source).map((p) => p.id)), ["codebase", "release-notes", "sales-sync"]);
  // An older API without `order`: the jobs, then the ones that can join.
  const older = { pipelines: CATALOG, sync_everything: { jobs: [{ id: "release-notes", included: true }], addable: ["codebase"] } };
  assert.deepEqual(plain(scheduleJobIds(older)), ["release-notes", "codebase"]);
  assert.deepEqual(plain(scheduleJobIds({ sync_components: DEFAULT_FIVE })), DEFAULT_FIVE);
});

test("only one-time-a-day schedules have a time to compare", () => {
  assert.equal(dailyMinutes("0 7 * * *"), 420);
  assert.equal(dailyMinutes("15 7 * * 1-5"), 435);
  assert.equal(dailyMinutes("0 * * * *"), null);      // every hour
  assert.equal(dailyMinutes("0 7 * * 1"), null);      // once a week
  assert.equal(dailyMinutes("0 7 1 * *"), null);
  assert.equal(dailyMinutes(""), null);
});

test("a job that reads code warns when it starts before or with Code and branches", () => {
  const at = (id, schedule, extra = {}) => ({ id, enabled: true, schedule_enabled: true, schedule, ...extra });
  const good = [at("codebase", "0 7 * * *"), at("release-notes", "15 7 * * *"), at("feature-discovery", "30 7 * * *")];
  assert.deepEqual(plain(orderHints(good)), {});
  const bad = plain(orderHints([at("codebase", "0 7 * * *"), at("release-notes", "45 6 * * *"), at("feature-discovery", "0 7 * * 1-5")]));
  assert.match(bad["release-notes"], /^Starts before Code and branches \(07:00\).*after 07:00\.$/);
  assert.match(bad["feature-discovery"], /^Starts at the same time as Code and branches/);
  // Nothing to compare: code off, code hourly, or the job only runs when started.
  assert.deepEqual(plain(orderHints([at("codebase", "0 7 * * *", { enabled: false }), at("release-notes", "0 6 * * *")])), {});
  assert.deepEqual(plain(orderHints([at("codebase", "0 * * * *"), at("release-notes", "0 6 * * *")])), {});
  assert.deepEqual(plain(orderHints([at("codebase", "0 7 * * *"), at("release-notes", "0 6 * * *", { schedule_enabled: false })])), {});
});
