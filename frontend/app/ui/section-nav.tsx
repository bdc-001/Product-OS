"use client";

import ChevronLeftRoundedIcon from "@mui/icons-material/ChevronLeftRounded";
import ChevronRightRoundedIcon from "@mui/icons-material/ChevronRightRounded";
import Box from "@mui/material/Box";
import IconButton from "@mui/material/IconButton";
import Link from "@mui/material/Link";
import Tooltip from "@mui/material/Tooltip";
import Typography from "@mui/material/Typography";
import useMediaQuery from "@mui/material/useMediaQuery";
import NextLink from "next/link";
import { usePathname, useRouter, useSearchParams } from "next/navigation";
import { useCallback, useEffect, useState, type ElementType, type ReactNode } from "react";
import { useWsHref } from "@/lib/paths";
import { chrome, color, font, radii, shadow, transition, typography } from "@/app/ui/tokens";

export type SectionNavItem = {
  /** Compared with `active` to mark the current view. */
  id: string;
  label: string;
  /** Workspace-relative link, e.g. `/launches?view=campaigns`. */
  href: string;
  icon?: ElementType;
  count?: number | string | null;
  onHover?: () => void;
};

export type SectionNavGroup = { label?: string; items: SectionNavItem[] };

/** One preference for every section, so the layout doesn't jump between pages. */
const COLLAPSE_KEY = "loop-subnav-collapsed";
const WIDTH = 248;
const RAIL = 84;

function useCollapsed(): [boolean, () => void] {
  const [collapsed, setCollapsed] = useState(false);
  useEffect(() => {
    try {
      setCollapsed(window.localStorage.getItem(COLLAPSE_KEY) === "1");
    } catch {
      /* private mode */
    }
  }, []);
  const toggle = () =>
    setCollapsed((value) => {
      try {
        window.localStorage.setItem(COLLAPSE_KEY, value ? "0" : "1");
      } catch {
        /* private mode */
      }
      return !value;
    });
  return [collapsed, toggle];
}

function initials(label: string) {
  return label.replace(/[^A-Za-z0-9 ]/g, "").split(/\s+/).filter(Boolean).slice(0, 2).map((word) => word[0]).join("").toUpperCase() || "•";
}

function NavItem({ item, on, collapsed }: { item: SectionNavItem; on: boolean; collapsed: boolean }) {
  const toHref = useWsHref();
  const Icon = item.icon;
  const hasCount = item.count != null && item.count !== "";
  const link = (
    <Link
      component={NextLink}
      href={toHref(item.href)}
      prefetch
      scroll={false}
      underline="none"
      onPointerDown={item.onHover}
      onMouseEnter={item.onHover}
      aria-current={on ? "page" : undefined}
      aria-label={collapsed ? item.label : undefined}
      sx={{ ...navItemSx({ on, collapsed }), width: collapsed ? 40 : "auto", mx: collapsed ? "auto" : 0 }}
    >
      {Icon ? (
        <Icon />
      ) : collapsed ? (
        <Box component="span" aria-hidden sx={{ fontSize: font.size.label, fontWeight: font.weight.semibold }}>{initials(item.label)}</Box>
      ) : null}
      {collapsed ? null : (
        <>
          <Box component="span" sx={{ overflow: "hidden", textOverflow: "ellipsis", flex: 1, minWidth: 0 }}>{item.label}</Box>
          {hasCount ? <Box component="span" sx={{ fontSize: font.size.label, color: on ? color.brandText : color.subtle, fontVariantNumeric: "tabular-nums" }}>{item.count}</Box> : null}
        </>
      )}
    </Link>
  );
  return collapsed ? (
    <Tooltip title={hasCount ? `${item.label} · ${item.count}` : item.label} placement="right">
      {link}
    </Tooltip>
  ) : (
    link
  );
}

