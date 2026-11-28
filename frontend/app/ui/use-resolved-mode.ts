"use client";

import { useColorScheme } from "@mui/material/styles";

/** "light" or "dark" as the user sees it now ("system" resolved), for code that needs real colour values. */
export function useResolvedMode(): "light" | "dark" {
  const { mode, systemMode } = useColorScheme();
  const resolved = mode === "system" ? systemMode : mode;
  return resolved === "dark" ? "dark" : "light";
}
