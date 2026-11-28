"use client";

import { useState } from "react";
import { Alert, Box, Button, Dialog, DialogActions, DialogContent, DialogTitle, Paper, Typography } from "@mui/material";
import Stack from "@/app/ui/stack";
import { LoadMore } from "@/app/ui";
import { usePaged } from "@/lib/paged";
import { marketingApi, type ReviewWindow } from "@/lib/marketing";
import { font } from "@/app/ui/tokens";

// Discovery windows that failed 3 runs in a row. They are skipped until an admin clicks Retry, which
// gives the window one more try and starts discovery now.
export default function DiscoveryReview({ open, canRetry, onClose, onRetried }: {
  open: boolean; canRetry: boolean; onClose: () => void; onRetried: (message: string) => void;
}) {
  return <Dialog open={open} onClose={onClose} maxWidth="md" fullWidth>
    <DialogTitle>Discovery windows to review</DialogTitle>
    {open && <ReviewList canRetry={canRetry} onRetried={onRetried} />}
    <DialogActions><Button onClick={onClose}>Close</Button></DialogActions>
  </Dialog>;
}

function ReviewList({ canRetry, onRetried }: { canRetry: boolean; onRetried: (message: string) => void }) {
  const list = usePaged<ReviewWindow>(async (offset, limit) => {
    const page = await marketingApi.reviewWindows(offset, limit);
    return { items: page.windows, next: page.next_offset };
  }, "review");
  const [retrying, setRetrying] = useState<number | null>(null);
  const [error, setError] = useState("");
  async function retry(item: ReviewWindow) {
    setRetrying(item.id); setError("");
    try {
      await marketingApi.retryReviewWindow(item.id);
      list.setItems(items => items.filter(row => row.id !== item.id));
      onRetried(item.held ? `Discovery started. ${item.branch} is scanned over the next runs, 40 windows per run.` : `Discovery started. Window ${item.window} gets one more try; if it fails again, it comes back to this list.`);
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    } finally {
      setRetrying(null);
    }
  }
  return <DialogContent>
    <Typography variant="body2" color="text.secondary" sx={{ mb: 2 }}>
      Two kinds of items wait here. A large change (more than 60 evidence windows, such as a bulk release merge) is held so it does not use up the daily budget: click Scan it to scan it over the next runs. A failed window is part of a change the AI could not assess in 3 daily runs in a row: click Retry after you fix the cause, usually the AI model on the Marketing route.
    </Typography>
    {(error || list.error) && <Alert severity="error" sx={{ mb: 2 }}>{error || list.error}</Alert>}
    <Stack spacing={1.5}>
      {list.items.map(item => <Paper key={item.id} variant="outlined" sx={{ p: 2 }}>
        <Stack direction={{ xs: "column", sm: "row" }} spacing={1.5} justifyContent="space-between" alignItems={{ sm: "flex-start" }}>
          <Box sx={{ minWidth: 0 }}>
            <Typography sx={{ fontWeight: font.weight.semibold, overflowWrap: "anywhere" }}>{item.repository ? `${item.repository} · ` : ""}{item.branch}{item.held ? " · large change" : ` · window ${item.window}`}</Typography>
            <Typography variant="caption" color="text.secondary">{item.track === "release" ? "Release merge" : "Commit"} {item.commit}{item.held ? " · held for review" : ` · failed ${item.attempts} runs`}{item.updated_at ? ` · last try ${new Date(item.updated_at.endsWith("Z") ? item.updated_at : `${item.updated_at}Z`).toLocaleString()}` : ""}</Typography>
            <Typography variant="body2" sx={{ mt: 1, overflowWrap: "anywhere" }}>{item.error}</Typography>
          </Box>
          {canRetry && <Button variant="outlined" disabled={retrying !== null} onClick={() => void retry(item)} sx={{ flexShrink: 0 }}>{retrying === item.id ? "Starting…" : item.held ? "Scan it" : "Retry"}</Button>}
        </Stack>
      </Paper>)}
      {!list.items.length && !list.loading && !list.error && <Typography color="text.secondary">No discovery windows wait for review.</Typography>}
    </Stack>
    <LoadMore hasMore={list.hasMore} loading={list.loadingMore} onClick={() => void list.loadMore()} label="Load more windows" />
  </DialogContent>;
}
