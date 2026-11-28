"use client";

import Box from "@mui/material/Box";
import { useId } from "react";
import { color } from "@/app/ui/tokens";

/**
 * The Loop logo. One geometry for every variant: a closed ring (the loop between what a team ships and
 * what the market hears) with an ember node breaking into it (a release entering the loop). The wordmark
 * is drawn from the same 6-unit stroke, and its first "o" is the symbol.
 *
 * - `mark`: the symbol alone (favicon, collapsed navigation, avatars).
 * - `lockup`: the wordmark; the default wherever there is room.
 * - `tone="mono"` draws the node in the same colour as the ring (single-colour print, embossing).
 * Colour follows `currentColor`, so the logo inherits the text colour of light and dark surfaces.
 * Guidelines: docs/design-system/brand.md (clear space = one ring stroke x 2; minimum 16px mark, 64px lockup).
 */
export function Logo({
  variant = "lockup",
  tone = "brand",
  height = 26,
  title = "Loop",
}: {
  variant?: "lockup" | "mark";
  tone?: "brand" | "mono";
  height?: number;
  title?: string;
}) {
  const id = useId().replace(/:/g, "");
  const node = tone === "mono" ? "currentColor" : color.brand;
  if (variant === "mark") {
    return (
      <Box component="svg" role="img" aria-label={title} viewBox="0 0 32 32" sx={{ height, width: height, display: "block", flexShrink: 0, overflow: "visible" }}>
        <defs>
          <mask id={`m${id}`} maskUnits="userSpaceOnUse" x="0" y="0" width="32" height="32">
            <rect width="32" height="32" fill="#fff" />
            <circle cx="22.72" cy="9.28" r="6.6" fill="#000" />
          </mask>
        </defs>
        <circle cx="16" cy="16" r="9.5" fill="none" stroke="currentColor" strokeWidth="5" mask={`url(#m${id})`} />
        <circle cx="22.72" cy="9.28" r="4.2" fill={node} />
      </Box>
    );
  }
  return (
    <Box component="svg" role="img" aria-label={title} viewBox="0 0 91 44" sx={{ height, width: height * (91 / 44), display: "block", flexShrink: 0, overflow: "visible" }}>
      <defs>
        <mask id={`m${id}`} maskUnits="userSpaceOnUse" x="0" y="0" width="91" height="44">
          <rect width="91" height="44" fill="#fff" />
          <circle cx="29.36" cy="15.64" r="7.2" fill="#000" />
        </mask>
      </defs>
      <g fill="none" stroke="currentColor" strokeWidth="6" strokeLinecap="round">
        <line x1="3" y1="3" x2="3" y2="31" />
        <circle cx="23" cy="22" r="9" mask={`url(#m${id})`} />
        <circle cx="51" cy="22" r="9" />
        <circle cx="79" cy="22" r="9" />
        <line x1="70" y1="22" x2="70" y2="41" />
      </g>
      <circle cx="29.36" cy="15.64" r="4.5" fill={node} />
    </Box>
  );
}
