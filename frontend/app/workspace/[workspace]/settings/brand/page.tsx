import { redirect } from "next/navigation";
import { workspacePath } from "@/lib/workspace-path";

/** Settings → Brand moved into Settings → Content design (its "Logos" section). Old links land there. */
export default async function BrandSettings({ params }: { params: Promise<{ workspace: string }> }) {
  const { workspace } = await params;
  redirect(workspacePath(workspace, "/settings/design"));
}