/**
 * The standard section layout: a vertical sub-bar for the section's views beside the content.
 * On narrow screens the sub-bar becomes a horizontal strip. The bar collapses to an icon rail; the choice
 * is remembered for every section. Use it whenever a section has more than one view.
 */
/** `active` is the current view id, or one id per group when the groups are independent filters. */
export function SectionLayout({ label, groups, active, children, fill }: { label: string; groups: SectionNavGroup[]; active: string | string[]; children: ReactNode; /** Full-height canvases (Notes): pass the height through to the content. */ fill?: boolean }) {
  const [stored, toggle] = useCollapsed();
  const wide = useMediaQuery((theme: { breakpoints: { up: (key: "lg") => string } }) => theme.breakpoints.up("lg"), { noSsr: true });
  const collapsed = stored && wide; // the narrow-screen strip always shows labels
  const visible = groups.filter((group) => group.items.length);
  return (
    <Box sx={{ display: "grid", gridTemplateColumns: { xs: "minmax(0,1fr)", lg: `${collapsed ? RAIL : WIDTH}px minmax(0,1fr)` }, gridTemplateRows: fill ? { xs: "auto minmax(0,1fr)", lg: "minmax(0,1fr)" } : { lg: "minmax(0,1fr)" }, minWidth: 0,
      // Wide screens: the top bar, sidebar and sub-bar stay put; the sub-bar and the content scroll on their own.
      ...(fill ? { flex: 1, minHeight: 0, height: { md: "100%" } } : { height: { lg: `calc(100vh - ${chrome.header}px)` }, overflow: { lg: "hidden" } }), transition: transition("grid-template-columns") }}>
      <Box sx={{ minWidth: 0, minHeight: 0, borderBottom: { xs: `1px solid ${color.hairline}`, lg: 0 }, borderRight: { lg: `1px solid ${color.hairline}` } }}>
        <Box sx={{ position: { lg: "relative" }, m: { xs: 0, lg: collapsed ? 1 : 2 }, height: { lg: collapsed ? "calc(100% - 16px)" : "calc(100% - 32px)" } }}>
          <Box
            component="nav"
            aria-label={`${label} views`}
            sx={{
              p: { xs: "8px 16px", lg: collapsed ? 0.5 : 1 },
              border: { xs: 0, lg: `1px solid ${color.hairline}` },
              borderRadius: { lg: radii.xl },
              bgcolor: { lg: color.raised },
              height: { lg: "100%" },
              boxSizing: "border-box",
              overflowY: { lg: "auto" },
              overflowX: { xs: "auto", lg: "hidden" },
              display: "flex",
              flexDirection: { xs: "row", lg: "column" },
              alignItems: { xs: "center", lg: "stretch" },
              gap: 0.25,
            }}
          >
            {visible.map((group, index) => (
              <Box key={group.label || index} role="group" aria-label={group.label} sx={{ display: "flex", flexDirection: { xs: "row", lg: "column" }, gap: 0.25, flexShrink: 0 }}>
                {index > 0 ? <Box aria-hidden sx={{ display: { xs: "none", lg: "block" }, height: "1px", bgcolor: color.hairline, mx: 1, my: 0.75 }} /> : null}
                {group.label && !collapsed ? (
                  <Typography component="h3" sx={{ display: { xs: "none", lg: "block" }, ...typography.overline, color: color.subtle, px: 1.5, pt: index > 0 ? 0.5 : 1, pb: 0.5 }}>{group.label}</Typography>
                ) : null}
                {group.items.map((item) => (
                  <NavItem key={item.id} item={item} on={Array.isArray(active) ? active.includes(item.id) : item.id === active} collapsed={collapsed} />
                ))}
              </Box>
            ))}
          </Box>
          <Box sx={{ display: { xs: "none", lg: "block" } }}>
            <EdgeToggle collapsed={collapsed} onClick={toggle} label={`${label.toLowerCase()} views`} sx={{ right: -14, top: 14 }} />
          </Box>
        </Box>
      </Box>
      <Box data-section-scroll="" sx={{ minWidth: 0, ...(fill ? { minHeight: 0, display: "flex", flexDirection: "column" } : { minHeight: 0, overflowY: { lg: "auto" }, overscrollBehavior: { lg: "contain" } }) }}>{children}</Box>
    </Box>
  );
}

