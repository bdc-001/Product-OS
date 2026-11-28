"use client";
import { color, font, typography } from "@/app/ui/tokens";
import { Suspense, useEffect, useState } from "react";
import Box from "@mui/material/Box";
import Typography from "@mui/material/Typography";
import { api, type Competitor } from "@/lib/api";
import { useRefresh } from "@/app/refresh";
import { useWorkspace } from "@/app/workspace";
import { PageBody, PillButton, Banner, SectionLayout, useSectionView, viewHref, type SectionNavGroup } from "@/app/ui";
import AutoAwesomeOutlinedIcon from "@mui/icons-material/AutoAwesomeOutlined";
import StarBorderRoundedIcon from "@mui/icons-material/StarBorderRounded";
import RefreshRoundedIcon from "@mui/icons-material/RefreshRounded";
import TravelExploreOutlinedIcon from "@mui/icons-material/TravelExploreOutlined";
import GroupsOutlinedIcon from "@mui/icons-material/GroupsOutlined";
import GavelOutlinedIcon from "@mui/icons-material/GavelOutlined";
import SignalFeed, { type FeedView } from "./signal-feed";
import CompetitorsPanel from "./competitors-panel";

const WATCH_VIEWS = ["news", "industry", "ai", "starred", "competitors"] as const;
type View = (typeof WATCH_VIEWS)[number];
const TITLES: Record<View, { title: string; subtitle: string }> = {
  news: { title: "Competitor news", subtitle: "What your competitors launch, price and announce, and where they appear in the news. Only items relevant to your market are shown." },
  industry: { title: "Industry & regulation", subtitle: "News from your industry and the regulations that apply to your market." },
  competitors: { title: "Competitors", subtitle: "The companies Market watch follows. News is searched for each one by name, and their blog, changelog and pricing page are read." },
  ai: { title: "AI to explore", subtitle: "Model and AI releases that could change what your product can do." },
  starred: { title: "Starred", subtitle: "Updates your team kept for later." },
};

function MarketWatch() {
  const canManage = useWorkspace().allows("marketwatch.manage"); // members read the feed
  const {tick}=useRefresh();
  const [tab]=useSectionView(WATCH_VIEWS);
  const [rivals,setRivals]=useState<Competitor[]>([]),[refreshTick,setRefreshTick]=useState(0),[busy,setBusy]=useState(false),[error,setError]=useState(""),[status,setStatus]=useState("");
  const load=()=>api.competitors().then(data=>setRivals(data.competitors));
  useEffect(()=>{load().catch(e=>setError(String(e)));},[tick]);
  async function refresh(){
    setBusy(true);setError("");setStatus("Checking sources…");
    try{
      if(tab==="ai"){
        const result=await api.refreshAINews();
        setRefreshTick(t=>t+1);await load();
        setStatus(result.error||`Sources refreshed${result.created!=null?` · ${result.created} new items`:""}.`);
      }else{
        const result=await api.refreshCompetitors();
        setRefreshTick(t=>t+1);await load();
        const n = result.created ?? 0;
        setStatus(n ? `Sources refreshed · ${n} new item${n===1?"":"s"}.` : "Sources refreshed · no new articles yet. Existing items stay until a source publishes something new.");
      }
    }catch(e){setError(String(e));setStatus("");}
    finally{setBusy(false);}
  }
  const watching = rivals.filter(r=>r.active!==false).length;
  const views: SectionNavGroup[] = [{ items: [
    { id: "news", label: "Competitor news", href: viewHref("/competitors", WATCH_VIEWS, "news"), icon: TravelExploreOutlinedIcon },
    { id: "industry", label: "Industry & regulation", href: viewHref("/competitors", WATCH_VIEWS, "industry"), icon: GavelOutlinedIcon },
    { id: "ai", label: "AI to explore", href: viewHref("/competitors", WATCH_VIEWS, "ai"), icon: AutoAwesomeOutlinedIcon },
    { id: "starred", label: "Starred", href: viewHref("/competitors", WATCH_VIEWS, "starred"), icon: StarBorderRoundedIcon },
  ] }, { items: [
    { id: "competitors", label: "Competitors", href: viewHref("/competitors", WATCH_VIEWS, "competitors"), icon: GroupsOutlinedIcon, count: rivals.length ? watching : null },
  ] }];
  const heading = TITLES[tab as View];
  return <SectionLayout label="Market watch" groups={views} active={tab}><PageBody>
    <Box sx={{display:"flex",justifyContent:"space-between",gap:2,flexWrap:"wrap",alignItems:"flex-start",mb:2.5}}>
      <Box sx={{minWidth:0,flex:"1 1 420px"}}>
        <Typography component="h1" sx={{...typography.title}}>{heading.title}</Typography>
        <Typography sx={{fontSize: font.size.body,color:color.muted,mt:0.5,maxWidth:720}}>{heading.subtitle}</Typography>
        {status?<Typography role="status" sx={{fontSize: font.size.label,color:color.muted,mt:1}}>{status}</Typography>:null}
      </Box>
      {canManage&&tab!=="starred"&&tab!=="competitors"?<Box sx={{display:"flex",gap:1,alignItems:"center",flexWrap:"wrap"}}><PillButton startIcon={<RefreshRoundedIcon/>} disabled={busy} onClick={refresh}>{busy?"Checking sources…":"Check for news"}</PillButton></Box>:null}
    </Box>
    {error?<Banner severity="error">{error}</Banner>:null}
    {tab==="competitors"
      ? <CompetitorsPanel rivals={rivals} canManage={canManage} reload={load}/>
      : <SignalFeed key={tab} view={tab as FeedView} rivals={rivals} tick={tick+refreshTick}/>}
  </PageBody></SectionLayout>;
}

export default function CompetitorsPage() {
  return <Suspense fallback={null}><MarketWatch /></Suspense>;
}
