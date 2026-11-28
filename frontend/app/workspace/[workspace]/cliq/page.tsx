"use client";

import { Box, Button, Skeleton, TextField, Typography, Snackbar } from "@mui/material";
import { Suspense, useEffect, useMemo, useState } from "react";
import { api, peekGet, type CliqBriefing, type CliqDigestItem } from "@/lib/api";
import { ConnectYours } from "@/app/connect-yours";
import { useRefresh } from "@/app/refresh";
import { Banner, EmptyState, FrostCard, PageBody, PageHeader, PagedList, PillButton, SectionLayout, StatusChip, useSectionView, viewHref, type SectionNavGroup } from "@/app/ui";
import EventRepeatOutlinedIcon from "@mui/icons-material/EventRepeatOutlined";
import ForumOutlinedIcon from "@mui/icons-material/ForumOutlined";
import HandshakeOutlinedIcon from "@mui/icons-material/HandshakeOutlined";
import MarkChatUnreadOutlinedIcon from "@mui/icons-material/MarkChatUnreadOutlined";
import { font, radii } from "@/app/ui/tokens";

const views = [
  { id: "unanswered", label: "Needs a response", empty: "No unanswered messages in this window." },
  { id: "promises", label: "Commitments", empty: "No open commitments in this window." },
  { id: "follow_up_tomorrow", label: "Follow-ups", empty: "No upcoming follow-ups in this window." },
  { id: "conversations", label: "Conversations", empty: "No conversations in this window." },
] as const;
type View = typeof views[number]["id"];

const VIEW_IDS = views.map((item) => item.id) as View[];
const VIEW_ICONS: Record<View, typeof MarkChatUnreadOutlinedIcon> = { unanswered: MarkChatUnreadOutlinedIcon, promises: HandshakeOutlinedIcon, follow_up_tomorrow: EventRepeatOutlinedIcon, conversations: ForumOutlinedIcon };

