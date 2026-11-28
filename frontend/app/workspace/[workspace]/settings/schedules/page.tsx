"use client";

/**
 * Settings -> Schedules (AC-4590): every pipeline's schedule on one page. Editing stays on each pipeline's page
 * (Settings -> Pipelines -> <pipeline> -> Schedule), so this page only reads `/api/pipelines`.
 */
import Box from "@mui/material/Box";
import Link from "@mui/material/Link";
import Table from "@mui/material/Table";
import TableBody from "@mui/material/TableBody";
import TableCell from "@mui/material/TableCell";
import TableContainer from "@mui/material/TableContainer";
import TableHead from "@mui/material/TableHead";
import TableRow from "@mui/material/TableRow";
import Typography from "@mui/material/Typography";
import NextLink from "next/link";
import { useCallback, useEffect, useState } from "react";
import { SettingsPage } from "@/app/workspace/[workspace]/settings/shared";
import { Banner, EmptyState, LoadingBlock, PillButton, StatusChip } from "@/app/ui";
import { describeSchedule, relativeTime } from "@/app/ui/platform";
import { color, font, radii } from "@/app/ui/tokens";
import { useWsHref } from "@/lib/paths";
import { platform, type Pipeline, type PipelinesResponse } from "@/lib/platform";

function scheduleState(p: Pipeline): { label: string; tone: "success" | "default" | "warning" } {
  if (!p.enabled) return { label: "Pipeline off", tone: "default" };
  if (p.auto_daily && !(p.schedule && p.schedule_enabled)) return { label: "Automatic", tone: "success" }; // Loop starts it once a day by itself
  if (!p.schedule || !p.schedule_enabled) return { label: "Manual only", tone: "default" };
  if (p.readiness?.status && p.readiness.status !== "ready") return { label: "Scheduled · needs setup", tone: "warning" };
  return { label: "Scheduled", tone: "success" };
}

export default function SchedulesSettings() {
  const wsHref = useWsHref();
  const [data, setData] = useState<PipelinesResponse | null>(null);
  const [error, setError] = useState("");
  const load = useCallback(() => {
    setError("");
    platform.pipelines().then(setData).catch((err) => setError(err instanceof Error ? err.message : String(err)));
  }, []);
  useEffect(() => { load(); }, [load]);

  // Scheduled pipelines first (soonest next run first), then manual ones by name.
  const rows = (data?.pipelines || []).slice().sort((a, b) => {
    const at = a.next_run_at || "", bt = b.next_run_at || "";
    if (at && bt) return at.localeCompare(bt);
    if (at || bt) return at ? -1 : 1;
    return a.name.localeCompare(b.name);
  });

  return (
    <SettingsPage subtitle={`When each pipeline runs on its own${data?.timezone ? `, in the workspace timezone (${data.timezone})` : ""}. Open a pipeline to change its schedule or run it now.`}>
      {error ? <Banner severity="error">{error} <PillButton size="small" variant="text" onClick={load}>Retry</PillButton></Banner> : null}
      {!data && !error ? <LoadingBlock rows={5} height={44} label="Loading schedules" /> : null}
      {data ? (
        rows.length ? (
          <TableContainer sx={{ border: `1px solid ${color.hairline}`, borderRadius: radii.xl, overflowX: "auto", bgcolor: color.raised }}>
            <Table size="small" sx={{ minWidth: 640 }} aria-label="Pipeline schedules">
              <TableHead>
                <TableRow>
                  {["Pipeline", "Schedule", "State", "Next run", "Last run"].map((label) => (
                    <TableCell key={label} sx={{ fontWeight: font.weight.semibold, whiteSpace: "nowrap" }}>{label}</TableCell>
                  ))}
                </TableRow>
              </TableHead>
              <TableBody>
                {rows.map((p) => {
                  const state = scheduleState(p);
                  return (
                    <TableRow key={p.id} hover>
                      <TableCell sx={{ minWidth: 180 }}>
                        <Link component={NextLink} href={wsHref(`/settings/pipelines/${p.id}`)} underline="hover" sx={{ fontWeight: font.weight.semibold, color: color.text }}>{p.name}</Link>
                        <Typography sx={{ fontSize: font.size.label, color: color.muted }}>{p.category_label}{p.personal ? " · runs for each member" : ""}</Typography>
                      </TableCell>
                      <TableCell>{p.auto_daily && !(p.schedule && p.schedule_enabled) ? "Once a day, by itself" : p.schedule ? describeSchedule(p.schedule) : "No schedule"}</TableCell>
                      <TableCell><StatusChip dot label={state.label} tone={state.tone} /></TableCell>
                      <TableCell sx={{ whiteSpace: "nowrap" }}>{p.next_run_at && state.label.startsWith("Scheduled") ? relativeTime(p.next_run_at) : "—"}</TableCell>
                      <TableCell sx={{ whiteSpace: "nowrap" }}>{p.last_run?.created_at ? `${relativeTime(p.last_run.created_at)} · ${p.last_run.status}` : "Never"}</TableCell>
                    </TableRow>
                  );
                })}
              </TableBody>
            </Table>
          </TableContainer>
        ) : (
          <EmptyState title="No pipelines">Pipelines appear here once the workspace has any.</EmptyState>
        )
      ) : null}
      <Box sx={{ fontSize: font.size.caption, color: color.muted }}>Times are shown relative to now. A schedule fires only while its pipeline is on and set up.</Box>
    </SettingsPage>
  );
}
