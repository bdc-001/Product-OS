"use client";
import { useWsHref } from "@/lib/paths";
import { usePagePath } from "@/lib/paths";

import CheckRoundedIcon from "@mui/icons-material/CheckRounded";
import CloseRoundedIcon from "@mui/icons-material/CloseRounded";
import ChevronRightRoundedIcon from "@mui/icons-material/ChevronRightRounded";
import Alert from "@mui/material/Alert";
import AlertTitle from "@mui/material/AlertTitle";
import Box from "@mui/material/Box";
import Button, { type ButtonProps } from "@mui/material/Button";
import Chip from "@mui/material/Chip";
import CircularProgress from "@mui/material/CircularProgress";
import Dialog from "@mui/material/Dialog";
import DialogActions from "@mui/material/DialogActions";
import DialogContent from "@mui/material/DialogContent";
import DialogTitle from "@mui/material/DialogTitle";
import Drawer from "@mui/material/Drawer";
import IconButton from "@mui/material/IconButton";
import Link from "@mui/material/Link";
import Pagination from "@mui/material/Pagination";
import Paper from "@mui/material/Paper";
import Skeleton from "@mui/material/Skeleton";
import Tooltip from "@mui/material/Tooltip";
import Typography from "@mui/material/Typography";
import NextLink from "next/link";
import { pageTitle } from "@/app/navigation";
import { useEffect, useRef, useState, type ElementType, type KeyboardEvent, type MouseEvent, type ReactNode } from "react";
import { color, container, font, radii, shadow, space, transition, typography } from "@/app/ui/tokens";
import Stack from "@/app/ui/stack";

export const PAGE_SIZE = 10;

const wrap = {
  minWidth: 0,
  overflowWrap: "anywhere",
  wordBreak: "break-word",
} as const;

/* ── Layout ─────────────────────────────────────────────────────────────────────────────────── */

/** The content column of every page: consistent gutters, max width and vertical rhythm. */
export function PageBody({ children, wide, narrow }: { children: ReactNode; wide?: boolean; narrow?: boolean }) {
  return (
    <Box
      className="page-body"
      sx={{
        width: "100%",
        maxWidth: wide ? "none" : narrow ? container.reading + 64 : container.wide,
        mx: "auto",
        boxSizing: "border-box",
        px: { xs: 2, md: 4 },
        pt: { xs: 2.5, md: 3.5 },
        pb: 6,
        minWidth: 0,
      }}
    >
      {children}
    </Box>
  );
}

/**
 * The page introduction. The shell header owns the page h1, so the title only renders here when it adds
 * context the header doesn't (a sub-page, a record name).
 */
export function PageHeader({ title, subtitle, tabs, actions }: { title: string; subtitle?: string; tabs?: ReactNode; actions?: ReactNode }) {
  const path = usePagePath() || "/";
  const duplicate = title === pageTitle(path) || (title === "Settings" && path.startsWith("/settings")) || (title === "Codebase" && path.includes("codebase"));
  return (
    <Box sx={{ mb: 3, ...wrap }}>
      <Box sx={{ display: "flex", alignItems: "flex-start", justifyContent: "space-between", gap: 2, flexWrap: "wrap" }}>
        <Box sx={{ minWidth: 0, flex: "1 1 320px" }}>
          {!duplicate && <Typography component="h2" sx={{ ...typography.title }}>{title}</Typography>}
          {subtitle ? <Typography sx={{ mt: duplicate ? 0 : 0.75, ...typography.body, color: color.muted, maxWidth: container.reading }}>{subtitle}</Typography> : null}
        </Box>
        {actions ? <Box sx={{ display: "flex", gap: 1, flexWrap: "wrap", alignItems: "center" }}>{actions}</Box> : null}
      </Box>
      {tabs ? <Box sx={{ mt: 2.5, maxWidth: 440 }}>{tabs}</Box> : null}
    </Box>
  );
}