function Cliq() {
  const { tick } = useRefresh();
  const [digest, setDigest] = useState<CliqBriefing | null>(() => peekGet<CliqBriefing>("/api/cliq/digest") ?? null);
  const [error, setError] = useState("");
  const [view] = useSectionView(VIEW_IDS);
  const [query, setQuery] = useState("");
  const [loading, setLoading] = useState(false);
  const [attempt, setAttempt] = useState(0);
  const [pending, setPending] = useState(false);
  const [hidden, setHidden] = useState<{ key: string; title: string } | null>(null);

  useEffect(() => {
    let active = true;
    setLoading(true); setError("");
    api.cliqDigest().then(data => { if (active) setDigest(data); }).catch(e => { if (active) setError(String(e)); }).finally(() => { if (active) setLoading(false); });
    return () => { active = false; };
  }, [tick, attempt]);

  async function hide(item: CliqDigestItem) {
    setPending(true); setError("");
    try {
      const result = await api.hideCard({ card_key: item.card_key, title: item.title || item.chat || item.body || "Conversation" });
      setHidden({ key: result.card_key, title: item.title || item.chat || "Conversation" });
      setDigest(await api.cliqDigest());
    } catch (e) { setError(String(e)); } finally { setPending(false); }
  }
  async function undo() {
    if (!hidden) return;
    setPending(true);
    try { await api.unhideCard(hidden.key); setHidden(null); setDigest(await api.cliqDigest()); }
    catch (e) { setError(String(e)); } finally { setPending(false); }
  }

  const all = digest?.[view] || [];
  const items = useMemo(() => all.filter(item => [item.title, item.chat, item.from, item.body, item.summary, item.action, ...(item.people || [])].join(" ").toLowerCase().includes(query.trim().toLowerCase())), [all, query]);
  const nav: SectionNavGroup[] = [{ items: views.map((item) => ({ id: item.id, label: item.label, href: viewHref("/cliq", VIEW_IDS, item.id), icon: VIEW_ICONS[item.id], count: digest ? digest[item.id]?.length || 0 : null })) }];
  return <SectionLayout label="Cliq" groups={nav} active={view}><PageBody>
    <PageHeader title="Cliq" subtitle={digest?.window_label || "Conversations and commitments that need your attention."} />
    <ConnectYours provider="cliq" />
    {error && <Banner severity="error">{error} <PillButton variant="text" disabled={loading} onClick={() => setAttempt(n => n + 1)}>Try again</PillButton></Banner>}
    {digest?.ingest_error && <Banner severity="warning">{digest.ingest_error} <a href="/settings/connections?provider=cliq">Check your Cliq connection</a></Banner>}
    {digest?.stale && !digest.ingest_error && <Banner severity="info">Showing stored conversations. Refresh sources to fetch new messages.</Banner>}
    <Box sx={{ display: "flex", gap: 1.5, flexWrap: "wrap", alignItems: "center", mb: 3 }}>
      <TextField label="Search conversations or people" value={query} onChange={e => setQuery(e.target.value)} sx={{ flex: 1, minWidth: 200 }} />
      {query && <PillButton variant="text" onClick={() => setQuery("")}>Clear search</PillButton>}
      <PillButton variant="text" disabled={loading} onClick={() => setAttempt(n => n + 1)}>{loading ? "Loading…" : "Reload digest"}</PillButton>
    </Box>
    {loading && !digest ? <Box role="status" aria-label="Loading conversations">{[0,1,2].map(n => <Skeleton key={n} height={150} />)}</Box> : !digest && error ? null : <>
      <Typography variant="caption" color="text.secondary" sx={{ display: "block", mb: 1.5 }} aria-live="polite">{items.length} {items.length === 1 ? "conversation" : "conversations"}{query ? ` matching “${query}”` : ""}</Typography>
      <PagedList items={items} resetKey={`${view}-${query}`} getKey={(item, index) => item.card_key || `${item.title}-${index}`} empty={<EmptyState>{query ? "No conversations match your search." : views.find(item => item.id === view)?.empty}</EmptyState>} renderItem={item => <FrostCard>
        <Box sx={{ display: "flex", justifyContent: "space-between", gap: 2, alignItems: "flex-start" }}>
          <Box sx={{ minWidth: 0 }}><Typography variant="h6" sx={{ overflowWrap: "anywhere" }}>{item.title || item.chat || item.from || "Conversation"}</Typography>{item.chat && item.chat !== item.title && <Typography variant="caption" color="text.secondary">{item.chat}</Typography>}</Box>
          <PillButton variant="text" disabled={pending} onClick={() => hide(item)}>Hide</PillButton>
        </Box>
        <Typography sx={{ mt: 1.5, fontSize: font.size.bodyLg, overflowWrap: "anywhere", whiteSpace: "pre-wrap" }}>{item.body || item.summary}</Typography>
        {item.action && <Box sx={{ mt: 2, p: 1.5, bgcolor: "action.hover", borderRadius: radii.xl }}><Typography variant="caption" color="text.secondary">Next step</Typography><Typography variant="body2">{item.action}</Typography></Box>}
        {item.why && <Box component="details" sx={{ mt: 1.5 }}><Typography component="summary" sx={{ cursor: "pointer", fontSize: font.size.caption, color: "text.secondary" }}>Why this matters</Typography><Typography variant="body2" sx={{ mt: 1 }}>{item.why}</Typography></Box>}
        <Box sx={{ display: "flex", alignItems: "center", gap: 1, flexWrap: "wrap", mt: 2 }}>{(item.people || []).map(person => <StatusChip key={person} label={person} />)}</Box>
      </FrostCard>} />
    </>}
    <Snackbar open={Boolean(hidden)} onClose={() => setHidden(null)} message={`${hidden?.title || "Conversation"} hidden`} action={<Button color="inherit" disabled={pending} onClick={undo}>Undo</Button>} />
  </PageBody></SectionLayout>;
}

export default function CliqPage() {
  return <Suspense fallback={null}><Cliq /></Suspense>;
}
