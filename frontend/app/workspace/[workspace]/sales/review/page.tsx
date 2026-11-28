"use client";

import FactCheckOutlinedIcon from "@mui/icons-material/FactCheckOutlined";
import Box from "@mui/material/Box";
import Link from "@mui/material/Link";
import Typography from "@mui/material/Typography";
import NextLink from "next/link";
import { useCallback, useEffect, useState } from "react";
import { Banner, EmptyState, LoadMore, LoadingBlock, PageBody, PageHeader, PillButton, useToast } from "@/app/ui";
import { color, font, radii } from "@/app/ui/tokens";
import { useWorkspace } from "@/app/workspace";
import { useWsHref } from "@/lib/paths";
import { salesApi, workspaceTime, type ReviewItem } from "@/lib/sales";
import { SourceDialog } from "../[id]/sources";
import { message } from "../shared";

/** Sales → Review: found meetings, recordings and emails that may belong to a deal. Nothing here is evidence until
 *  someone picks the deal it is about (or says it is about none of them). */
export default function SalesReviewPage() {
  const toast = useToast();
  const href = useWsHref();
  const { allows } = useWorkspace();
  const canManage = allows("sales.manage");
  const [items, setItems] = useState<ReviewItem[] | null>(null);
  const [next, setNext] = useState<number | null>(null);
  const [error, setError] = useState("");
  const [viewing, setViewing] = useState<number | null>(null);
  const [loadingMore, setLoadingMore] = useState(false);

  const load = useCallback(async () => {
    try {
      const page = await salesApi.review({});
      setItems(page.items);
      setNext(page.next_offset);
      setError("");
    } catch (err) {
      setError(message(err));
    }
  }, []);
  useEffect(() => { void load(); }, [load]);

  async function decide(sourceId: number, accept: boolean) {
    try {
      await (accept ? salesApi.confirmSource(sourceId) : salesApi.rejectSource(sourceId));
      await load();
    } catch (err) {
      toast(message(err), { tone: "error" });
    }
  }
  async function noneOfThem(item: ReviewItem) {
    try {
      for (const deal of item.deals) await salesApi.rejectSource(deal.source_id);
      await load();
    } catch (err) {
      toast(message(err), { tone: "error" });
    }
  }
  async function more() {
    if (next === null) return;
    setLoadingMore(true);
    try {
      const page = await salesApi.review({ offset: next });
      setItems((current) => [...(current || []), ...page.items]);
      setNext(page.next_offset);
    } catch (err) {
      toast(message(err), { tone: "error" });
    } finally {
      setLoadingMore(false);
    }
  }

  return (
    <PageBody>
      <PageHeader title="Review matches" subtitle="Meetings, recordings and emails that may belong to a deal. They become evidence only when someone picks the deal." />
      {error ? <Banner severity="error">{error}</Banner> : null}
      {items === null ? <LoadingBlock /> : !items.length ? (
        <EmptyState icon={FactCheckOutlinedIcon} title="Nothing to review">Possible matches appear here when only a company's email domain fits, or more than one deal does.</EmptyState>
      ) : (
        <Box component="ul" sx={{ listStyle: "none", m: 0, p: 0, display: "grid", gap: 1.5 }}>
          {items.map((item) => (
            <Box component="li" key={item.id} sx={{ border: `1px solid ${color.hairline}`, borderRadius: radii.xl, bgcolor: color.raised, p: { xs: 2, md: 2.5 }, display: "grid", gap: 0.75, minWidth: 0 }}>
              <Link component="button" type="button" onClick={() => setViewing(item.id)} underline="hover" sx={{ fontSize: font.size.body, fontWeight: font.weight.semibold, color: color.ink, textAlign: "left", overflowWrap: "anywhere" }}>
                {item.title}
              </Link>
              <Typography sx={{ fontSize: font.size.label, color: color.muted }}>
                {item.provider_label}{item.occurred_at ? ` · ${workspaceTime(item.occurred_at)}` : ""}{item.found_by ? ` · found by ${item.found_by}` : ""}
              </Typography>
              {item.participants.some((p) => !p.internal) ? (
                <Typography sx={{ fontSize: font.size.label }}>With {item.participants.filter((p) => !p.internal).map((p) => p.name || p.email).slice(0, 5).join(", ")}</Typography>
              ) : null}
              {item.snippet ? <Typography sx={{ fontSize: font.size.caption, color: color.text, overflowWrap: "anywhere" }}>{item.snippet}</Typography> : null}
              <Box sx={{ display: "grid", gap: 1, mt: 1 }}>
                {item.deals.map((deal) => (
                  <Box key={deal.source_id} sx={{ display: "flex", gap: 1, alignItems: "center", flexWrap: "wrap", p: 1, borderRadius: radii.md, bgcolor: color.hoverFill }}>
                    <Box sx={{ flex: "1 1 220px", minWidth: 0 }}>
                      <Link component={NextLink} href={href(`/sales/${deal.deal_id}`)} sx={{ fontSize: font.size.caption, fontWeight: font.weight.semibold }}>{deal.name}</Link>
                      <Typography sx={{ fontSize: font.size.label, color: color.muted }}>{deal.reason_label}{deal.reason_detail ? `: ${deal.reason_detail}` : ""}</Typography>
                    </Box>
                    {canManage ? <PillButton size="small" onClick={() => void decide(deal.source_id, true)}>Belongs to this deal</PillButton> : null}
                    {canManage && item.deals.length === 1 ? <PillButton size="small" variant="gray" onClick={() => void decide(deal.source_id, false)}>Not this deal</PillButton> : null}
                  </Box>
                ))}
                {canManage && item.deals.length > 1 ? <Box><PillButton size="small" variant="gray" onClick={() => void noneOfThem(item)}>None of these deals</PillButton></Box> : null}
              </Box>
            </Box>
          ))}
        </Box>
      )}
      <LoadMore hasMore={next !== null} loading={loadingMore} onClick={() => void more()} />
      <SourceDialog sourceId={viewing} onClose={() => setViewing(null)} />
    </PageBody>
  );
}