export function Section({ title, count, children, actions, description }: { title: string; count?: number; children?: ReactNode; actions?: ReactNode; description?: ReactNode }) {
  return (
    <Box component="section" sx={{ mb: 4, minWidth: 0 }}>
      <Box sx={{ display: "flex", alignItems: "center", justifyContent: "space-between", gap: 1.5, flexWrap: "wrap", mb: description ? 0.5 : 1.5 }}>
        <Typography variant="h2" sx={{ display: "flex", alignItems: "center", gap: 1 }}>
          {title}
          {count != null ? <CountBadge value={count} /> : null}
        </Typography>
        {actions}
      </Box>
      {description ? <Typography sx={{ ...typography.caption, color: color.muted, mb: 1.5 }}>{description}</Typography> : null}
      {children}
    </Box>
  );
}

export function SubSection({ title, children }: { title: string; children?: ReactNode }) {
  return (
    <Box sx={{ mb: 2.5, minWidth: 0 }}>
      <Typography component="h3" sx={{ ...typography.overline, color: color.muted, mb: 1 }}>{title}</Typography>
      {children}
    </Box>
  );
}

/** A small neutral count next to a heading or tab. */
export function CountBadge({ value }: { value: ReactNode }) {
  return (
    <Box
      component="span"
      sx={{ display: "inline-flex", alignItems: "center", px: 0.75, minWidth: 20, height: 20, justifyContent: "center", borderRadius: radii.sm, bgcolor: color.hoverFill, color: color.muted, fontSize: font.size.label, fontWeight: font.weight.medium, fontVariantNumeric: "tabular-nums", lineHeight: 1 }}
    >
      {value}
    </Box>
  );
}

export function ModuleIntro({ children }: { children: ReactNode }) {
  return <Box sx={{ display: "flex", alignItems: "center", justifyContent: "space-between", gap: `${space.lg}px`, mb: `${space.xl}px`, flexWrap: "wrap" }}>{children}</Box>;
}

export function KnowledgeSplit({ sidebar, children }: { sidebar: ReactNode; children: ReactNode }) {
  return (
    <Box sx={{ display: "grid", gridTemplateColumns: "260px minmax(0,1fr)", gap: `${space.xl}px`, alignItems: "start", "@media (max-width: 900px)": { gridTemplateColumns: "1fr" } }}>
      <Box>{sidebar}</Box>
      {children}
    </Box>
  );
}

export function KnowledgeList({ children }: { children: ReactNode }) {
  return <Box sx={{ display: "flex", flexDirection: "column", gap: `${space.sm}px`, maxHeight: "65vh", overflow: "auto", "@media (max-width: 900px)": { maxHeight: 220 } }}>{children}</Box>;
}

/** Trail of parent pages above a detail view. The last crumb is the current page. */
export function Breadcrumbs({ items }: { items: { label: string; href?: string }[] }) {
  const toHref = useWsHref();
  return (
    <Box component="nav" aria-label="Breadcrumb" sx={{ mb: 1.5 }}>
      <Box component="ol" sx={{ display: "flex", alignItems: "center", flexWrap: "wrap", gap: 0.5, m: 0, p: 0, listStyle: "none", ...typography.caption, color: color.muted }}>
        {items.map((item, index) => {
          const last = index === items.length - 1;
          return (
            <Box component="li" key={`${item.label}-${index}`} sx={{ display: "inline-flex", alignItems: "center", gap: 0.5 }}>
              {item.href && !last ? (
                <Link component={NextLink} href={toHref(item.href)} underline="hover" sx={{ color: color.muted, fontWeight: font.weight.regular, "&:hover": { color: color.text } }}>
                  {item.label}
                </Link>
              ) : (
                <Box component="span" aria-current={last ? "page" : undefined} sx={{ color: last ? color.text : color.muted }}>{item.label}</Box>
              )}
              {last ? null : <ChevronRightRoundedIcon sx={{ fontSize: 16, color: color.subtle }} aria-hidden />}
            </Box>
          );
        })}
      </Box>
    </Box>
  );
}

/* ── Surfaces ───────────────────────────────────────────────────────────────────────────────── */

/** The standard card: a white surface with a hairline border. `interactive` adds a hover state. */
export function FrostCard({ children, sx, id, interactive }: { children: ReactNode; sx?: object; id?: string; interactive?: boolean }) {
  return (
    <Paper
      id={id}
      elevation={0}
      sx={{
        borderRadius: radii.lg,
        border: `1px solid ${color.hairline}`,
        p: { xs: 2, md: 2.5 },
        bgcolor: color.raised,
        width: "100%",
        overflow: "visible",
        transition: transition("border-color", "box-shadow"),
        ...(interactive ? { "&:hover": { borderColor: color.hairlineHover, boxShadow: shadow.rest } } : null),
        ...wrap,
        ...sx,
      }}
    >
      {children}
    </Paper>
  );
}

