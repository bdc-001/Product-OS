"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { currentWorkspaceSlug } from "@/lib/paths";

/** Default page size; matches the API's PAGE_SIZE. */
export const PAGE_SIZE = 20;
/** The API never returns more than this per request. */
export const MAX_PAGE_SIZE = 100;

export type Page<T> = { items: T[]; next: number | null };

// The last first page of each named list in this tab, so going back to a page shows its rows at once (no skeleton)
// while the list refreshes quietly behind them. Keyed by workspace, list name and filters.
const memory = new Map<string, Page<unknown>>();

/**
 * A server-paginated list: the first page loads when `key` changes (filters, search), `loadMore`
 * appends the next page, and `refresh` re-reads what is already shown (up to MAX_PAGE_SIZE rows)
 * so polling keeps visible rows current without fetching everything.
 */
export function usePaged<T extends { id: number }>(fetchPage: (offset: number, limit: number) => Promise<Page<T>>, key: string, name = "") {
  const memoryKey = name ? `${currentWorkspaceSlug() || ""}|${name}|${key}` : "";
  const remembered = memoryKey ? (memory.get(memoryKey) as Page<T> | undefined) : undefined;
  const [items, setItems] = useState<T[]>(() => remembered?.items ?? []);
  const [next, setNext] = useState<number | null>(() => remembered?.next ?? null);
  const [loading, setLoading] = useState(!remembered);
  const memoryRef = useRef(memoryKey);
  memoryRef.current = memoryKey;
  const [loadingMore, setLoadingMore] = useState(false);
  const [error, setError] = useState("");
  const latest = useRef(0);
  const fetcher = useRef(fetchPage);
  fetcher.current = fetchPage;
  const shown = useRef(0);
  shown.current = items.length;

  const load = useCallback(async (limit: number, quiet: boolean) => {
    const request = ++latest.current;
    if (!quiet) setLoading(true);
    try {
      const page = await fetcher.current(0, limit);
      if (request !== latest.current) return;
      if (memoryRef.current) memory.set(memoryRef.current, { items: page.items.slice(0, PAGE_SIZE), next: page.items.length > PAGE_SIZE ? PAGE_SIZE : page.next });
      setItems(current => quiet && current.length > page.items.length && page.next !== null
        // Rows past the refreshed window stay as they were; drop any that moved into the window.
        ? [...page.items, ...current.slice(page.items.length).filter(row => !page.items.some(item => item.id === row.id))]
        : page.items);
      setNext(quiet && shown.current > page.items.length && page.next !== null ? shown.current : page.next);
      setError("");
    } catch (err) {
      if (request === latest.current) setError(String(err));
    } finally {
      if (request === latest.current) setLoading(false);
    }
  }, []);

  useEffect(() => {
    const seen = memoryRef.current ? (memory.get(memoryRef.current) as Page<T> | undefined) : undefined;
    if (seen) {
      // Shown before: keep its rows on screen and refresh them quietly.
      setItems(seen.items); setNext(seen.next); setLoading(false);
      void load(PAGE_SIZE, true);
    } else {
      setItems([]); setNext(null); void load(PAGE_SIZE, false);
    }
  }, [key, load]);

  const refresh = useCallback(() => load(Math.min(MAX_PAGE_SIZE, Math.max(PAGE_SIZE, shown.current)), true), [load]);

  const loadMore = useCallback(async () => {
    if (next === null || loadingMore) return;
    const request = latest.current;
    setLoadingMore(true);
    try {
      const page = await fetcher.current(next, PAGE_SIZE);
      if (request !== latest.current) return;
      setItems(current => [...current, ...page.items.filter(row => !current.some(item => item.id === row.id))]);
      setNext(page.next);
    } catch (err) {
      setError(String(err));
    } finally {
      setLoadingMore(false);
    }
  }, [next, loadingMore]);

  return { items, setItems, hasMore: next !== null, loading, loadingMore, error, refresh, loadMore };
}
