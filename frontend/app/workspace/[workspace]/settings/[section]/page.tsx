import { notFound, redirect } from "next/navigation";
import { workspacePath } from "@/lib/workspace-path";

const MOVED: Record<string, string> = {
  integrations: "/settings/connections",
  models: "/settings/connections?provider=llm",
  content: "/settings/connections",
  mail: "/settings/connections?provider=smtp",
};

export default async function SettingsSection({ params }: { params: Promise<{ workspace: string; section: string }> }) {
  const { workspace, section } = await params;
  const target = MOVED[section];
  if (!target) notFound();
  redirect(workspacePath(workspace, target));
}