/** A quiet panel for explanations, tips and context next to a task. */
export function InfoPanel({ title, icon: Icon, children, action }: { title?: ReactNode; icon?: ElementType; children?: ReactNode; action?: ReactNode }) {
  return (
    <Box sx={{ display: "flex", gap: 1.5, p: 2, borderRadius: radii.lg, bgcolor: color.nav, border: `1px solid ${color.hairline}`, ...wrap }}>
      {Icon ? <Icon sx={{ fontSize: 20, color: color.muted, mt: "1px", flexShrink: 0 }} /> : null}
      <Box sx={{ minWidth: 0, flex: 1 }}>
        {title ? <Typography sx={{ ...typography.subheading, fontSize: font.size.body }}>{title}</Typography> : null}
        {children ? <Box sx={{ ...typography.caption, color: color.muted, mt: title ? 0.5 : 0 }}>{children}</Box> : null}
        {action ? <Box sx={{ mt: 1.5 }}>{action}</Box> : null}
      </Box>
    </Box>
  );
}

export function ListRow({
  selected,
  current,
  onClick,
  href,
  children,
  disabled,
}: {
  selected?: boolean;
  current?: boolean;
  onClick?: () => void;
  href?: string;
  children: ReactNode;
  disabled?: boolean;
}) {
  const toHref = useWsHref();
  const marked = Boolean(selected);
  const sx = {
    display: "flex",
    alignItems: "flex-start",
    gap: 1.5,
    width: "100%",
    textAlign: "left" as const,
    appearance: "none",
    WebkitAppearance: "none",
    border: `1px solid ${marked ? color.ink : color.hairline}`,
    bgcolor: marked ? color.selFill : color.raised,
    boxShadow: current && !marked ? `inset 2px 0 0 ${color.brand}` : "none",
    borderRadius: radii.lg,
    px: 2,
    py: 1.5,
    cursor: disabled ? "not-allowed" : "pointer",
    fontFamily: "inherit",
    ...typography.body,
    color: "inherit",
    textDecoration: "none",
    boxSizing: "border-box" as const,
    opacity: disabled ? 0.45 : 1,
    pointerEvents: disabled ? "none" : "auto",
    overflow: "visible",
    transition: transition("border-color", "background-color", "box-shadow"),
    "&:hover": { bgcolor: marked ? color.selFill : color.hoverFill, borderColor: marked ? color.ink : color.hairlineHover },
    ...wrap,
  };
  const inner = (
    <>
      <Box
        component="span"
        sx={{
          width: 20,
          height: 20,
          mt: "1px",
          borderRadius: radii.round,
          border: `1.5px solid ${marked ? color.ink : color.control}`,
          bgcolor: marked ? color.ink : "transparent",
          display: "grid",
          placeItems: "center",
          flex: "none",
          transition: transition("background-color", "border-color"),
        }}
      >
        <CheckRoundedIcon sx={{ fontSize: 14, color: color.onInk, opacity: marked ? 1 : 0, transition: transition("opacity") }} />
      </Box>
      <Box sx={{ flex: 1, minWidth: 0 }}>{children}</Box>
    </>
  );
  if (href) {
    return (
      <Box component="a" href={toHref(href)} sx={sx}>
        {inner}
      </Box>
    );
  }
  function onKeyDown(event: KeyboardEvent<HTMLDivElement>) {
    if (disabled) return;
    if (event.key === "Enter" || event.key === " ") {
      event.preventDefault();
      onClick?.();
    }
  }
  return (
    <Box role="button" tabIndex={disabled ? -1 : 0} aria-disabled={disabled || undefined} aria-pressed={marked || undefined} onClick={disabled ? undefined : onClick} onKeyDown={onKeyDown} sx={sx}>
      {inner}
    </Box>
  );
}

export function MarkdownBlock({ children }: { children: ReactNode }) {
  return (
    <Box
      component="pre"
      sx={{ whiteSpace: "pre-wrap", ...typography.bodyLg, bgcolor: color.raised, border: `1px solid ${color.hairline}`, p: 2.5, ...wrap, overflow: "auto", borderRadius: radii.lg, color: color.text, fontFamily: "inherit", m: 0 }}
    >
      {children}
    </Box>
  );
}

