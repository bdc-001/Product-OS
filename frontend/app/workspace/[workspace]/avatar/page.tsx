"use client";

import { useWorkspace } from "@/app/workspace";
import AddRoundedIcon from "@mui/icons-material/AddRounded";
import Box from "@mui/material/Box";
import Link from "@mui/material/Link";
import Typography from "@mui/material/Typography";
import NextLink from "next/link";
import { usePathname, useRouter, useSearchParams } from "next/navigation";
import { Suspense, useCallback, useEffect, useMemo, useRef, useState } from "react";
import { VideoEditor } from "@/app/workspace/[workspace]/avatar/editor";
import { errorText, mk, seconds, statusTone, thumbnail, videoTitle } from "@/app/workspace/[workspace]/avatar/shared";
import { VideoViewer } from "@/app/workspace/[workspace]/avatar/viewer";
import { usePlatform } from "@/app/platform-state";
import { AppDialog, Banner, LoadingBlock, PageBody, PillButton, Segmented, LoadMore } from "@/app/ui";
import { PipelineIcon, ToneChip, relativeTime, requirementHref } from "@/app/ui/platform";
import { color, font, motion, radii } from "@/app/ui/tokens";
import { avatarApi, isEditable, isRendering, type AvatarVideo, type AvatarWorkspace, type VoiceRef } from "@/lib/avatar";

const POLL_MS = 8000;

function Service({ label, on, detail, provider }: { label: string; on: boolean; detail?: string; provider: string }) {
  const body = (
    <Box component="span" sx={{ display: "inline-flex", alignItems: "center", gap: 0.75, px: 1.1, py: 0.45, borderRadius: radii.pill, border: `1px solid ${color.hairline}`, bgcolor: color.raised, fontSize: font.size.caption, fontWeight: font.weight.semibold, color: on ? color.text : color.muted, whiteSpace: "nowrap" }}>
      <Box component="span" sx={{ width: 7, height: 7, borderRadius: radii.round, bgcolor: on ? color.success : color.hairlineHover }} />
      {label}
      {detail ? <Box component="span" sx={{ fontWeight: font.weight.medium, color: color.muted }}>· {detail}</Box> : null}
    </Box>
  );
  if (on) return body;
  return (
    <Link component={NextLink} href={requirementHref(provider)} underline="none" title={`Connect ${label}`}>
      {body}
    </Link>
  );
}

function balanceLabel(ws: AvatarWorkspace) {
  const { account } = ws;
  if (!account.configured) return "not connected";
  if (!account.reachable) return "unreachable";
  if (account.balance == null) return "";
  return `${account.balance.toLocaleString()}${account.currency ? ` ${account.currency}` : ""} left`;
}

function Hero({ ws, onNew }: { ws: AvatarWorkspace; onNew: () => void }) {
  return (
    <Box
      component="section"
      aria-label="Avatar studio"
      sx={{
        mb: 3,
        p: { xs: 2.25, md: 2.75 },
        borderRadius: radii.xl,
        border: `1px solid ${color.hairline}`,
        bgcolor: color.nav,
        display: "flex",
        gap: 2,
        alignItems: "flex-start",
        flexWrap: "wrap",
      }}
    >
      <PipelineIcon icon="avatar" category="marketing" size={48} />
      <Box sx={{ flex: "1 1 360px", minWidth: 0 }}>
        <Typography component="h1" sx={{ fontSize: font.size.title, fontWeight: font.weight.semibold, letterSpacing: "-0.02em" }}>
          Avatar studio
        </Typography>
        <Typography sx={{ mt: 0.5, fontSize: font.size.body, color: color.muted, lineHeight: 1.55, maxWidth: 680 }}>
          Presenter videos from your own photo avatar and voice. Pick a presenter and voice, write or draft the script, preview the narration, then render in HeyGen.
        </Typography>
        <Box sx={{ mt: 1.5, display: "flex", gap: 0.75, flexWrap: "wrap" }}>
          <Service label="HeyGen" provider="heygen" on={ws.account.configured && ws.account.reachable} detail={balanceLabel(ws)} />
          <Service label="Cartesia" provider="cartesia" on={ws.narrators.cartesia} />
          <Service label="ElevenLabs" provider="elevenlabs" on={ws.narrators.elevenlabs} />
          <Service label="AI script writer" provider="llm" on={ws.script_ready} />
        </Box>
      </Box>
      <PillButton startIcon={<AddRoundedIcon />} onClick={onNew}>
        New video
      </PillButton>
    </Box>
  );
}

