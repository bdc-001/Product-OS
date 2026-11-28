"use client";
import { usePagePath } from "@/lib/paths";

import type { ReactNode } from "react";
import { settingsSection, visibleSettings } from "@/app/navigation";
import { SectionLayout, type SectionNavGroup } from "@/app/ui";
import { useWorkspace } from "@/app/workspace";
import { prefetchSection } from "@/lib/prefetch";

export default function SettingsLayout({ children }: { children: ReactNode }) {
  const path = usePagePath() || "/settings";
  const active = settingsSection(path)?.href || "/settings";
  const { me, marketingOnly, salesEnabled, levelOf } = useWorkspace();
  const links = visibleSettings(marketingOnly, salesEnabled, me ? levelOf : null);
  // A group with no visible link is not shown.
  const groups: SectionNavGroup[] = Array.from(new Set(links.map((link) => link.group))).map((group) => ({
    label: group,
    items: links
      .filter((link) => link.group === group)
      .map((link) => ({ id: link.href, label: link.label, href: link.href, icon: link.Icon, onHover: () => prefetchSection(link.href) })),
  }));
  return (
    <SectionLayout label="Settings" groups={groups} active={active}>
      {children}
    </SectionLayout>
  );
}
