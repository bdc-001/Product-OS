"use client";

import CloudUploadOutlinedIcon from "@mui/icons-material/CloudUploadOutlined";
import CreateNewFolderOutlinedIcon from "@mui/icons-material/CreateNewFolderOutlined";
import FolderOutlinedIcon from "@mui/icons-material/FolderOutlined";
import InsertDriveFileOutlinedIcon from "@mui/icons-material/InsertDriveFileOutlined";
import SearchRoundedIcon from "@mui/icons-material/SearchRounded";
import Box from "@mui/material/Box";
import InputAdornment from "@mui/material/InputAdornment";
import Link from "@mui/material/Link";
import MenuItem from "@mui/material/MenuItem";
import TextField from "@mui/material/TextField";
import Typography from "@mui/material/Typography";
import { useCallback, useEffect, useState } from "react";
import { AppDialog, Banner, EmptyState, LoadMore, LoadingBlock, PageBody, PageHeader, PillButton, StatusChip, useToast } from "@/app/ui";
import { color, font, radii } from "@/app/ui/tokens";
import { useWorkspace } from "@/app/workspace";
import { salesApi, workspaceTime, type LibraryFile, type LibraryFolder, type LibrarySort, type LibraryView } from "@/lib/sales";
import { message, useDebounced } from "../shared";

function size(bytes: number): string {
  return bytes >= 1024 * 1024 ? `${(bytes / 1024 / 1024).toFixed(1)} MB` : `${Math.max(1, Math.round(bytes / 1024))} KB`;
}

function SharingDialog({ file, onClose, onSaved }: { file: LibraryFile | null; onClose: () => void; onSaved: () => void }) {
  const [status, setStatus] = useState<LibraryFile["status"]>("draft");
  const [sharing, setSharing] = useState<LibraryFile["sharing"]>("internal");
  const [review, setReview] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  useEffect(() => {
    if (!file) return;
    setStatus(file.status);
    setSharing(file.sharing);
    setReview(file.review_date);
    setError("");
  }, [file]);
  if (!file) return null;
  async function save() {
    setBusy(true);
    setError("");
    try {
      await salesApi.updateLibraryFile(file!.id, { status, sharing, review_date: review, version: file!.version });
      onSaved();
    } catch (err) {
      setError(message(err));
    } finally {
      setBusy(false);
    }
  }
  return (
    <AppDialog open onClose={() => !busy && onClose()} title={`Sharing: ${file.title}`} titleId="sharing-title"
      actions={<><PillButton variant="text" disabled={busy} onClick={onClose}>Cancel</PillButton><PillButton disabled={busy} onClick={() => void save()}>{busy ? "Saving…" : "Save"}</PillButton></>}>
      <Box sx={{ display: "grid", gap: 2, pt: 1 }}>
        {error ? <Banner severity="error">{error}</Banner> : null}
        <Typography sx={{ fontSize: font.size.caption }}>A file reaches a customer only when it is approved, shared externally and inside its review date. A good design is not approval: check the facts first.</Typography>
        <TextField select label="Status" value={status} onChange={(e) => setStatus(e.target.value as LibraryFile["status"])}>
          <MenuItem value="draft">Draft</MenuItem>
          <MenuItem value="approved">Approved</MenuItem>
        </TextField>
        <TextField select label="Who may see it" value={sharing} onChange={(e) => setSharing(e.target.value as LibraryFile["sharing"])}>
          <MenuItem value="internal">Our team only</MenuItem>
          <MenuItem value="external">Customers too</MenuItem>
        </TextField>
        <TextField label="Review by (shareable until)" type="date" value={review} onChange={(e) => setReview(e.target.value)} slotProps={{ inputLabel: { shrink: true } }} />
      </Box>
    </AppDialog>
  );
}