/**
 * A section's current view, kept in the URL (`?view=campaigns`) so sub-bar links, bookmarks and the back
 * button agree. Unknown values fall back to the first view; the first view drops the parameter.
 */
export function useSectionView<T extends string>(views: readonly T[], param = "view"): [T, (next: T) => void] {
  const params = useSearchParams();
  const router = useRouter();
  const pathname = usePathname();
  const raw = params.get(param) as T | null;
  const view = raw && views.includes(raw) ? raw : views[0];
  const setView = useCallback(
    (next: T) => {
      const query = new URLSearchParams(window.location.search);
      if (next === views[0]) query.delete(param);
      else query.set(param, next);
      const text = query.toString();
      router.replace(`${pathname}${text ? `?${text}` : ""}`, { scroll: false });
    },
    [param, pathname, router, views],
  );
  return [view, setView];
}

/** The sub-bar link for one view of a section: the first view is the bare path. */
export function viewHref(path: string, views: readonly string[], view: string, param = "view"): string {
  return view === views[0] ? path : `${path}?${param}=${encodeURIComponent(view)}`;
}

/**
 * The one look for navigation items (main sidebar and section sub-bars): a quiet row at rest, a tinted
 * Ember pill for the current page. 40px rows, 20px icons, 15px labels.
 */
export function navItemSx({ on, collapsed }: { on: boolean; collapsed?: boolean }) {
  return {
    position: "relative" as const,
    display: "flex",
    alignItems: "center",
    justifyContent: collapsed ? "center" : "flex-start",
    gap: 1.5,
    px: collapsed ? 0 : 1.5,
    minHeight: 40,
    borderRadius: radii.lg,
    fontSize: font.size.bodyLg,
    lineHeight: 1.3,
    whiteSpace: "nowrap" as const,
    flexShrink: 0,
    color: on ? color.brandText : color.text,
    bgcolor: on ? color.brandFill : "transparent",
    fontWeight: on ? font.weight.medium : font.weight.regular,
    textDecoration: "none",
    transition: transition("background-color", "color"),
    "& .MuiSvgIcon-root": { fontSize: 20, flexShrink: 0, color: on ? color.brandText : color.muted, transition: transition("color") },
    "&:hover": { bgcolor: on ? color.brandFill : color.selFill, textDecoration: "none", "& .MuiSvgIcon-root": { color: on ? color.brandText : color.text } },
  };
}

/** The round collapse control that sits on the edge of a sidebar or sub-bar. */
export function EdgeToggle({ collapsed, onClick, label, sx }: { collapsed: boolean; onClick: () => void; label: string; sx?: object }) {
  return (
    <Tooltip title={collapsed ? `Expand ${label}` : `Collapse ${label}`} placement="right">
      <IconButton
        onClick={onClick}
        aria-label={collapsed ? `Expand ${label}` : `Collapse ${label}`}
        aria-expanded={!collapsed}
        sx={{
          position: "absolute",
          width: 28,
          height: 28,
          p: 0,
          borderRadius: radii.round,
          bgcolor: color.raised,
          color: color.muted,
          border: `1px solid ${color.hairline}`,
          boxShadow: shadow.rest,
          zIndex: 2,
          "&:hover": { bgcolor: color.raised, color: color.text, borderColor: color.hairlineHover },
          "& .MuiSvgIcon-root": { fontSize: 18 },
          ...sx,
        }}
      >
        {collapsed ? <ChevronRightRoundedIcon /> : <ChevronLeftRoundedIcon />}
      </IconButton>
    </Tooltip>
  );
}
