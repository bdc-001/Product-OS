"use client";

import { createTheme } from "@mui/material/styles";
import { breakpoint, chrome, color, darkPalette, font, lightPalette, motion, paletteVars, radius, shadow, transition, typography } from "@/app/ui/tokens";

export * from "@/app/ui/tokens";

const reduceMotion = {
  "@media (prefers-reduced-motion: reduce)": { transition: "none !important", animation: "none !important" },
};

const focusOutline = { outline: `2px solid ${color.focus}`, outlineOffset: 2 };

function schemePalette(raw: typeof lightPalette | typeof darkPalette, mode: "light" | "dark") {
  return {
    mode,
    primary: { main: raw.ink, dark: raw.inkHover, contrastText: raw.onInk },
    secondary: { main: raw.brand, dark: raw.brandHover, contrastText: "#ffffff" },
    error: { main: raw.danger },
    success: { main: raw.success },
    warning: { main: raw.warning },
    info: { main: raw.info },
    text: { primary: raw.text, secondary: raw.muted, disabled: raw.subtle },
    divider: raw.hairline,
    background: { default: raw.page, paper: raw.raised },
    action: { hover: raw.selFill, selected: raw.selFill, disabledOpacity: 0.45 },
  };
}

export const theme = createTheme({
  cssVariables: { colorSchemeSelector: "class" },
  colorSchemes: {
    light: { palette: schemePalette(lightPalette, "light") },
    dark: { palette: schemePalette(darkPalette, "dark") },
  },
  breakpoints: { values: breakpoint },
  typography: {
    fontFamily: font.family.sans,
    fontSize: font.size.body,
    fontWeightRegular: font.weight.regular,
    fontWeightMedium: font.weight.medium,
    fontWeightBold: font.weight.semibold,
    h1: { ...typography.headline, color: color.text },
    h2: { ...typography.heading, color: color.text },
    h3: { ...typography.subheading, color: color.text },
    h4: { ...typography.title, color: color.text },
    h5: { ...typography.heading, color: color.text },
    h6: { ...typography.subheading, color: color.text },
    subtitle1: { ...typography.subheading },
    subtitle2: { ...typography.label },
    body1: { ...typography.body, color: color.text },
    body2: { ...typography.caption, color: color.text },
    caption: { ...typography.caption, color: color.muted },
    overline: { ...typography.overline, color: color.muted },
    button: { fontFamily: font.family.sans, fontWeight: font.weight.medium, textTransform: "none", letterSpacing: 0 },
  },
  shape: { borderRadius: radius.md },
  shadows: ["none", shadow.rest, shadow.hover, shadow.raised, ...Array<string>(21).fill(shadow.raised)] as never,
  transitions: {
    easing: { easeInOut: motion.ease, easeOut: motion.enter, easeIn: motion.exit, sharp: motion.ease },
    duration: { shortest: motion.duration.instant, shorter: motion.duration.fast, short: motion.duration.base, standard: motion.duration.base, complex: motion.duration.slow, enteringScreen: motion.duration.base, leavingScreen: motion.duration.fast },
  },
  components: {
    MuiCssBaseline: {
      styleOverrides: {
        ":root": paletteVars(lightPalette),
        ":root.dark": paletteVars(darkPalette),
        body: {
          backgroundColor: color.page,
          color: color.text,
          fontFamily: font.family.sans,
          fontSize: font.size.body,
          lineHeight: font.leading.normal,
          WebkitFontSmoothing: "antialiased",
          MozOsxFontSmoothing: "grayscale",
          textRendering: "optimizeLegibility",
        },
        "::selection": { backgroundColor: color.brandFill, color: color.text },
        "code, kbd, pre, samp": { fontFamily: font.family.mono },
        "@media (prefers-reduced-motion: reduce)": {
          "*, *::before, *::after": {
            animationDuration: "0.01ms !important",
            animationIterationCount: "1 !important",
            transitionDuration: "0.01ms !important",
            scrollBehavior: "auto !important",
          },
        },
        "a:focus-visible, button:focus-visible, input:focus-visible, textarea:focus-visible, select:focus-visible, summary:focus-visible, [tabindex]:focus-visible": focusOutline,
      },
    },

    /* Actions */
    MuiButtonBase: { defaultProps: { disableRipple: true } },
    MuiButton: {
      defaultProps: { disableElevation: true },
      styleOverrides: {
        root: {
          borderRadius: radius.md,
          textTransform: "none",
          fontWeight: font.weight.medium,
          fontSize: font.size.body,
          lineHeight: 1.4,
          padding: "7px 14px",
          minHeight: chrome.control,
          flexShrink: 0,
          gap: 2,
          transition: transition("background-color", "border-color", "color", "box-shadow"),
          "&.Mui-focusVisible": focusOutline,
          "&.Mui-disabled": { opacity: 0.45 },
          ...reduceMotion,
        },
        sizeSmall: { minHeight: 30, padding: "4px 10px", fontSize: font.size.caption },
        sizeLarge: { minHeight: chrome.controlLg, padding: "10px 20px", fontSize: font.size.bodyLg },
        contained: {
          "&.MuiButton-colorPrimary": { backgroundColor: color.ink, color: color.onInk, "&:hover": { backgroundColor: color.inkHover } },
          "&.MuiButton-colorError": { backgroundColor: color.danger, color: color.onInk, "&:hover": { backgroundColor: color.danger, filter: "brightness(0.92)" } },
          "&.Mui-disabled.MuiButton-colorPrimary": { backgroundColor: color.ink, color: color.onInk },
          "&.Mui-disabled.MuiButton-colorError": { backgroundColor: color.danger, color: color.onInk },
        },
        outlined: {
          borderColor: color.hairline,
          color: color.text,
          backgroundColor: color.raised,
          "&:hover": { borderColor: color.hairlineHover, backgroundColor: color.hoverFill },
          "&.Mui-disabled": { borderColor: color.hairline, color: color.muted },
          "&.MuiButton-colorError": { borderColor: color.dangerLine, color: color.danger, "&:hover": { borderColor: color.danger, backgroundColor: color.dangerFill } },
        },
        text: {
          color: color.text,
          padding: "7px 10px",
          "&:hover": { backgroundColor: color.selFill },
          "&.MuiButton-colorError": { color: color.danger, "&:hover": { backgroundColor: color.dangerFill } },
        },
        startIcon: { marginLeft: -2, marginRight: 6, "& > *:nth-of-type(1)": { fontSize: 18 } },
        endIcon: { marginLeft: 6, marginRight: -2, "& > *:nth-of-type(1)": { fontSize: 18 } },
      },
    },
    MuiIconButton: {
      styleOverrides: {
        root: {
          color: color.muted,
          borderRadius: radius.md,
          transition: transition("background-color", "color"),
          "&:hover": { backgroundColor: color.selFill, color: color.text },
          "&.Mui-focusVisible": focusOutline,
          ...reduceMotion,
        },
        sizeSmall: { padding: 5 },
      },
    },
    MuiFab: {
      styleOverrides: {
        root: { boxShadow: shadow.raised, backgroundColor: color.ink, color: color.onInk, "&:hover": { backgroundColor: color.inkHover } },
      },
    },
    MuiToggleButtonGroup: {
      styleOverrides: {
        root: { backgroundColor: color.wash, borderRadius: radius.md, padding: 2, gap: 2 },
        grouped: { border: 0, borderRadius: `${radius.sm}px !important`, margin: 0 },
      },
    },
    MuiToggleButton: {
      styleOverrides: {
        root: {
          textTransform: "none",
          fontSize: font.size.caption,
          fontWeight: font.weight.medium,
          color: color.muted,
          padding: "5px 12px",
          border: 0,
          transition: transition("background-color", "color"),
          "&:hover": { backgroundColor: "transparent", color: color.text },
          "&.Mui-selected, &.Mui-selected:hover": { backgroundColor: color.raised, color: color.text, boxShadow: shadow.rest },
        },
      },
    },

    /* Inputs */
    MuiTextField: { defaultProps: { size: "small" } },
    MuiFormControl: { defaultProps: { size: "small" } },
    MuiInputBase: {
      styleOverrides: {
        root: { fontSize: font.size.body },
        input: { "&::placeholder": { color: color.subtle, opacity: 1 } },
      },
    },
    MuiOutlinedInput: {
      styleOverrides: {
        root: {
          borderRadius: radius.md,
          backgroundColor: color.raised,
          transition: transition("box-shadow", "border-color"),
          "& .MuiOutlinedInput-notchedOutline": { borderColor: color.control },
          "&:hover .MuiOutlinedInput-notchedOutline": { borderColor: color.text },
          "&.Mui-focused": { boxShadow: shadow.focus },
          "&.Mui-focused .MuiOutlinedInput-notchedOutline": { borderColor: color.brand, borderWidth: 1 },
          "&.Mui-error .MuiOutlinedInput-notchedOutline": { borderColor: color.danger },
          "&.Mui-disabled": { backgroundColor: color.hoverFill },
          "&.Mui-disabled .MuiOutlinedInput-notchedOutline": { borderColor: color.hairline },
        },
        input: { padding: "9px 12px", "&.MuiInputBase-inputSizeSmall": { padding: "8px 12px" } },
        multiline: { padding: 0, "& textarea": { padding: "9px 12px" } },
      },
    },
    MuiInputLabel: {
      styleOverrides: {
        root: { fontSize: font.size.body, color: color.muted, "&.Mui-focused": { color: color.text }, "&.Mui-error": { color: color.danger } },
        shrink: { fontSize: font.size.body, fontWeight: font.weight.medium },
      },
    },
    MuiFormLabel: { styleOverrides: { root: { fontSize: font.size.label, fontWeight: font.weight.medium, color: color.text, "&.Mui-focused": { color: color.text } } } },
    MuiFormHelperText: { styleOverrides: { root: { fontSize: font.size.label, lineHeight: font.leading.normal, marginLeft: 2, marginTop: 6, color: color.muted } } },
    MuiFormControlLabel: { styleOverrides: { label: { fontSize: font.size.body }, root: { marginLeft: -6 } } },
    MuiSelect: { styleOverrides: { icon: { color: color.muted } } },
    MuiAutocomplete: {
      styleOverrides: {
        paper: { borderRadius: radius.lg, border: `1px solid ${color.hairline}`, boxShadow: shadow.raised, marginTop: 4 },
        listbox: { padding: 4, "& .MuiAutocomplete-option": { borderRadius: radius.sm, fontSize: font.size.body, minHeight: 34 } },
        tag: { margin: 2 },
      },
    },
    MuiCheckbox: {
      defaultProps: { size: "small" },
      styleOverrides: {
        root: { color: color.control, padding: 6, "&.Mui-checked, &.MuiCheckbox-indeterminate": { color: color.ink }, "&.Mui-focusVisible": focusOutline },
      },
    },
    MuiRadio: {
      defaultProps: { size: "small" },
      styleOverrides: { root: { color: color.control, padding: 6, "&.Mui-checked": { color: color.ink }, "&.Mui-focusVisible": focusOutline } },
    },
    MuiSwitch: {
      styleOverrides: {
        root: {
          width: 42,
          height: 26,
          padding: 0,
          margin: 6,
          "& .MuiSwitch-switchBase": { padding: 3, color: "#ffffff", "&.Mui-checked": { color: color.onInk, transform: "translateX(16px)" } },
          "& .MuiSwitch-switchBase.Mui-checked + .MuiSwitch-track": { backgroundColor: color.ink, opacity: 1 },
          "& .MuiSwitch-switchBase.Mui-focusVisible .MuiSwitch-thumb": { outline: `2px solid ${color.focus}`, outlineOffset: 2 },
          "& .MuiSwitch-switchBase.Mui-disabled + .MuiSwitch-track": { opacity: 0.4 },
        },
        thumb: { width: 20, height: 20, boxShadow: shadow.switch },
        track: { borderRadius: radius.pill, backgroundColor: color.control, opacity: 1, transition: transition("background-color") },
        sizeSmall: {
          width: 34,
          height: 20,
          "& .MuiSwitch-switchBase": { padding: 3, "&.Mui-checked": { transform: "translateX(14px)" } },
          "& .MuiSwitch-thumb": { width: 14, height: 14 },
        },
      },
    },
    MuiSlider: {
      styleOverrides: {
        root: { color: color.ink, height: 4 },
        thumb: { width: 16, height: 16, boxShadow: shadow.switch, "&:hover, &.Mui-focusVisible": { boxShadow: shadow.focus } },
        rail: { backgroundColor: color.hairline, opacity: 1 },
      },
    },

    /* Navigation */
    MuiTabs: {
      styleOverrides: {
        root: { minHeight: 40, borderBottom: `1px solid ${color.hairline}` },
        indicator: { backgroundColor: color.brand, height: 2, borderRadius: radius.pill },
        list: { gap: 4 },
      },
    },
    MuiTab: {
      styleOverrides: {
        root: {
          textTransform: "none",
          minHeight: 40,
          minWidth: 0,
          padding: "8px 10px",
          fontSize: font.size.body,
          fontWeight: font.weight.medium,
          color: color.muted,
          transition: transition("color"),
          "&:hover": { color: color.text },
          "&.Mui-selected": { color: color.text },
          "&.Mui-focusVisible": { ...focusOutline, outlineOffset: -2 },
        },
      },
    },
    MuiBreadcrumbs: { styleOverrides: { root: { fontSize: font.size.caption, color: color.muted }, separator: { color: color.subtle } } },
    MuiLink: {
      styleOverrides: {
        root: { color: color.text, fontWeight: font.weight.medium, textDecorationColor: color.hairlineHover, transition: transition("text-decoration-color", "color") },
        underlineNone: { textDecoration: "none", "&:hover": { textDecoration: "none" } },
        underlineHover: { textDecoration: "none", "&:hover": { textDecoration: "underline", textUnderlineOffset: "3px", textDecorationColor: color.text } },
        underlineAlways: { textDecoration: "underline", textUnderlineOffset: "3px", "&:hover": { textDecorationColor: color.text } },
      },
    },
    MuiPaginationItem: {
      styleOverrides: {
        root: {
          borderRadius: radius.md,
          fontSize: font.size.caption,
          transition: transition("background-color", "color"),
          "&.Mui-selected": { backgroundColor: color.ink, color: color.onInk },
          "&.Mui-selected:hover": { backgroundColor: color.inkHover },
        },
      },
    },
    MuiMenu: {
      styleOverrides: {
        paper: { borderRadius: radius.lg, border: `1px solid ${color.hairline}`, boxShadow: shadow.raised, marginTop: 4, minWidth: 180 },
        list: { padding: 4 },
      },
    },
    MuiMenuItem: {
      styleOverrides: {
        root: {
          borderRadius: radius.sm,
          fontSize: font.size.body,
          minHeight: 34,
          gap: 8,
          "&:hover": { backgroundColor: color.selFill },
          "&.Mui-selected, &.Mui-selected:hover": { backgroundColor: color.selFill, fontWeight: font.weight.medium },
          "&.Mui-focusVisible": { backgroundColor: color.selFill },
        },
      },
    },
    MuiListItemIcon: { styleOverrides: { root: { minWidth: 28, color: color.muted } } },
    MuiListItemButton: { styleOverrides: { root: { borderRadius: radius.md, "&.Mui-selected": { backgroundColor: color.selFill } } } },
    MuiPopover: { styleOverrides: { paper: { borderRadius: radius.lg, border: `1px solid ${color.hairline}`, boxShadow: shadow.raised } } },

    /* Content */
    MuiPaper: {
      defaultProps: { elevation: 0 },
      styleOverrides: {
        root: { backgroundImage: "none", backgroundColor: color.raised },
        rounded: { borderRadius: radius.lg },
        elevation1: { boxShadow: shadow.rest, border: `1px solid ${color.hairline}`, overflow: "visible" },
        outlined: { borderColor: color.hairline },
      },
    },
    MuiCard: { styleOverrides: { root: { borderRadius: radius.lg, border: `1px solid ${color.hairline}`, boxShadow: "none" } } },
    MuiDivider: { styleOverrides: { root: { borderColor: color.hairline } } },
    MuiChip: {
      styleOverrides: {
        root: {
          borderRadius: radius.sm,
          height: "auto",
          minHeight: 22,
          maxWidth: "100%",
          fontSize: font.size.label,
          fontWeight: font.weight.medium,
          backgroundColor: color.hoverFill,
          color: color.muted,
          border: `1px solid ${color.hairline}`,
          "& .MuiChip-label": { overflow: "hidden", textOverflow: "ellipsis", paddingTop: 2, paddingBottom: 2, paddingLeft: 8, paddingRight: 8 },
          "& .MuiChip-icon": { fontSize: 14, marginLeft: 6, marginRight: -2, color: "inherit" },
          "& .MuiChip-deleteIcon": { fontSize: 16, color: "inherit", opacity: 0.6, "&:hover": { color: "inherit", opacity: 1 } },
          "&.MuiChip-colorSuccess": { color: color.success, backgroundColor: color.successFill, borderColor: color.successLine },
          "&.MuiChip-colorWarning": { color: color.warning, backgroundColor: color.warningFill, borderColor: color.warningLine },
          "&.MuiChip-colorError": { color: color.danger, backgroundColor: color.dangerFill, borderColor: color.dangerLine },
          "&.MuiChip-colorInfo": { color: color.info, backgroundColor: color.infoFill, borderColor: color.infoLine },
          "&.MuiChip-colorPrimary": { color: color.onInk, backgroundColor: color.ink, borderColor: color.ink },
          "&.MuiChip-colorSecondary": { color: color.brandText, backgroundColor: color.brandFill, borderColor: color.brandLine },
        },
        clickable: { "&:hover": { backgroundColor: color.wash } },
        outlined: { backgroundColor: "transparent" },
      },
    },
    MuiBadge: { styleOverrides: { badge: { fontSize: font.size.micro, fontWeight: font.weight.semibold, minWidth: 18, height: 18, borderRadius: radius.pill }, colorSecondary: { backgroundColor: color.brand, color: "#ffffff" } } },
    MuiAvatar: { styleOverrides: { root: { fontSize: font.size.caption, fontWeight: font.weight.semibold, backgroundColor: color.hoverFill, color: color.text } } },
    MuiTooltip: {
      defaultProps: { arrow: false, enterDelay: 300 },
      styleOverrides: {
        tooltip: { backgroundColor: color.ink, color: color.onInk, fontSize: font.size.label, fontWeight: font.weight.medium, lineHeight: 1.4, padding: "6px 10px", borderRadius: radius.sm, maxWidth: 280 },
      },
    },
    MuiTableContainer: { styleOverrides: { root: { borderRadius: radius.lg, border: `1px solid ${color.hairline}` } } },
    MuiTableCell: {
      styleOverrides: {
        root: { padding: "10px 16px", overflowWrap: "anywhere", borderColor: color.hairline, fontSize: font.size.body },
        head: { backgroundColor: color.nav, fontWeight: font.weight.medium, fontSize: font.size.label, color: color.muted, whiteSpace: "nowrap" },
        sizeSmall: { padding: "8px 12px" },
      },
    },
    MuiTableRow: { styleOverrides: { hover: { "&:hover": { backgroundColor: `${color.hoverFill} !important` } } } },
    MuiAccordion: {
      defaultProps: { disableGutters: true, elevation: 0 },
      styleOverrides: {
        root: {
          border: `1px solid ${color.hairline}`,
          borderRadius: `${radius.lg}px !important`,
          backgroundColor: color.raised,
          overflow: "visible",
          "&:before": { display: "none" },
          "& + &": { marginTop: 8 },
        },
      },
    },
    MuiAccordionSummary: { styleOverrides: { root: { minHeight: 48, padding: "0 16px" }, content: { margin: "12px 0" } } },
    MuiAccordionDetails: { styleOverrides: { root: { padding: "0 16px 16px" } } },

    /* Feedback */
    MuiAlert: {
      styleOverrides: {
        root: {
          borderRadius: radius.lg,
          fontSize: font.size.body,
          lineHeight: font.leading.normal,
          padding: "8px 14px",
          border: "1px solid",
          alignItems: "flex-start",
          color: color.text,
          "&.MuiAlert-colorSuccess": { backgroundColor: color.successFill, borderColor: color.successLine, "& .MuiAlert-icon": { color: color.success } },
          "&.MuiAlert-colorWarning": { backgroundColor: color.warningFill, borderColor: color.warningLine, "& .MuiAlert-icon": { color: color.warning } },
          "&.MuiAlert-colorError": { backgroundColor: color.dangerFill, borderColor: color.dangerLine, "& .MuiAlert-icon": { color: color.danger } },
          "&.MuiAlert-colorInfo": { backgroundColor: color.infoFill, borderColor: color.infoLine, "& .MuiAlert-icon": { color: color.info } },
        },
        icon: { padding: "9px 0", marginRight: 10, opacity: 1, "& svg": { fontSize: 18 } },
        message: { padding: "8px 0" },
        action: { paddingTop: 4 },

      },
    },
    MuiAlertTitle: { styleOverrides: { root: { fontSize: font.size.body, fontWeight: font.weight.semibold, marginBottom: 2 } } },
    MuiSnackbarContent: {
      styleOverrides: { root: { backgroundColor: color.ink, color: color.onInk, borderRadius: radius.lg, fontSize: font.size.body, boxShadow: shadow.raised } },
    },
    MuiLinearProgress: {
      styleOverrides: {
        root: { height: 3, backgroundColor: color.wash, borderRadius: radius.pill },
        bar: { backgroundColor: color.brand, borderRadius: radius.pill },
      },
    },
    MuiCircularProgress: { defaultProps: { thickness: 4.5 }, styleOverrides: { root: { color: color.brand } } },
    MuiSkeleton: {
      defaultProps: { animation: "wave" },
      styleOverrides: { root: { backgroundColor: color.wash }, rounded: { borderRadius: radius.lg } },
    },
    MuiBackdrop: { styleOverrides: { root: { backgroundColor: color.overlay, "&.MuiBackdrop-invisible": { backgroundColor: "transparent" } } } },
    MuiDialog: {
      styleOverrides: {
        paper: { borderRadius: radius.xl, boxShadow: shadow.raised, border: `1px solid ${color.hairline}`, backgroundColor: color.raised },
      },
    },
    MuiDialogTitle: { styleOverrides: { root: { ...typography.heading, padding: "20px 24px 12px" } } },
    MuiDialogContent: { styleOverrides: { root: { padding: "4px 24px 20px" } } },
    MuiDialogActions: { styleOverrides: { root: { padding: "0 24px 20px", gap: 8, "& > :not(style) ~ :not(style)": { marginLeft: 0 } } } },
    MuiDrawer: {
      styleOverrides: {
        paper: { backgroundColor: color.raised, color: color.text, borderLeft: `1px solid ${color.hairline}`, boxShadow: shadow.raised },
      },
    },
  },
});