function VideoRow({ video, selected, href }: { video: AvatarVideo; selected: boolean; href: string }) {
  const image = thumbnail(video);
  const tone = statusTone(video.status);
  return (
    <Box
      component={NextLink}
      href={href}
      scroll={false}
      aria-current={selected ? "page" : undefined}
      sx={{
        display: "flex",
        gap: 1.25,
        alignItems: "center",
        p: 1,
        borderRadius: radii.lg,
        textDecoration: "none",
        color: "inherit",
        bgcolor: selected ? color.selFill : "transparent",
        boxShadow: selected ? `inset 3px 0 0 ${mk.main}` : "none",
        transition: `background-color 0.2s ${motion.ease}`,
        "&:hover": { bgcolor: selected ? color.selFill : color.hoverFill },
        "&:focus-visible": { outline: `2px solid ${color.ink}`, outlineOffset: 1 },
      }}
    >
      <Box sx={{ width: 46, height: 46, borderRadius: radii.md, overflow: "hidden", bgcolor: color.hoverFill, flexShrink: 0 }}>
        {image ? <Box component="img" src={image} alt="" loading="lazy" sx={{ width: "100%", height: "100%", objectFit: "cover", display: "block" }} /> : null}
      </Box>
      <Box sx={{ minWidth: 0, flex: 1 }}>
        <Typography noWrap sx={{ fontSize: font.size.body, fontWeight: font.weight.semibold }}>
          {videoTitle(video)}
        </Typography>
        <Box sx={{ display: "flex", alignItems: "center", gap: 0.75, mt: 0.25, minWidth: 0 }}>
          <ToneChip tone={tone} size="sm" />
          <Typography noWrap sx={{ fontSize: font.size.micro, color: color.muted }}>
            {[video.duration != null ? seconds(video.duration) : video.words ? `~${seconds(video.estimated_seconds)}` : "", relativeTime(video.updated_at || video.created_at)].filter(Boolean).join(" · ")}
          </Typography>
        </Box>
      </Box>
    </Box>
  );
}

type Filter = "all" | "draft" | "ready";

function Library({ videos, selected, creating, onNew, hasMore, loadingMore, onLoadMore }: {
  videos: AvatarVideo[]; selected: number | null; creating: boolean; onNew: () => void; hasMore: boolean; loadingMore: boolean; onLoadMore: () => void;
}) {
  const [filter, setFilter] = useState<Filter>("all");
  const shown = videos.filter((video) => (filter === "all" ? true : filter === "ready" ? video.status === "completed" : isEditable(video) || isRendering(video)));
  const ready = videos.filter((video) => video.status === "completed").length;
  return (
    <Box component="nav" aria-label="Avatar videos" sx={{ position: { lg: "sticky" }, top: { lg: 16 }, display: "grid", gap: 1.25 }}>
      <Segmented
        value={filter}
        onChange={(id) => setFilter(id as Filter)}
        options={[
          { id: "all", label: `All ${videos.length}` },
          { id: "draft", label: `In progress ${videos.length - ready}` },
          { id: "ready", label: `Ready ${ready}` },
        ]}
      />
      <Box sx={{ display: "grid", gap: 0.25, maxHeight: { xs: 280, lg: "calc(100vh - 220px)" }, overflow: "auto", pr: 0.5 }}>
        {creating ? (
          <Box sx={{ display: "flex", gap: 1.25, alignItems: "center", p: 1, borderRadius: radii.lg, bgcolor: color.selFill, boxShadow: `inset 3px 0 0 ${mk.main}` }}>
            <Box sx={{ width: 46, height: 46, borderRadius: radii.md, display: "grid", placeItems: "center", bgcolor: mk.fill, color: mk.main }}>
              <AddRoundedIcon />
            </Box>
            <Typography sx={{ fontSize: font.size.body, fontWeight: font.weight.semibold }}>New video</Typography>
          </Box>
        ) : null}
        {shown.map((video) => (
          <VideoRow key={video.id} video={video} selected={video.id === selected} href={`/avatar?video=${video.id}`} />
        ))}
        <LoadMore hasMore={hasMore} loading={loadingMore} onClick={onLoadMore} label="Load more videos" />
        {!shown.length && !creating ? (
          <Box sx={{ p: 2, textAlign: "center" }}>
            <Typography sx={{ fontSize: font.size.caption, color: color.muted, mb: 1 }}>{filter === "ready" ? "No finished videos yet." : "Nothing here yet."}</Typography>
            <PillButton size="small" variant="gray" onClick={onNew}>
              Start a video
            </PillButton>
          </Box>
        ) : null}
      </Box>
    </Box>
  );
}