/** Move a file: browse the folders (top level first) and choose the one it goes into. */
function MoveDialog({ file, isAdmin, onClose, onMoved }: { file: LibraryFile | null; isAdmin: boolean; onClose: () => void; onMoved: () => void }) {
  const [at, setAt] = useState(0);
  const [view, setView] = useState<LibraryView | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  useEffect(() => {
    if (!file) return;
    setAt(0);
    setError("");
  }, [file]);
  useEffect(() => {
    if (!file) return;
    let live = true;
    setView(null);
    salesApi.library({ folder_id: at || undefined })
      .then((v) => { if (live) setView(v); })
      .catch((err) => { if (live) setError(message(err)); });
    return () => { live = false; };
  }, [file, at]);
  if (!file) return null;
  async function moreFolders() {
    if (!view || view.next_offset === null) return;
    try {
      const page = await salesApi.library({ folder_id: at || undefined, offset: view.next_offset });
      setView({ ...page, folders: [...view.folders, ...page.folders] });
    } catch (err) {
      setError(message(err));
    }
  }
  async function move() {
    if (!view?.folder) return;
    setBusy(true);
    setError("");
    try {
      await salesApi.updateLibraryFile(file!.id, { folder_id: view.folder.id, version: file!.version });
      onMoved();
    } catch (err) {
      setError(message(err));
    } finally {
      setBusy(false);
    }
  }
  const here = view?.folder ?? null;
  const same = here?.id === file.folder_id;
  return (
    <AppDialog open onClose={() => !busy && onClose()} title={`Move “${file.title}”`} titleId="move-file-title"
      actions={<><PillButton variant="text" disabled={busy} onClick={onClose}>Cancel</PillButton>
        <PillButton disabled={busy || !here || same} onClick={() => void move()}>{busy ? "Moving…" : here ? `Move to “${here.name}”` : "Choose a folder"}</PillButton></>}>
      <Box sx={{ display: "grid", gap: 1.5, pt: 1 }}>
        {error ? <Banner severity="error">{error}</Banner> : null}
        {file.status === "approved" && !isAdmin ? (
          <Typography sx={{ fontSize: font.size.caption }}>The file is approved. After the move it is a draft again until an admin approves it.</Typography>
        ) : null}
        <Box sx={{ display: "flex", gap: 0.75, flexWrap: "wrap", fontSize: font.size.caption }}>
          <Link component="button" type="button" onClick={() => setAt(0)}>All folders</Link>
          {(view?.path ?? []).map((p: { id: number; name: string }) => <span key={p.id}>/ <Link component="button" type="button" onClick={() => setAt(p.id)}>{p.name}</Link></span>)}
        </Box>
        {!view ? <LoadingBlock /> : (
          <Box sx={{ border: `1px solid ${color.hairline}`, borderRadius: radii.md, maxHeight: 320, overflowY: "auto" }}>
            {view.folders.map((f: LibraryFolder) => (
              <Box key={f.id} component="button" type="button" onClick={() => setAt(f.id)}
                sx={{ all: "unset", boxSizing: "border-box", display: "flex", gap: 1, alignItems: "center", width: "100%", px: 1.5, py: 1, cursor: "pointer", borderBottom: `1px solid ${color.hairline}`, "&:hover": { bgcolor: color.hoverFill }, "&:focus-visible": { outline: `2px solid ${color.focus}` } }}>
                <FolderOutlinedIcon fontSize="small" sx={{ color: color.muted }} />
                <Typography sx={{ flex: 1, minWidth: 0, fontSize: font.size.body, overflowWrap: "anywhere" }}>{f.name}</Typography>
              </Box>
            ))}
            {!view.folders.length ? <Typography sx={{ p: 1.5, fontSize: font.size.caption, color: color.muted }}>No folders inside. Move the file here or go back.</Typography> : null}
            {view.next_offset !== null ? <Box sx={{ p: 1 }}><PillButton size="small" variant="text" onClick={() => void moreFolders()}>More folders</PillButton></Box> : null}
          </Box>
        )}
        {same ? <Typography sx={{ fontSize: font.size.caption, color: color.muted }}>The file is already in this folder.</Typography> : null}
      </Box>
    </AppDialog>
  );
}

