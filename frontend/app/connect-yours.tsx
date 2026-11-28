"use client";

import { useEffect, useState } from "react";
import { Banner, PillButton } from "@/app/ui";
import { api } from "@/lib/api";

const COPY = {
  jira: "Connect your own Jira to see your board, briefing and roadmap. They are built from your Jira account and stay private to you.",
  cliq: "Connect your own Cliq to bring your chats into your briefing. Your messages stay private to you.",
} as const;

/** Shown on personal pages (board, chats, week, roadmap) until you connect your own Jira or Cliq. */
export function ConnectYours({ provider }: { provider: "jira" | "cliq" }) {
  const [connected, setConnected] = useState<boolean | null>(null);
  useEffect(() => {
    let live = true;
    api.health().then((health) => live && setConnected(Boolean(health[provider]))).catch(() => live && setConnected(null));
    return () => {
      live = false;
    };
  }, [provider]);
  if (connected !== false) return null;
  return (
    <Banner severity="info">
      {COPY[provider]}{" "}
      <PillButton size="small" variant="gray" href={`/settings/connections?provider=${provider}`} sx={{ ml: 1 }}>
        Connect {provider === "jira" ? "Jira" : "Cliq"}
      </PillButton>
    </Banner>
  );
}