/* ── Actions ────────────────────────────────────────────────────────────────────────────────── */

/** The view switcher: two to five mutually exclusive options. Arrow keys move between them. */
export function Segmented({ value, onChange, options }: { value: string; onChange: (id: string) => void; options: { id: string; label: ReactNode }[] }) {
  const n = Math.max(options.length, 1);
  const index = Math.max(0, options.findIndex((option) => option.id === value));
  return (
    <Box role="tablist" aria-label="View options" sx={{ position: "relative", display: "flex", width: "100%", bgcolor: color.wash, borderRadius: radii.md, p: "2px", minWidth: 0 }}>
      <Box
        aria-hidden
        sx={{
          position: "absolute",
          top: 2,
          bottom: 2,
          left: 2,
          width: `calc((100% - 4px) / ${n})`,
          bgcolor: color.raised,
          borderRadius: radii.sm,
          boxShadow: shadow.rest,
          border: `1px solid ${color.hairline}`,
          boxSizing: "border-box",
          transform: `translateX(${index * 100}%)`,
          transition: transition("transform"),
        }}
      />
      {options.map((option) => {
        const on = option.id === value;
        return (
          <Box
            key={option.id}
            component="button"
            type="button"
            role="tab"
            aria-selected={on}
            tabIndex={on ? 0 : -1}
            onKeyDown={(event) => {
              const current = options.findIndex((entry) => entry.id === value);
              const next = event.key === "ArrowRight" ? (current + 1) % n : event.key === "ArrowLeft" ? (current - 1 + n) % n : event.key === "Home" ? 0 : event.key === "End" ? n - 1 : -1;
              if (next < 0) return;
              event.preventDefault();
              onChange(options[next].id);
              event.currentTarget.parentElement?.querySelectorAll<HTMLButtonElement>('[role="tab"]')[next]?.focus();
            }}
            onClick={() => onChange(option.id)}
            sx={{
              position: "relative",
              zIndex: 1,
              flex: 1,
              minWidth: 0,
              border: 0,
              bgcolor: "transparent",
              cursor: "pointer",
              fontFamily: "inherit",
              fontSize: font.size.caption,
              fontWeight: font.weight.medium,
              py: "7px",
              px: 1,
              borderRadius: radii.sm,
              color: on ? color.text : color.muted,
              transition: transition("color"),
              whiteSpace: "nowrap",
              overflow: "hidden",
              textOverflow: "ellipsis",
              "&:hover": { color: color.text },
            }}
          >
            {option.label}
          </Box>
        );
      })}
    </Box>
  );
}

type PillVariant = "filled" | "gray" | "text" | "danger";

type PillButtonProps = Omit<ButtonProps, "variant" | "href"> & {
  /** `filled`: the one primary action of a task. `gray`: secondary. `text`: tertiary. `danger`: destructive. */
  variant?: PillVariant;
  href?: string;
  target?: string;
  rel?: string;
  download?: boolean | string;
  /** Work in progress: a spinner, no second click, and a screen-reader status. An `onClick` that returns a promise
   * gets the same until the promise settles. */
  loading?: boolean;
};