/** Sales → Content library: the files the team shares with customers, by folder, with their sharing state. */
export default function SalesLibraryPage() {
  const toast = useToast();
  const { allows } = useWorkspace();
  const canManage = allows("sales.manage");
  const isAdmin = allows("sales.admin");
  const [folderId, setFolderId] = useState(0);
  const [query, setQuery] = useState("");
  const [sort, setSort] = useState<LibrarySort>("updated");
  const [moving, setMoving] = useState<LibraryFile | null>(null);
  const search = useDebounced(query.trim());
  const [view, setView] = useState<LibraryView | null>(null);
  const [error, setError] = useState("");
  const [sharing, setSharing] = useState<LibraryFile | null>(null);
  const [uploading, setUploading] = useState(false);
  const [loadingMore, setLoadingMore] = useState(false);
  const [naming, setNaming] = useState(false);
  const [deleting, setDeleting] = useState<{ file: LibraryFile; typed: string } | null>(null);
  const [deleteBusy, setDeleteBusy] = useState(false);
  const [folderName, setFolderName] = useState("");

  const load = useCallback(async () => {
    try {
      setView(await salesApi.library({ folder_id: folderId || undefined, q: search || undefined, sort }));
      setError("");
    } catch (err) {
      setError(message(err));
    }
  }, [folderId, search, sort]);
  useEffect(() => { void load(); }, [load]);

  async function upload(file: File | undefined) {
    if (!file || !view?.folder) return;
    setUploading(true);
    try {
      await salesApi.uploadLibraryFile(view.folder.id, file, "", "");
      toast("Added as a draft for our team only.", { tone: "success" });
      await load();
    } catch (err) {
      toast(message(err), { tone: "error" });
    } finally {
      setUploading(false);
    }
  }
  async function newFolder() {
    if (!folderName.trim()) return;
    try {
      await salesApi.createFolder(folderName.trim(), view?.folder?.id ?? null);
      setNaming(false);
      setFolderName("");
      await load();
    } catch (err) {
      toast(message(err), { tone: "error" });
    }
  }
  async function remove() {
    if (!deleting) return;
    setDeleteBusy(true);
    try {
      await salesApi.deleteLibraryFile(deleting.file.id, deleting.typed.trim(), deleting.file.version);
      setDeleting(null);
      await load();
    } catch (err) {
      toast(message(err), { tone: "error" });
    } finally {
      setDeleteBusy(false);
    }
  }

  async function more() {
    if (!view || view.next_offset === null) return;
    setLoadingMore(true);
    try {
      const page = await salesApi.library({ folder_id: folderId || undefined, q: search || undefined, sort, offset: view.next_offset });
      setView({ ...page, files: [...view.files, ...page.files] });
    } catch (err) {
      toast(message(err), { tone: "error" });
    } finally {
      setLoadingMore(false);
    }
  }

  const atRoot = !view?.folder && !search;
  return (
    <PageBody>
      <PageHeader title="Content library" subtitle="Files the team shares with customers. Every file starts as a draft for our team; an admin approves what customers may see." />
      {error ? <Banner severity="error">{error}</Banner> : null}
      <Box sx={{ display: "flex", gap: 1.5, flexWrap: "wrap", alignItems: "center", mb: 2 }}>
        <TextField size="small" placeholder="Search files and folders" value={query} onChange={(e) => setQuery(e.target.value)} sx={{ flex: "1 1 260px" }}
          slotProps={{ input: { startAdornment: <InputAdornment position="start"><SearchRoundedIcon fontSize="small" /></InputAdornment> }, htmlInput: { "aria-label": "Search files and folders" } }} />
        <TextField select size="small" label="Sort files" value={sort} onChange={(e) => setSort(e.target.value as LibrarySort)} sx={{ minWidth: 170 }}>
          <MenuItem value="updated">Last updated</MenuItem>
          <MenuItem value="created">Newest added</MenuItem>
          <MenuItem value="name">Name</MenuItem>
        </TextField>
        {canManage && !search ? <PillButton size="small" variant="gray" startIcon={<CreateNewFolderOutlinedIcon />} onClick={() => setNaming(true)}>New folder</PillButton> : null}
        {canManage && view?.folder ? (
          <PillButton size="small" component="label" startIcon={<CloudUploadOutlinedIcon />} disabled={uploading}>
            {uploading ? "Adding…" : "Add file"}
            <input hidden type="file" accept=".pdf,.docx,.txt,.md" onChange={(e) => { void upload(e.target.files?.[0]); e.target.value = ""; }} />
          </PillButton>
        ) : null}
      </Box>
      {view?.path.length ? (
        <Box sx={{ display: "flex", gap: 0.75, flexWrap: "wrap", mb: 1.5, fontSize: font.size.caption }}>
          <Link component="button" type="button" onClick={() => setFolderId(0)}>All folders</Link>
          {view.path.map((p) => <span key={p.id}>/ <Link component="button" type="button" onClick={() => setFolderId(p.id)}>{p.name}</Link></span>)}
        </Box>
      ) : null}
      {!view ? <LoadingBlock /> : (
        <Box sx={{ border: `1px solid ${color.hairline}`, borderRadius: radii.lg, bgcolor: color.raised, overflow: "hidden" }}>
          {view.folders.map((f) => (
            <Box key={f.id} component="button" type="button" onClick={() => { setQuery(""); setFolderId(f.id); }}
              sx={{ all: "unset", boxSizing: "border-box", display: "flex", gap: 1.5, alignItems: "center", width: "100%", px: 2, py: 1.25, cursor: "pointer", borderBottom: `1px solid ${color.hairline}`, "&:hover": { bgcolor: color.hoverFill }, "&:focus-visible": { outline: `2px solid ${color.focus}` } }}>
              <FolderOutlinedIcon sx={{ color: color.muted }} />
              <Typography sx={{ flex: 1, minWidth: 0, fontSize: font.size.body, overflowWrap: "anywhere" }}>{f.name}</Typography>
              <Typography sx={{ fontSize: font.size.label, color: color.muted }}>{f.kind === "deal" ? "Deal" : f.kind === "shared" ? "Shared" : ""} · {f.files} file{f.files === 1 ? "" : "s"}</Typography>
            </Box>
          ))}
          {view.files.map((file) => (
            <Box key={file.id} sx={{ display: "flex", gap: 1.5, alignItems: "flex-start", flexWrap: "wrap", px: 2, py: 1.25, borderBottom: `1px solid ${color.hairline}` }}>
              <InsertDriveFileOutlinedIcon sx={{ color: color.muted, mt: 0.25 }} />
              <Box sx={{ flex: "1 1 240px", minWidth: 0 }}>
                <Link href={salesApi.libraryDownloadUrl(file.id)} sx={{ fontSize: font.size.body, fontWeight: font.weight.semibold, overflowWrap: "anywhere" }}>{file.title}</Link>
                <Typography sx={{ fontSize: font.size.label, color: color.muted }}>
                  {file.file_type.toUpperCase()} · {size(file.size)} · v{file.version} · {file.source === "generated" ? "made by a plan" : `added by ${file.uploaded_by || "someone"}`} · added {workspaceTime(file.created_at)} · updated {workspaceTime(file.updated_at)}
                </Typography>
                {file.deal_name ? <Typography sx={{ fontSize: font.size.label, color: color.muted, overflowWrap: "anywhere" }}>Deal: {file.deal_name}</Typography> : null}
                {file.description ? <Typography sx={{ fontSize: font.size.label }}>{file.description}</Typography> : null}
              </Box>
              <StatusChip label={file.status === "approved" ? "Approved" : "Draft"} tone={file.status === "approved" ? "success" : "warning"} />
              <StatusChip label={file.sharing === "external" ? `Customers${file.review_date ? ` until ${file.review_date}` : ""}` : "Team only"} tone={file.shareable_problem ? "default" : "success"} />
              {isAdmin ? <PillButton size="small" variant="gray" onClick={() => setSharing(file)}>Sharing</PillButton> : null}
              {canManage ? <PillButton size="small" variant="text" onClick={() => setMoving(file)}>Move</PillButton> : null}
              {isAdmin ? <PillButton size="small" variant="text" onClick={() => setDeleting({ file, typed: "" })}>Delete</PillButton> : null}
            </Box>
          ))}
          {!view.folders.length && !view.files.length ? (
            <Box sx={{ p: 3 }}>
              <EmptyState compact title={search ? "Nothing matches" : atRoot ? "No folders yet" : "This folder is empty"}>
                {atRoot ? "Each deal gets its own folder the first time a file is added for it." : canManage ? "Add a PDF, Word, text or Markdown file (up to 10 MB)." : ""}
              </EmptyState>
            </Box>
          ) : null}
        </Box>
      )}
      <LoadMore hasMore={Boolean(view && view.next_offset !== null)} loading={loadingMore} onClick={() => void more()} />
      <AppDialog open={naming} onClose={() => setNaming(false)} title="New folder" titleId="new-folder-title"
        actions={<><PillButton variant="text" onClick={() => setNaming(false)}>Cancel</PillButton><PillButton disabled={!folderName.trim()} onClick={() => void newFolder()}>Create</PillButton></>}>
        <Box sx={{ pt: 1 }}>
          <TextField autoFocus fullWidth label={view?.folder ? `Inside “${view.folder.name}”` : "At the top level"} value={folderName} onChange={(e) => setFolderName(e.target.value)} />
        </Box>
      </AppDialog>
      <AppDialog open={deleting !== null} onClose={() => !deleteBusy && setDeleting(null)} title={deleting ? `Delete “${deleting.file.title}”?` : "Delete"} titleId="delete-file-title"
        actions={<><PillButton variant="text" disabled={deleteBusy} onClick={() => setDeleting(null)}>Cancel</PillButton>
          <PillButton variant="danger" disabled={deleteBusy || !deleting || deleting.typed.trim() !== deleting.file.title.trim()} onClick={() => void remove()}>Delete</PillButton></>}>
        {deleting ? (
          <Box sx={{ display: "grid", gap: 2, pt: 1 }}>
            <Typography sx={{ fontSize: font.size.caption }}>The file is removed for everyone. Steps that attach it must be changed first. To be sure, type the file&apos;s title.</Typography>
            <TextField autoFocus fullWidth label={deleting.file.title} value={deleting.typed} onChange={(e) => setDeleting({ ...deleting, typed: e.target.value })} />
          </Box>
        ) : null}
      </AppDialog>
      <MoveDialog file={moving} isAdmin={isAdmin} onClose={() => setMoving(null)} onMoved={() => { setMoving(null); toast("File moved.", { tone: "success" }); void load(); }} />
      <SharingDialog file={sharing} onClose={() => setSharing(null)} onSaved={() => { setSharing(null); void load(); }} />
    </PageBody>
  );
}
