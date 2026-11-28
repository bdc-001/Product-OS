"use client";
import AssignmentLateOutlinedIcon from "@mui/icons-material/AssignmentLateOutlined";
import CalendarTodayOutlinedIcon from "@mui/icons-material/CalendarTodayOutlined";
import FactCheckOutlinedIcon from "@mui/icons-material/FactCheckOutlined";
import MoreHorizRoundedIcon from "@mui/icons-material/MoreHorizRounded";
import { Suspense } from "react";
import { HomeView } from "@/app/home-view";
import { EmptyState, PageBody, SectionLayout, useSectionView, viewHref, type SectionNavGroup } from "@/app/ui";
import { WEEK_TABS, type WeekView } from "@/lib/pulse";

const WEEK_VIEWS = WEEK_TABS.map((tab) => tab.id) as WeekView[];
const WEEK_ICONS: Record<WeekView, typeof CalendarTodayOutlinedIcon> = { week: CalendarTodayOutlinedIcon, other: MoreHorizRoundedIcon, uat: FactCheckOutlinedIcon, none: AssignmentLateOutlinedIcon };

function Week() {
  const [view] = useSectionView(WEEK_VIEWS);
  const views: SectionNavGroup[] = [{ items: WEEK_TABS.map((tab) => ({ id: tab.id, label: tab.label, href: viewHref("/week", WEEK_VIEWS, tab.id), icon: WEEK_ICONS[tab.id] })) }];
  return (
    <SectionLayout label="This week" groups={views} active={view}>
      <HomeView />
    </SectionLayout>
  );
}

export default function WeekPage() {
  return (
    <Suspense
      fallback={
        <PageBody>
          <EmptyState>Loading…</EmptyState>
        </PageBody>
      }
    >
      <Week />
    </Suspense>
  );
}
