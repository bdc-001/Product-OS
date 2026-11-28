"use client";

import { api } from "@/lib/api";
import { Suspense, useEffect, useState } from "react";
import { useSearchParams } from "next/navigation";
import { BoardModule } from "@/app/board-module";
import { ConnectYours } from "@/app/connect-yours";
import { EmptyState, PageBody, SectionLayout, type SectionNavGroup } from "@/app/ui";
import ViewKanbanOutlinedIcon from "@mui/icons-material/ViewKanbanOutlined";
import { useWsHref } from "@/lib/paths";

function JiraBoard() {
  const params = useSearchParams();
  const toHref = useWsHref();
  const [projects, setProjects] = useState<string[] | null>(null);
  const [error, setError] = useState("");
  useEffect(() => { api.platform().then(data => setProjects(Object.keys(data.boards || {}))).catch(e => setError(String(e))); }, []);
  if (error) return <PageBody><EmptyState>{error}</EmptyState></PageBody>;
  if (!projects) return <PageBody><EmptyState>Loading projects…</EmptyState></PageBody>;
  if (!projects.length) return <PageBody><ConnectYours provider="jira" /><EmptyState>Add the Jira projects to sync in your <a href={toHref("/settings/connections?provider=jira")}>Jira connection</a>.</EmptyState></PageBody>;
  const requested = (params.get("board") || "").toUpperCase();
  const board = projects.includes(requested) ? requested : projects[0];
  const views: SectionNavGroup[] = [{ items: projects.map((project) => ({ id: project, label: project, href: `/jira?board=${encodeURIComponent(project)}`, icon: ViewKanbanOutlinedIcon })) }];
  return (
    <SectionLayout label="Jira" groups={views} active={board}>
      <BoardModule key={board} board={board} projects={projects} />
    </SectionLayout>
  );
}

export default function JiraPage() {
  return (
    <Suspense
      fallback={
        <PageBody>
          <EmptyState>Opening Jira…</EmptyState>
        </PageBody>
      }
    >
      <JiraBoard />
    </Suspense>
  );
}