function Studio() {
  const { allows } = useWorkspace();
  const router = useRouter();
  const pathname = usePathname() || "/avatar";
  const params = useSearchParams();
  const { notify } = usePlatform();
  const [ws, setWs] = useState<AvatarWorkspace | null>(null);
  const [error, setError] = useState("");
  const [removing, setRemoving] = useState<AvatarVideo | null>(null);
  const [deleting, setDeleting] = useState(false);
  const statuses = useRef<Map<number, string>>(new Map());

  const absorb = useCallback(
    (next: AvatarWorkspace) => {
      for (const video of next.videos) {
        const before = statuses.current.get(video.id);
        if (before && before !== video.status && isRendering({ status: before as AvatarVideo["status"] })) {
          if (video.status === "completed") notify(`"${videoTitle(video)}" is ready.`, { tone: "success", href: `/avatar?video=${video.id}`, action: "Watch" });
          if (video.status === "failed") notify(`"${videoTitle(video)}" failed to render.`, { tone: "error", href: `/avatar?video=${video.id}`, action: "Open" });
        }
        statuses.current.set(video.id, video.status);
      }
      // Polling re-reads the first page; videos loaded with "Load more" stay below it.
      setWs((current) => {
        if (!current || current.videos.length <= next.videos.length || next.next_offset == null) return next;
        const extra = current.videos.slice(next.videos.length).filter((video) => !next.videos.some((item) => item.id === video.id));
        return { ...next, videos: [...next.videos, ...extra], next_offset: current.next_offset };
      });
    },
    [notify],
  );
  const [loadingMore, setLoadingMore] = useState(false);
  const loadMore = useCallback(async () => {
    if (ws?.next_offset == null) return;
    setLoadingMore(true);
    try {
      const page = await avatarApi.workspace(ws.next_offset);
      setWs((current) => current && {
        ...current,
        videos: [...current.videos, ...page.videos.filter((video) => !current.videos.some((item) => item.id === video.id))],
        next_offset: page.next_offset ?? null,
      });
    } catch (err) {
      setError(errorText(err, "Could not load more videos."));
    } finally {
      setLoadingMore(false);
    }
  }, [ws?.next_offset]);

  const load = useCallback(async () => {
    try {
      absorb(await avatarApi.workspace());
      setError("");
    } catch (err) {
      setError(errorText(err, "Could not load the avatar studio."));
    }
  }, [absorb]);

  useEffect(() => {
    void load();
  }, [load]);

  const active = Boolean(ws?.videos.some((video) => isRendering(video)));
  useEffect(() => {
    if (!active) return;
    const timer = window.setInterval(() => {
      if (!document.hidden) void load();
    }, POLL_MS);
    return () => window.clearInterval(timer);
  }, [active, load]);

  const param = params.get("video");
  const videos = useMemo(() => ws?.videos ?? [], [ws]);
  const canCreate = allows("media.create"); // members watch finished videos only
  const creating = canCreate && (param === "new" || (!param && Boolean(ws) && !videos.length));
  const selected = creating ? null : videos.find((video) => String(video.id) === param) ?? (param ? null : videos[0] ?? null);
  const missing = Boolean(ws && param && param !== "new" && !selected);

  const go = useCallback((value: string) => router.replace(`${pathname}?video=${value}`, { scroll: false }), [pathname, router]);

  const upsert = useCallback((video: AvatarVideo) => {
    statuses.current.set(video.id, video.status);
    setWs((current) => {
      if (!current) return current;
      const exists = current.videos.some((item) => item.id === video.id);
      return { ...current, videos: exists ? current.videos.map((item) => (item.id === video.id ? video : item)) : [video, ...current.videos] };
    });
  }, []);

  const voices = useMemo(() => {
    const seen = new Set<string>();
    const list: VoiceRef[] = [];
    for (const voice of [ws?.default_voice, ...(ws?.brand_voices || []), ...videos.map((video) => video.voice)]) {
      if (!voice?.id || seen.has(voice.id)) continue;
      seen.add(voice.id);
      list.push({ id: voice.id, name: voice.name });
    }
    return list;
  }, [videos, ws?.default_voice, ws?.brand_voices]);

  const duplicate = async (video: AvatarVideo) => {
    try {
      const copy = await avatarApi.duplicate(video.id);
      upsert(copy);
      go(String(copy.id));
    } catch (err) {
      notify(errorText(err), { tone: "error" });
    }
  };

  const remove = async () => {
    if (!removing) return;
    setDeleting(true);
    try {
      await avatarApi.remove(removing.id);
      const rest = videos.filter((video) => video.id !== removing.id);
      setWs((current) => (current ? { ...current, videos: rest } : current));
      setRemoving(null);
      go(rest[0] ? String(rest[0].id) : "new");
    } catch (err) {
      notify(errorText(err), { tone: "error" });
    } finally {
      setDeleting(false);
    }
  };

  if (!ws) {
    return (
      <PageBody>
        {error ? (
          <Banner severity="error">
            {error}{" "}
            <PillButton size="small" variant="text" onClick={() => void load()}>
              Retry
            </PillButton>
          </Banner>
        ) : (
          <LoadingBlock rows={3} height={120} label="Loading avatar studio" />
        )}
      </PageBody>
    );
  }

  return (
    <PageBody>
      {canCreate ? <Hero ws={ws} onNew={() => go("new")} /> : <Banner severity="info">View only · workspace admins create avatar videos.</Banner>}
      {ws.account.configured && !ws.account.reachable ? <Banner severity="warning">HeyGen did not respond: {ws.account.error || "check the API key in Connections."}</Banner> : null}
      <Box sx={{ display: "grid", gridTemplateColumns: { xs: "1fr", lg: "280px minmax(0, 1fr)" }, gap: { xs: 2.5, lg: 3.5 }, alignItems: "start" }}>
        <Library videos={videos} selected={selected?.id ?? null} creating={creating} onNew={() => go("new")} hasMore={ws?.next_offset != null} loadingMore={loadingMore} onLoadMore={() => void loadMore()} />
        <Box sx={{ minWidth: 0 }}>
          {missing ? (
            <Banner severity="info">
              That video no longer exists.{" "}
              <PillButton size="small" variant="text" onClick={() => go("new")}>
                Start a new one
              </PillButton>
            </Banner>
          ) : creating || (canCreate && selected && isEditable(selected)) ? (
            <VideoEditor
              key={selected?.id ?? "new"}
              ws={ws}
              video={selected}
              voices={voices}
              onChange={upsert}
              onCreated={(video) => {
                upsert(video);
                go(String(video.id));
              }}
              onDelete={selected ? () => setRemoving(selected) : undefined}
            />
          ) : selected ? (
            <VideoViewer video={selected} onChange={upsert} onDuplicate={canCreate ? () => void duplicate(selected) : undefined} onDelete={canCreate ? () => setRemoving(selected) : undefined} />
          ) : null}
        </Box>
      </Box>
      <AppDialog
        open={Boolean(removing)}
        onClose={() => !deleting && setRemoving(null)}
        title="Delete this video?"
        titleId="delete-avatar-video"
        maxWidth="xs"
        actions={
          <>
            <PillButton variant="text" onClick={() => setRemoving(null)} disabled={deleting}>
              Keep it
            </PillButton>
            <PillButton onClick={() => void remove()} disabled={deleting} sx={{ bgcolor: color.danger, "&:hover": { bgcolor: color.danger } }}>
              {deleting ? "Deleting…" : "Delete"}
            </PillButton>
          </>
        }
      >
        <Typography sx={{ fontSize: font.size.body, color: color.muted, lineHeight: 1.55 }}>
          {removing ? `"${videoTitle(removing)}"` : "This video"} and its files are removed from this workspace. Anything already in HeyGen stays in your HeyGen account.
        </Typography>
      </AppDialog>
    </PageBody>
  );
}

export default function AvatarPage() {
  return (
    <Suspense fallback={<PageBody><LoadingBlock rows={3} height={120} label="Loading avatar studio" /></PageBody>}>
      <Studio />
    </Suspense>
  );
}
