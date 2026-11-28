"use client";

import Box from "@mui/material/Box";
import Typography from "@mui/material/Typography";
import { useEffect, useState, type ReactNode } from "react";
import { StatusChip, type StatusTone } from "@/app/ui";
import { color, font } from "@/app/ui/tokens";
import { dueLabel } from "@/lib/sales";

/** Error text for a banner (never "Error: …"). */
export const message = (err: unknown) => (err instanceof Error ? err.message : String(err));

export function useDebounced<T>(value: T, ms = 300): T {
  const [current, setCurrent] = useState(value);
  useEffect(() => {
    const timer = setTimeout(() => setCurrent(value), ms);
    return () => clearTimeout(timer);
  }, [value, ms]);
  return current;
}

const STAGE_TONES: Record<string, StatusTone> = {
  discovery: "default",
  evaluation: "info",
  poc: "info",
  "security review": "warning",
  procurement: "warning",
  won: "success",
  lost: "danger",
};

export function stageTone(stage: string): StatusTone {
  return STAGE_TONES[(stage || "").trim().toLowerCase()] || "default";
}

export function StageChip({ stage }: { stage: string }) {
  return <StatusChip label={stage || "No stage"} tone={stageTone(stage)} dot wrap />;
}

/** A due day: "Overdue · 12 Nov" in the danger colour, "Today" in the brand colour, otherwise muted. */
export function DueText({ day, done = false }: { day: string | null | undefined; done?: boolean }) {
  const due = dueLabel(day);
  const tone = done ? color.muted : due.tone === "danger" ? color.danger : due.tone === "brand" ? color.brandText : color.muted;
  return (
    <Box component="span" sx={{ fontSize: font.size.label, color: tone, fontWeight: !done && due.tone !== "default" ? font.weight.medium : font.weight.regular, whiteSpace: "nowrap" }}>
      {due.label}
    </Box>
  );
}

/** A labelled value in a details list. */
export function Field({ label, children }: { label: string; children: ReactNode }) {
  return (
    <Box sx={{ minWidth: 0 }}>
      <Typography sx={{ fontSize: font.size.label, color: color.muted }}>{label}</Typography>
      <Typography component="div" sx={{ fontSize: font.size.body, color: color.text, overflowWrap: "anywhere", mt: 0.25 }}>{children || <Box component="span" sx={{ color: color.muted }}>Not set</Box>}</Typography>
    </Box>
  );
}
