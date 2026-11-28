"use client";

/**
 * Settings → Repositories → a repository → Codebase questions: which versions (branches) people can ask and
 * which parts (projects) they can pick. The Codebase page only chooses among these.
 */

import DeleteOutlineRoundedIcon from "@mui/icons-material/DeleteOutlineRounded";
import EditOutlinedIcon from "@mui/icons-material/EditOutlined";
import RefreshRoundedIcon from "@mui/icons-material/RefreshRounded";
import Autocomplete from "@mui/material/Autocomplete";
import Box from "@mui/material/Box";
import ButtonBase from "@mui/material/ButtonBase";
import IconButton from "@mui/material/IconButton";
import LinearProgress from "@mui/material/LinearProgress";
import Switch from "@mui/material/Switch";
import TextField from "@mui/material/TextField";
import Tooltip from "@mui/material/Tooltip";
import Typography from "@mui/material/Typography";
import { useCallback, useEffect, useState, type FormEvent } from "react";
import { Banner, PillButton, StatusChip, useConfirm, useToast } from "@/app/ui";
import { color, font, radii } from "@/app/ui/tokens";
import { codebaseApi, indexLabel, type AskSetup, type CodeProject } from "@/lib/codebase";
import { platform } from "@/lib/platform";

function message(err: unknown) {
  return err instanceof Error ? err.message : String(err);
}

function Heading({ title, children }: { title: string; children: React.ReactNode }) {
  return (
    <Box sx={{ mb: 1.25 }}>
      <Typography component="h3" sx={{ fontSize: font.size.bodyLg, fontWeight: font.weight.semibold, color: color.text }}>{title}</Typography>
      <Typography sx={{ mt: 0.25, fontSize: font.size.caption, color: color.muted }}>{children}</Typography>
    </Box>
  );
}

function ProjectForm({ initial, folders, busy, onSave, onCancel }: {
  initial?: CodeProject;
  folders: { name: string; files: number }[];
  busy: boolean;
  onSave: (value: { name: string; path: string; description: string }) => void;
  onCancel?: () => void;
}) {
  const [name, setName] = useState(initial?.name || "");
  const [path, setPath] = useState(initial?.path || "");
  const [description, setDescription] = useState(initial?.description || "");
  function submit(event: FormEvent) {
    event.preventDefault();
    onSave({ name: name.trim(), path: path.trim(), description: description.trim() });
  }
  return (
    <Box component="form" onSubmit={submit} sx={{ display: "grid", gap: 1.25, p: 1.5, borderRadius: radii.md, border: `1px solid ${color.hairline}`, bgcolor: color.raised }}>
      <Box sx={{ display: "grid", gap: 1.25, gridTemplateColumns: { xs: "1fr", sm: "1fr 1fr" } }}>
        <TextField size="small" label="Name people see" value={name} onChange={(e) => setName(e.target.value)} placeholder="Voice agents" required />
        <Autocomplete
          freeSolo
          options={folders.map((f) => f.name)}
          inputValue={path}
          onInputChange={(_, value) => setPath(value)}
          renderInput={(params) => <TextField {...params} size="small" label="Folder in the repository" placeholder="mobile" required />}
        />
      </Box>
      <TextField size="small" label="What it is (optional)" value={description} onChange={(e) => setDescription(e.target.value)} placeholder="The AI phone agents customers build and run" />
      <Box sx={{ display: "flex", gap: 1, justifyContent: "flex-end" }}>
        {onCancel ? <PillButton variant="gray" size="small" onClick={onCancel}>Cancel</PillButton> : null}
        <PillButton size="small" type="submit" disabled={busy || !name.trim() || !path.trim()}>{initial ? "Save" : "Add project"}</PillButton>
      </Box>
    </Box>
  );
}