/** The product button. Use one `filled` action per task; everything else is `gray` or `text`. */
export function PillButton({ variant = "filled", href, children, endIcon, target, rel, download, loading = false, onClick, startIcon, disabled, ...props }: PillButtonProps) {
  const [pending, setPending] = useState(false);
  const mounted = useRef(true);
  useEffect(() => () => { mounted.current = false; }, []);
  const busy = loading || pending;
  const click = onClick
    ? (event: MouseEvent<HTMLButtonElement>) => {
        if (busy) return;
        const result = (onClick as (e: MouseEvent<HTMLButtonElement>) => unknown)(event);
        if (result && typeof (result as Promise<unknown>).then === "function") {
          setPending(true);
          void (result as Promise<unknown>).finally(() => { if (mounted.current) setPending(false); });
        }
      }
    : undefined;
  const spinner = busy ? <CircularProgress size={14} color="inherit" aria-hidden /> : startIcon;
  const status = busy ? <Box component="span" role="status" sx={visuallyHiddenSx}>Working…</Box> : null;
  const toHref = useWsHref(); // in-app links stay inside the current workspace
  const muiVariant = variant === "filled" ? "contained" : variant === "gray" ? "outlined" : variant === "danger" ? "contained" : "text";
  const tint = variant === "filled" ? "primary" : variant === "danger" ? "error" : "inherit";
  if (href) {
    const external = /^https?:\/\//.test(href) || href.startsWith("/api/");
    if (external) {
      return (
        <Button component="a" href={href} target={target} rel={rel} download={download} variant={muiVariant} color={tint} endIcon={endIcon}
          startIcon={startIcon} disabled={disabled} onClick={onClick} {...props}>
          {children}
        </Button>
      );
    }
    return (
      <Button component={NextLink} href={toHref(href)} variant={muiVariant} color={tint} endIcon={endIcon} startIcon={startIcon}
        disabled={disabled} onClick={onClick} {...props}>
        {children}
      </Button>
    );
  }
  return (
    <Button variant={muiVariant} color={tint} endIcon={endIcon} startIcon={spinner} disabled={disabled || busy} aria-busy={busy || undefined}
      onClick={click} {...props}>
      {children}
      {status}
    </Button>
  );
}

const visuallyHiddenSx = { position: "absolute", width: 1, height: 1, p: 0, m: -1, overflow: "hidden", clip: "rect(0 0 0 0)", whiteSpace: "nowrap", border: 0 } as const;

/** Enter in a one-line field of a dialog presses the dialog's main (filled) action, when that action is enabled:
 * the same as submitting a form. Text areas, selects and open suggestion lists keep their own Enter. */
function submitOnEnter(event: KeyboardEvent<HTMLDivElement>, actions: HTMLElement | null) {
  if (event.key !== "Enter" || event.shiftKey || event.altKey || event.ctrlKey || event.metaKey || event.defaultPrevented) return;
  if (event.nativeEvent.isComposing) return;
  const target = event.target as HTMLElement;
  if (target.tagName !== "INPUT") return;
  const type = (target as HTMLInputElement).type;
  if (["checkbox", "radio", "button", "submit", "file", "range", "color"].includes(type)) return;
  if (target.getAttribute("aria-expanded") === "true" || target.getAttribute("role") === "combobox") return;
  const main = Array.from(actions?.querySelectorAll<HTMLButtonElement>("button.MuiButton-contained") || []).pop();
  if (!main || main.disabled) return;
  event.preventDefault();
  main.click();
}

export function RemoveButton({ onClick, title = "Remove", disabled }: { onClick: () => void; title?: string; disabled?: boolean }) {
  return (
    <Tooltip title={title}>
      <span>
        <IconButton size="small" onClick={onClick} disabled={disabled} aria-label={title}>
          <CloseRoundedIcon fontSize="small" />
        </IconButton>
      </span>
    </Tooltip>
  );
}

export function TicketLink({ issueKey, href, children, onClick }: { issueKey?: string; href?: string; children?: ReactNode; onClick?: (event: MouseEvent<HTMLAnchorElement>) => void }) {
  const to = href || (issueKey ? `/issues/${issueKey}` : "");
  if (!to) return <>{children || issueKey}</>;
  const external = /^https?:\/\//.test(to);
  return (
    <Link
      component={external ? "a" : NextLink}
      href={to}
      underline="always"
      target={external ? "_blank" : undefined}
      rel={external ? "noreferrer" : undefined}
      onClick={onClick}
      sx={{ fontWeight: font.weight.medium, color: color.text, textDecorationThickness: "1px", textUnderlineOffset: "3px", "&:hover": { textDecorationColor: color.text } }}
    >
      {children || issueKey}
    </Link>
  );
}

/* ── Status ─────────────────────────────────────────────────────────────────────────────────── */

export type StatusTone = "default" | "ink" | "brand" | "success" | "warning" | "danger" | "info";

const TONES: Record<StatusTone, { fg: string; bg: string; line: string }> = {
  default: { fg: color.muted, bg: color.hoverFill, line: color.hairline },
  ink: { fg: color.onInk, bg: color.ink, line: color.ink },
  brand: { fg: color.brandText, bg: color.brandFill, line: color.brandLine },
  success: { fg: color.success, bg: color.successFill, line: color.successLine },
  warning: { fg: color.warning, bg: color.warningFill, line: color.warningLine },
  danger: { fg: color.danger, bg: color.dangerFill, line: color.dangerLine },
  info: { fg: color.info, bg: color.infoFill, line: color.infoLine },
};

