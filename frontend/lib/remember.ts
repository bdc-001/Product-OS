import { currentWorkspaceSlug } from "@/lib/paths";

/**
 * The last data a page showed, for this tab and workspace, so going back to a page shows it at once (no skeleton)
 * while the page loads fresh data behind it. Pages that use `usePaged` get the same through its `name`.
 */
const store = new Map<string, unknown>();
const scoped = (key: string) => `${currentWorkspaceSlug() || ""}|${key}`;

export function remembered<T>(key: string): T | undefined {
  return store.get(scoped(key)) as T | undefined;
}

export function remember<T>(key: string, value: T): T {
  store.set(scoped(key), value);
  return value;
}