export function AskSetupPanel({ repositoryId, canEdit }: { repositoryId: number; canEdit: boolean }) {
  const toast = useToast();
  const confirm = useConfirm();
  const [setup, setSetup] = useState<AskSetup | null>(null);
  const [folders, setFolders] = useState<{ name: string; files: number }[]>([]);
  const [branches, setBranches] = useState<string[]>([]);
  const [newBranch, setNewBranch] = useState("");
  const [editing, setEditing] = useState<number | "new" | null>(null);
  const [busy, setBusy] = useState("");
  const [error, setError] = useState("");

  const load = useCallback(async () => {
    try {
      setSetup(await codebaseApi.setup(repositoryId));
      setError("");
    } catch (err) {
      setError(message(err));
    }
  }, [repositoryId]);

  useEffect(() => {
    void load();
    if (!canEdit) return;
    codebaseApi.folders(repositoryId).then((d) => setFolders(d.folders)).catch(() => setFolders([]));
    platform.branches(repositoryId).then((d) => setBranches(d.branches.map((b) => b.name))).catch(() => setBranches([]));
  }, [repositoryId, canEdit, load]);

  const working = Boolean(setup?.indexes.some((i) => i.status === "queued" || i.status === "indexing"));
  useEffect(() => {
    if (!working) return;
    const timer = window.setInterval(() => void load(), 4000);
    return () => window.clearInterval(timer);
  }, [working, load]);

  async function run(key: string, action: () => Promise<AskSetup>, done?: string) {
    setBusy(key);
    setError("");
    try {
      setSetup(await action());
      if (done) toast(done, { tone: "success" });
      return true;
    } catch (err) {
      setError(message(err));
      return false;
    } finally {
      setBusy("");
    }
  }

  if (!setup) return error ? <Banner severity="error">{error}</Banner> : <LinearProgress aria-label="Loading" />;
  const known = new Set(setup.indexes.map((i) => i.branch));

  return (
    <Box sx={{ display: "grid", gap: 3 }}>
      <Typography sx={{ fontSize: font.size.body, color: color.muted }}>
        People ask how the product works on the Codebase page, in plain words. Loop answers from the versions and parts you set here.
      </Typography>
      {error ? <Banner severity="error">{error}</Banner> : null}

      <Box>
        <Heading title="Versions people can ask">
          The live product branch ({setup.product_branch || "not set"}) is always read and kept up to date after each sync. Add other branches, such as a staging branch, to let people ask them too.
        </Heading>
        <Box sx={{ display: "grid", gap: 1 }}>
          {setup.indexes.map((row) => (
            <Box key={row.id} sx={{ display: "flex", alignItems: "center", gap: 1, flexWrap: "wrap", p: 1.25, borderRadius: radii.md, border: `1px solid ${color.hairline}` }}>
              <Box sx={{ flex: "1 1 200px", minWidth: 0 }}>
                <Typography sx={{ fontFamily: font.family.mono, fontSize: font.size.body, color: color.text, overflowWrap: "anywhere" }}>{row.branch}</Typography>
                <Box sx={{ display: "flex", gap: 0.75, alignItems: "center", flexWrap: "wrap", mt: 0.5 }}>
                  <StatusChip label={indexLabel(row)} tone={row.status === "ready" ? "success" : row.status === "failed" ? "danger" : "info"} dot />
                  {row.product ? <StatusChip label="Live product" tone="ink" /> : null}
                  {row.status === "ready" && row.file_count ? <Typography sx={{ fontSize: font.size.label, color: color.muted }}>{row.file_count.toLocaleString()} files</Typography> : null}
                </Box>
                {row.error ? <Typography sx={{ mt: 0.5, fontSize: font.size.label, color: row.status === "failed" ? color.danger : color.muted }}>{row.error}</Typography> : null}
              </Box>
              {canEdit ? (
                <Box sx={{ display: "flex", alignItems: "center", gap: 0.5 }}>
                  <Tooltip title={row.product ? "The live product branch is always kept up to date" : "Keep up to date: read again whenever the branch changes"}>
                    <span>
                      <Switch size="small" checked={row.keep_fresh} disabled={row.product || Boolean(busy)}
                        onChange={(e) => void run(`fresh-${row.id}`, () => codebaseApi.setKeepFresh(repositoryId, row.id, e.target.checked))}
                        slotProps={{ input: { "aria-label": `Keep ${row.branch} up to date` } }} />
                    </span>
                  </Tooltip>
                  <Tooltip title="Read again now">
                    <span>
                      <IconButton size="small" aria-label={`Read ${row.branch} again`} disabled={Boolean(busy) || row.status === "indexing"}
                        onClick={() => void run(`re-${row.id}`, () => codebaseApi.reindex(repositoryId, row.id), `Reading ${row.branch} again.`)}>
                        <RefreshRoundedIcon fontSize="small" />
                      </IconButton>
                    </span>
                  </Tooltip>
                  {!row.product ? (
                    <Tooltip title="Stop answering from this branch">
                      <IconButton size="small" aria-label={`Remove ${row.branch}`} disabled={Boolean(busy)} onClick={async () => {
                        if (await confirm({ title: `Remove ${row.branch}?`, body: "People can no longer ask this branch. You can add it again later.", confirmLabel: "Remove", destructive: true })) {
                          void run(`rm-${row.id}`, () => codebaseApi.removeIndex(repositoryId, row.id));
                        }
                      }}>
                        <DeleteOutlineRoundedIcon fontSize="small" />
                      </IconButton>
                    </Tooltip>
                  ) : null}
                </Box>
              ) : null}
            </Box>
          ))}
          {!setup.indexes.length ? <Typography sx={{ fontSize: font.size.caption, color: color.muted }}>Nothing yet. The product branch is added after the repository's first successful sync.</Typography> : null}
        </Box>
        {canEdit ? (
          <Box component="form" onSubmit={(e: FormEvent) => {
            e.preventDefault();
            const name = newBranch.trim();
            if (name) void run("add-branch", () => codebaseApi.keepBranch(repositoryId, name), `Reading ${name}. It will be kept up to date.`).then((ok) => ok && setNewBranch(""));
          }} sx={{ display: "flex", gap: 1, mt: 1.25, alignItems: "flex-start" }}>
            <Autocomplete
              freeSolo
              sx={{ flex: 1 }}
              options={branches.filter((b) => !known.has(b))}
              inputValue={newBranch}
              onInputChange={(_, value) => setNewBranch(value)}
              renderInput={(params) => <TextField {...params} size="small" label="Add a branch" placeholder="staging" />}
            />
            <PillButton type="submit" size="small" disabled={!newBranch.trim() || Boolean(busy)} sx={{ mt: 0.25 }}>Add</PillButton>
          </Box>
        ) : null}
      </Box>

      <Box>
        <Heading title="Parts of the product (projects)">
          Name the folders people may want to ask about on their own, such as one app in a monorepo. Without projects, people ask the whole repository.
        </Heading>
        <Box sx={{ display: "grid", gap: 1 }}>
          {setup.projects.map((project) => editing === project.id ? (
            <ProjectForm key={project.id} initial={project} folders={folders} busy={Boolean(busy)} onCancel={() => setEditing(null)}
              onSave={(value) => void run(`edit-${project.id}`, () => codebaseApi.editProject(repositoryId, project.id, value)).then((ok) => ok && setEditing(null))} />
          ) : (
            <Box key={project.id} sx={{ display: "flex", alignItems: "center", gap: 1, p: 1.25, borderRadius: radii.md, border: `1px solid ${color.hairline}` }}>
              <Box sx={{ flex: 1, minWidth: 0 }}>
                <Typography sx={{ fontSize: font.size.body, fontWeight: font.weight.semibold, color: color.text }}>{project.name}</Typography>
                <Typography sx={{ fontSize: font.size.label, color: color.muted, overflowWrap: "anywhere" }}>
                  <Box component="span" sx={{ fontFamily: font.family.mono }}>{project.path}</Box>{project.description ? ` · ${project.description}` : ""}
                </Typography>
              </Box>
              {canEdit ? (
                <>
                  <IconButton size="small" aria-label={`Edit ${project.name}`} onClick={() => setEditing(project.id)}><EditOutlinedIcon fontSize="small" /></IconButton>
                  <IconButton size="small" aria-label={`Remove ${project.name}`} disabled={Boolean(busy)} onClick={async () => {
                    if (await confirm({ title: `Remove ${project.name}?`, body: "Questions already asked keep their answers.", confirmLabel: "Remove", destructive: true })) {
                      void run(`rmp-${project.id}`, () => codebaseApi.deleteProject(repositoryId, project.id));
                    }
                  }}><DeleteOutlineRoundedIcon fontSize="small" /></IconButton>
                </>
              ) : null}
            </Box>
          ))}
          {canEdit && editing === "new" ? (
            <ProjectForm folders={folders} busy={Boolean(busy)} onCancel={() => setEditing(null)}
              onSave={(value) => void run("add-project", () => codebaseApi.addProject(repositoryId, value), `Added ${value.name}.`).then((ok) => ok && setEditing(null))} />
          ) : null}
        </Box>
        {canEdit && editing !== "new" ? (
          <Box sx={{ mt: 1.25, display: "grid", gap: 1 }}>
            <Box><PillButton size="small" variant="gray" onClick={() => setEditing("new")}>Add a project</PillButton></Box>
            {folders.length ? (
              <Box sx={{ display: "flex", gap: 0.75, flexWrap: "wrap", alignItems: "center" }}>
                <Typography sx={{ fontSize: font.size.label, color: color.muted }}>Top folders:</Typography>
                {folders.filter((f) => !setup.projects.some((p) => p.path === `${f.name}/`)).slice(0, 10).map((f) => (
                  <ButtonBase key={f.name} disabled={Boolean(busy)}
                    onClick={() => void run(`quick-${f.name}`, () => codebaseApi.addProject(repositoryId, { name: f.name.replace(/[-_]/g, " ").replace(/^\w/, (c) => c.toUpperCase()), path: f.name }), `Added ${f.name}. Rename it to what people call it.`)}
                    sx={{ px: 1, py: 0.25, borderRadius: radii.pill, border: `1px dashed ${color.hairline}`, fontSize: font.size.label, fontFamily: font.family.mono, color: color.text, "&:hover": { bgcolor: color.hoverFill } }}>
                    + {f.name} <Box component="span" sx={{ ml: 0.5, color: color.muted, fontFamily: font.family.sans }}>{f.files}</Box>
                  </ButtonBase>
                ))}
              </Box>
            ) : null}
          </Box>
        ) : null}
      </Box>
    </Box>
  );
}