/** A compact label for a record's state. Colour is never the only signal: the label says it. */
/** `wrap`: a long label breaks onto a second line instead of being cut off (table cells). */
export function StatusChip({ label, tone = "default", dot, wrap }: { label: string; tone?: StatusTone; dot?: boolean; wrap?: boolean }) {
  const t = TONES[tone];
  return (
    <Chip
      size="small"
      title={label}
      label={
        <Box component="span" sx={{ display: "inline-flex", alignItems: "center", gap: 0.75 }}>
          {dot ? <Box component="span" sx={{ width: 6, height: 6, borderRadius: radii.round, bgcolor: "currentColor", flexShrink: 0 }} /> : null}
          {label}
        </Box>
      }
      sx={{
        maxWidth: "100%",
        color: t.fg,
        bgcolor: t.bg,
        borderColor: t.line,
        "& .MuiChip-label": wrap
          ? { whiteSpace: "normal", overflowWrap: "anywhere", lineHeight: 1.3, py: 0.375 }
          : { whiteSpace: "nowrap", overflow: "hidden", textOverflow: "ellipsis", maxWidth: 200 },
        ...(wrap ? { height: "auto", minHeight: 24 } : {}),
      }}
    />
  );
}

function dot(bgcolor: string) {
  return { width: 8, height: 8, borderRadius: radii.round, bgcolor, flexShrink: 0 } as const;
}

export function QuietDot({ on, label }: { on?: boolean; label: string }) {
  return (
    <Stack direction="row" spacing={1} alignItems="center" sx={{ fontSize: font.size.caption, color: color.muted }}>
      <Box component="span" sx={dot(on ? color.success : color.hairlineHover)} />
      {label ? label : null}
    </Stack>
  );
}

export function ConnectionDots({ jira, cliq, llm }: { jira?: boolean | null; cliq?: boolean | null; llm?: boolean | null }) {
  const tone = (value: boolean | null | undefined) => (value ? color.success : value === false ? color.danger : color.hairlineHover);
  return (
    <Stack direction="row" spacing={0.6} aria-hidden>
      <Box sx={dot(tone(jira))} />
      <Box sx={dot(tone(cliq))} />
      <Box sx={dot(tone(llm))} />
    </Stack>
  );
}

/* ── Feedback ───────────────────────────────────────────────────────────────────────────────── */

/**
 * What a list or area shows when there is nothing in it. Plain `children` still work; prefer a `title`
 * that says what will appear here and an `action` that gets the user there.
 */
export function EmptyState({ children, title, icon: Icon, action, compact }: { children?: ReactNode; title?: ReactNode; icon?: ElementType; action?: ReactNode; compact?: boolean }) {
  return (
    <Box
      role="status"
      sx={{
        display: "grid",
        justifyItems: "center",
        textAlign: "center",
        gap: 1,
        px: 3,
        py: compact ? 3 : title || Icon ? 5 : 3.5,
        border: `1px dashed ${color.hairlineHover}`,
        borderRadius: radii.lg,
        bgcolor: color.nav,
        ...wrap,
      }}
    >
      {Icon ? (
        <Box sx={{ width: 40, height: 40, borderRadius: radii.md, display: "grid", placeItems: "center", bgcolor: color.raised, border: `1px solid ${color.hairline}`, mb: 0.5 }}>
          <Icon sx={{ fontSize: 20, color: color.muted }} />
        </Box>
      ) : null}
      {title ? <Typography sx={{ ...typography.subheading }}>{title}</Typography> : null}
      {children ? <Typography component="div" sx={{ ...typography.body, color: color.muted, maxWidth: 440 }}>{children}</Typography> : null}
      {action ? <Box sx={{ mt: 1 }}>{action}</Box> : null}
    </Box>
  );
}

export function Banner({ children, severity = "warning", title, action }: { children: ReactNode; severity?: "warning" | "error" | "info" | "success"; title?: ReactNode; action?: ReactNode }) {
  return (
    <Alert severity={severity} action={action} sx={{ mb: 2, ...wrap }}>
      {title ? <AlertTitle>{title}</AlertTitle> : null}
      {children}
    </Alert>
  );
}

