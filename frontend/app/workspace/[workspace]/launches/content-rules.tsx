"use client";
/**
 * AC-4589: the read-only "Content generation rules" panel on the Launches page. It shows what every
 * content prompt starts with (grounding, brand voice and terms, structure per type, missing information,
 * the user prompt rule), built from Settings -> Product profile. Opened by the rules icon in the page header;
 * closed with X or Esc. It sits in the page flow, so the feature list stays visible below it.
 */
import { useEffect, useRef, useState } from "react";
import { Box, Button, Collapse, IconButton, Link, Paper, Skeleton, Tooltip, Typography } from "@mui/material";
import CloseRounded from "@mui/icons-material/CloseRounded";
import ContentCopyRounded from "@mui/icons-material/ContentCopyRounded";
import RuleRounded from "@mui/icons-material/RuleRounded";
import NextLink from "next/link";
import { color, font, radii } from "@/app/ui/tokens";
import { useWsHref } from "@/lib/paths";
import { marketingApi, type ContentRuleSection } from "@/lib/marketing";

export const RULES_PANEL_ID = "content-rules-panel";

export function ContentRulesButton({ open, onToggle }: { open: boolean; onToggle: () => void }) {
  return <Tooltip title="Content generation rules (read-only)">
    <IconButton
      onClick={onToggle}
      aria-label="Content generation rules"
      aria-expanded={open}
      aria-controls={RULES_PANEL_ID}
      sx={{ border: `1px solid ${open ? color.ink : color.hairline}`, borderRadius: radii.md, color: color.text, bgcolor: open ? color.selFill : "transparent", "&:hover": { bgcolor: color.hoverFill } }}
    >
      <RuleRounded fontSize="small" />
    </IconButton>
  </Tooltip>;
}

function asText(sections: ContentRuleSection[]): string {
  return sections.map(section => [
    section.title.toUpperCase(),
    ...(section.items.length ? section.items : section.empty ? [section.empty] : []).map(item => `- ${item}`),
    ...(section.types || []).map(type => `- ${type.label}: ${type.text}`),
  ].join("\n")).join("\n\n");
}

export function ContentRulesPanel({ open, onClose, returnFocus }: { open: boolean; onClose: () => void; returnFocus?: () => void }) {
  const [sections, setSections] = useState<ContentRuleSection[] | null>(null);
  const [error, setError] = useState("");
  const [copied, setCopied] = useState(false);
  const closeRef = useRef<HTMLButtonElement | null>(null);
  const wsHref = useWsHref();

  // Load each time it opens: the profile may have changed in Settings meanwhile.
  useEffect(() => {
    if (!open) return;
    let live = true;
    setError("");
    marketingApi.contentRules().then(r => { if (live) setSections(r.sections); }, err => { if (live) setError(err instanceof Error ? err.message : String(err)); });
    return () => { live = false; };
  }, [open]);

  useEffect(() => {
    if (!open) return;
    closeRef.current?.focus();
    const onKey = (event: KeyboardEvent) => { if (event.key === "Escape") close(); };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [open]);

  function close() {
    onClose();
    returnFocus?.();
  }

  async function copy() {
    if (!sections) return;
    try {
      await navigator.clipboard.writeText(asText(sections));
      setCopied(true);
      window.setTimeout(() => setCopied(false), 2000);
    } catch {
      setCopied(false);
    }
  }

  return <Collapse in={open} unmountOnExit>
    <Paper
      id={RULES_PANEL_ID}
      component="section"
      role="region"
      aria-labelledby="content-rules-title"
      variant="outlined"
      sx={{ mb: 2, borderRadius: radii.xl, borderColor: color.hairline, bgcolor: color.raised, overflow: "hidden" }}
    >
      <Box sx={{ display: "flex", alignItems: "flex-start", gap: 1, px: { xs: 2, sm: 3 }, py: 2, borderBottom: `1px solid ${color.hairline}` }}>
        <Box sx={{ flex: 1, minWidth: 0 }}>
          <Typography id="content-rules-title" component="h2" sx={{ fontSize: font.size.heading, fontWeight: font.weight.semibold, color: color.text }}>Content generation rules</Typography>
          <Typography variant="body2" sx={{ color: color.muted, mt: 0.25 }}>
            Read-only. Every post, one-pager, video and manual starts with these rules, and they win over a user prompt.
          </Typography>
        </Box>
        <Button size="small" startIcon={<ContentCopyRounded fontSize="small" />} onClick={() => void copy()} disabled={!sections} sx={{ flexShrink: 0, color: color.text }}>
          {copied ? "Copied" : "Copy"}
        </Button>
        <IconButton ref={closeRef} size="small" aria-label="Close content generation rules" onClick={close} sx={{ color: color.text, flexShrink: 0 }}>
          <CloseRounded fontSize="small" />
        </IconButton>
      </Box>
      <Box sx={{ maxHeight: { xs: "65vh", md: "56vh" }, overflowY: "auto", px: { xs: 2, sm: 3 }, py: 2 }} tabIndex={0} aria-label="Content generation rules text">
        {error ? <Typography variant="body2" sx={{ color: color.danger }} role="alert">The rules could not be loaded: {error}</Typography> : !sections ? (
          <Box sx={{ display: "grid", gap: 1 }}>{[0, 1, 2].map(i => <Skeleton key={i} variant="rounded" height={56} />)}</Box>
        ) : (
          <Box sx={{ display: "grid", gap: 2.5 }}>
            {sections.map(section => <Box key={section.id} component="section" aria-labelledby={`rules-${section.id}`}>
              <Typography id={`rules-${section.id}`} component="h3" sx={{ fontSize: font.size.label, fontWeight: font.weight.semibold, letterSpacing: "0.06em", textTransform: "uppercase", color: color.muted, mb: 0.75 }}>
                {section.title}
              </Typography>
              {section.items.length > 0 ? (
                <Box component="ul" sx={{ m: 0, pl: 2.25, display: "grid", gap: 0.5 }}>
                  {section.items.map((item, index) => <Typography key={index} component="li" variant="body2" sx={{ color: color.text, overflowWrap: "anywhere" }}>{item}</Typography>)}
                </Box>
              ) : section.empty ? <Typography variant="body2" sx={{ color: color.muted }}>{section.empty}</Typography> : null}
              {section.id === "brand" && (
                <Typography variant="body2" sx={{ color: color.muted, mt: 0.75 }}>
                  Edit tone, brand rules, correct product names and banned words in{" "}
                  <Link component={NextLink} href={wsHref("/settings/profile")} sx={{ color: color.text, fontWeight: font.weight.semibold, textDecorationColor: color.hairlineHover }}>Settings → Product profile</Link>.
                </Typography>
              )}
              {section.types && section.types.length > 0 && (
                <Box sx={{ mt: 1, display: "grid", gap: 1, gridTemplateColumns: { xs: "1fr", md: "1fr 1fr" } }}>
                  {section.types.map(type => <Box key={type.id} sx={{ p: 1.5, borderRadius: radii.xl, border: `1px solid ${color.hairline}`, bgcolor: color.wash, minWidth: 0 }}>
                    <Typography sx={{ fontSize: font.size.caption, fontWeight: font.weight.semibold, color: color.text }}>{type.label}</Typography>
                    <Typography variant="body2" sx={{ color: color.text, mt: 0.5, fontSize: font.size.caption, lineHeight: 1.5, overflowWrap: "anywhere" }}>{type.text}</Typography>
                  </Box>)}
                </Box>
              )}
            </Box>)}
          </Box>
        )}
      </Box>
    </Paper>
  </Collapse>;
}
