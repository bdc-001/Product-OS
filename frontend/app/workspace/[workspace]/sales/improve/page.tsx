"use client";

import SchoolOutlinedIcon from "@mui/icons-material/SchoolOutlined";
import SearchRoundedIcon from "@mui/icons-material/SearchRounded";
import Box from "@mui/material/Box";
import InputAdornment from "@mui/material/InputAdornment";
import Link from "@mui/material/Link";
import TextField from "@mui/material/TextField";
import Typography from "@mui/material/Typography";
import NextLink from "next/link";
import { useCallback, useEffect, useState } from "react";
import { Banner, EmptyState, LoadMore, LoadingBlock, PageBody, PageHeader, PillButton, Segmented, StatusChip, useToast } from "@/app/ui";
import { color, font, radii } from "@/app/ui/tokens";
import { useWorkspace } from "@/app/workspace";
import { useWsHref } from "@/lib/paths";
import { salesApi, type ImproveItem } from "@/lib/sales";
import { SourceDialog } from "../[id]/sources";
import { message, useDebounced } from "../shared";

/** Sales → Improve: objections and knowledge gaps across open deals, each with the customer's and our own words. */
export default function ImprovePage() {
  const toast = useToast();
  const href = useWsHref();
  const { allows } = useWorkspace();
  const canManage = allows("sales.manage");
  const [kind, setKind] = useState("all");
  const [query, setQuery] = useState("");
  const search = useDebounced(query.trim());
  const [items, setItems] = useState<ImproveItem[] | null>(null);
  const [next, setNext] = useState<number | null>(null);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState<number | null>(null);
  const [source, setSource] = useState<number | null>(null);
  const load = useCallback(async () => {
    try {
      const page = await salesApi.improve({ kind: kind === "all" ? "" : kind, q: search });
      setItems(page.items);
      setNext(page.next_offset);
      setError("");
    } catch (err) {
      setError(message(err));
    }
  }, [kind, search]);
  useEffect(() => { void load(); }, [load]);

  async function note(item: ImproveItem) {
    setBusy(item.id);
    try {
      const started = await salesApi.learningNote(item.id);
      if (!started.asset_id) {
        toast("Writing the learning note… it appears here when ready.", { tone: "info" });
        for (let n = 0; n < 60; n += 1) {  // up to about 3 minutes
          await new Promise((resolve) => window.setTimeout(resolve, 3000));
          const page = await salesApi.improve({ kind: kind === "all" ? "" : kind, q: search });
          const found = page.items.find((i) => i.id === item.id);
          if (found?.asset_id || !found) break;
        }
      }
      toast("Learning note added to Content library → Shared sales content → Sales learning (team only).", { tone: "success" });
      await load();
    } catch (err) {
      const text = message(err);
      if (!/AI models/i.test(text)) toast(text, { tone: "error" });
    } finally {
      setBusy(null);
    }
  }
  async function more() {
    if (next === null) return;
    const page = await salesApi.improve({ kind: kind === "all" ? "" : kind, q: search, offset: next });
    setItems((current) => [...(current || []), ...page.items]);
    setNext(page.next_offset);
  }

  return (
    <PageBody>
      <PageHeader title="Improve" subtitle="What the team can learn from its deals: objections and questions customers raised that we could not answer well. Only items both confident and useful (80/100 or more), proven by the customer's own words." />
      {error ? <Banner severity="error">{error}</Banner> : null}
      <Box sx={{ display: "flex", gap: 1.5, flexWrap: "wrap", mb: 2, alignItems: "center" }}>
        <Box sx={{ width: { xs: "100%", sm: 360 } }}>
          <Segmented value={kind} onChange={setKind} options={[{ id: "all", label: "All" }, { id: "objection", label: "Objections" }, { id: "knowledge_gap", label: "Knowledge gaps" }]} />
        </Box>
        <TextField size="small" placeholder="Search topics or companies" value={query} onChange={(e) => setQuery(e.target.value)} sx={{ flex: "1 1 240px" }}
          slotProps={{ input: { startAdornment: <InputAdornment position="start"><SearchRoundedIcon fontSize="small" /></InputAdornment> }, htmlInput: { "aria-label": "Search" } }} />
      </Box>
      {items === null ? <LoadingBlock /> : !items.length ? (
        <EmptyState icon={SchoolOutlinedIcon} title="Nothing to learn from yet">Items appear when a prepared deal shows a clear customer need we could not meet. Weak guesses are never listed.</EmptyState>
      ) : (
        <Box component="ul" sx={{ listStyle: "none", m: 0, p: 0, display: "grid", gap: 1.5 }}>
          {items.map((item) => (
            <Box component="li" key={item.id} sx={{ border: `1px solid ${color.hairline}`, borderRadius: radii.xl, bgcolor: color.raised, p: { xs: 2, md: 2.5 }, display: "grid", gap: 0.75 }}>
              <Box sx={{ display: "flex", gap: 1, alignItems: "center", flexWrap: "wrap" }}>
                <StatusChip label={item.kind === "objection" ? "Objection" : "Knowledge gap"} tone={item.kind === "objection" ? "warning" : "info"} />
                <Typography sx={{ fontSize: font.size.body, fontWeight: font.weight.semibold, flex: 1, minWidth: 0 }}>{item.topic}</Typography>
                <Typography sx={{ fontSize: font.size.label, color: color.muted }}>confidence {item.confidence} · usefulness {item.usefulness}</Typography>
              </Box>
              <Link component={NextLink} href={href(`/sales/${item.deal_id}`)} sx={{ fontSize: font.size.label }}>{item.deal_name || item.company}</Link>
              <Typography sx={{ fontSize: font.size.caption }}><b>Customer:</b> <Link component="button" type="button" onClick={() => setSource(item.need_proof.source_id)}>“{item.need_proof.quote}”</Link></Typography>
              <Typography sx={{ fontSize: font.size.caption }}><b>What we said:</b> <Link component="button" type="button" onClick={() => setSource(item.answer_proof.source_id)}>“{item.answer_proof.quote}”</Link></Typography>
              {item.better_approach ? <Typography sx={{ fontSize: font.size.caption }}><b>Better:</b> {item.better_approach}</Typography> : null}
              {item.missing_material ? <Typography sx={{ fontSize: font.size.caption }}><b>Missing:</b> {item.missing_material}{item.suggested_owner ? ` (who can help: ${item.suggested_owner})` : ""}</Typography> : null}
              {canManage ? (
                <Box>
                  {item.asset_id ? <PillButton size="small" variant="gray" href={salesApi.libraryDownloadUrl(item.asset_id)}>Open learning note</PillButton>
                    : <PillButton size="small" disabled={busy === item.id} onClick={() => void note(item)}>{busy === item.id ? "Writing…" : "Create learning note"}</PillButton>}
                </Box>
              ) : null}
            </Box>
          ))}
        </Box>
      )}
      <LoadMore hasMore={next !== null} onClick={() => void more()} />
      <SourceDialog sourceId={source} onClose={() => setSource(null)} />
    </PageBody>
  );
}