export function LoadingBlock({ rows = 3, height = 72, label = "Loading" }: { rows?: number; height?: number; label?: string }) {
  return (
    <Box role="status" aria-label={label} sx={{ display: "grid", gap: 1.5 }}>
      {Array.from({ length: rows }, (_, index) => (
        <Skeleton key={index} variant="rounded" height={height} />
      ))}
    </Box>
  );
}

/** "Load more" for server-paginated lists (lib/paged.ts). Renders nothing on the last page. */
export function LoadMore({ hasMore, loading, onClick, label = "Load more" }: { hasMore: boolean; loading?: boolean; onClick: () => void; label?: string }) {
  if (!hasMore) return null;
  return (
    <Box sx={{ display: "flex", justifyContent: "center", py: 2 }}>
      <PillButton variant="gray" size="small" disabled={loading} onClick={onClick}>
        {loading ? "Loading…" : label}
      </PillButton>
    </Box>
  );
}

export function PagedList<T>({
  items,
  getKey,
  renderItem,
  empty,
  resetKey,
  pageSize = PAGE_SIZE,
}: {
  items: T[];
  getKey: (item: T, index: number) => string | number;
  renderItem: (item: T, index: number) => ReactNode;
  empty?: ReactNode;
  resetKey?: string | number;
  pageSize?: number;
}) {
  const [page, setPage] = useState(1);

  useEffect(() => {
    setPage(1);
  }, [resetKey]);

  if (!items.length) return <>{empty ?? <EmptyState>Nothing here yet.</EmptyState>}</>;

  const pageCount = Math.max(1, Math.ceil(items.length / pageSize));
  const safePage = Math.min(page, pageCount);
  const slice = items.slice((safePage - 1) * pageSize, safePage * pageSize);

  return (
    <Stack spacing={1.5}>
      <Stack spacing={1}>
        {slice.map((item, index) => (
          <Box key={getKey(item, (safePage - 1) * pageSize + index)} sx={wrap}>
            {renderItem(item, (safePage - 1) * pageSize + index)}
          </Box>
        ))}
      </Stack>
      {pageCount > 1 ? <Pagination count={pageCount} page={safePage} onChange={(_, next) => setPage(next)} size="small" siblingCount={0} sx={{ pt: 0.5 }} /> : null}
    </Stack>
  );
}

/* ── Overlays ───────────────────────────────────────────────────────────────────────────────── */

export function AppDialog({
  open,
  onClose,
  title,
  titleId,
  children,
  actions,
  maxWidth = "sm",
  enterSubmits = true,
}: {
  open: boolean;
  onClose: () => void;
  title: ReactNode;
  titleId?: string;
  children: ReactNode;
  actions?: ReactNode;
  maxWidth?: "xs" | "sm" | "md" | "lg" | "xl";
  /** Enter in a one-line field presses the main action (on by default). */
  enterSubmits?: boolean;
}) {
  const labelledBy = titleId || "app-dialog-title";
  const actionsRef = useRef<HTMLDivElement | null>(null);
  return (
    <Dialog aria-labelledby={labelledBy} open={open} onClose={onClose} maxWidth={maxWidth} fullWidth
      onKeyDown={enterSubmits ? (event) => submitOnEnter(event, actionsRef.current) : undefined}>
      <DialogTitle id={labelledBy} sx={{ display: "flex", alignItems: "center", justifyContent: "space-between", gap: 2, pr: 2 }}>
        <Box component="span" sx={{ minWidth: 0 }}>{title}</Box>
        <RemoveButton onClick={onClose} title="Close" />
      </DialogTitle>
      <DialogContent>{children}</DialogContent>
      {actions ? <DialogActions ref={actionsRef}>{actions}</DialogActions> : null}
    </Dialog>
  );
}

export function SideDrawer({ open, onClose, children, width }: { open: boolean; onClose: () => void; children: ReactNode; width?: { xs?: string | number; sm?: string | number; md?: string | number } }) {
  return (
    <Drawer anchor="right" open={open} onClose={onClose} slotProps={{ paper: { sx: { width: width ?? { xs: "100%", sm: 480 }, p: 3, bgcolor: color.raised } } }}>
      {children}
    </Drawer>
  );
}
