"use client";

import { AppRouterCacheProvider } from "@mui/material-nextjs/v15-appRouter";
import CssBaseline from "@mui/material/CssBaseline";
import { ThemeProvider } from "@mui/material/styles";
import { RefreshProvider } from "@/app/refresh";
import { theme } from "@/app/theme";
import { FeedbackProvider } from "@/app/ui/feedback";
import { WorkspaceProvider } from "@/app/workspace";

export function AppProviders({ children }: { children: React.ReactNode }) {
  return (
    <AppRouterCacheProvider options={{ enableCssLayer: true }}>
      <ThemeProvider theme={theme} defaultMode="light" modeStorageKey="pos-mode" disableTransitionOnChange>
        <CssBaseline />
        <FeedbackProvider>
          <WorkspaceProvider>
            <RefreshProvider>
              {children}
            </RefreshProvider>
          </WorkspaceProvider>
        </FeedbackProvider>
      </ThemeProvider>
    </AppRouterCacheProvider>
  );
}
