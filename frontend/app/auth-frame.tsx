import CheckRoundedIcon from "@mui/icons-material/CheckRounded";
import CloudDoneOutlinedIcon from "@mui/icons-material/CloudDoneOutlined";
import EditNoteRoundedIcon from "@mui/icons-material/EditNoteRounded";
import ForkRightRoundedIcon from "@mui/icons-material/ForkRightRounded";
import TravelExploreRoundedIcon from "@mui/icons-material/TravelExploreRounded";
import Box from "@mui/material/Box";
import Typography from "@mui/material/Typography";
import { keyframes } from "@mui/material/styles";
import type { ElementType, ReactNode } from "react";
import { Logo } from "@/app/ui/logo";
import { color, font, motion, radii, typography } from "@/app/ui/tokens";

/**
 * The brand panel is always the ink side of the palette (in light and dark), so its colours are fixed
 * values from the dark palette rather than theme variables.
 */
const INK = {
  bg: "#1b1a1f",
  surface: "#242329",
  line: "rgba(242, 240, 236, 0.10)",
  lineStrong: "rgba(242, 240, 236, 0.18)",
  text: "#f2f0ec",
  muted: "#a6a19a",
  ember: "#ff6a3d",
  emberFill: "rgba(255, 106, 61, 0.14)",
  success: "#4cc38a",
  successFill: "rgba(76, 195, 138, 0.14)",
};

/** One lap of the loop; each of the four stops lights up as the node passes it. */
const LAP = 12;

const orbit = keyframes`from { transform: rotate(0deg); } to { transform: rotate(360deg); }`;
const glow = keyframes`
  0%, 14% { border-color: ${INK.ember}; color: ${INK.text}; background-color: ${INK.surface}; box-shadow: 0 0 0 4px ${INK.emberFill}; }
  26%, 100% { border-color: ${INK.line}; color: ${INK.muted}; background-color: rgba(36, 35, 41, 0.6); box-shadow: 0 0 0 0 transparent; }
`;
const float = keyframes`0%, 100% { transform: translate(-50%, -50%); } 50% { transform: translate(-50%, calc(-50% - 6px)); }`;
const rise = keyframes`from { opacity: 0; transform: translateY(12px); } to { opacity: 1; transform: none; }`;

const still = { "@media (prefers-reduced-motion: reduce)": { animation: "none !important" } } as const;

/** Content that fades up on load, `step` places it in the sequence. */
export function Rise({ step = 0, children, sx }: { step?: number; children: ReactNode; sx?: object }) {
  return (
    <Box sx={{ animation: `${rise} 600ms ${motion.enter} both`, animationDelay: `${120 + step * 90}ms`, ...still, ...sx }}>
      {children}
    </Box>
  );
}

const STOPS: { label: string; detail: string; Icon: ElementType; at: { top?: string; left?: string; right?: string; bottom?: string; transform: string } }[] = [
  { label: "Release shipped", detail: "Merged to main", Icon: ForkRightRoundedIcon, at: { top: "0%", left: "50%", transform: "translate(-50%, -50%)" } },
  // The side stops sit mostly outside the ring, so they never reach the card in the centre.
  { label: "Features found", detail: "Buyer-facing changes", Icon: TravelExploreRoundedIcon, at: { top: "50%", right: "0%", transform: "translate(62%, -50%)" } },
  { label: "Content drafted", detail: "Notes · one-pager · post", Icon: EditNoteRoundedIcon, at: { bottom: "0%", left: "50%", transform: "translate(-50%, 50%)" } },
  { label: "Filed in Drive", detail: "Ready for your team", Icon: CloudDoneOutlinedIcon, at: { top: "50%", left: "0%", transform: "translate(-62%, -50%)" } },
];

function Stop({ stop, index }: { stop: (typeof STOPS)[number]; index: number }) {
  const Icon = stop.Icon;
  // Stop i lights up a quarter lap after stop i-1; negative delays keep every stop in phase from the start.
  const delay = -((LAP - (index * LAP) / 4) % LAP);
  return (
    <Box
      sx={{
        position: "absolute",
        ...stop.at,
        display: "flex",
        alignItems: "center",
        gap: "2cqw",
        pl: "2cqw",
        pr: "3cqw",
        py: "1.8cqw",
        borderRadius: radii.pill,
        border: `1px solid ${INK.line}`,
        bgcolor: INK.surface,
        color: INK.muted,
        whiteSpace: "nowrap",
        backdropFilter: "blur(6px)",
        animation: `${glow} ${LAP}s linear infinite`,
        animationDelay: `${delay}s`,
        ...still,
      }}
    >
      <Box sx={{ width: "6.5cqw", height: "6.5cqw", borderRadius: radii.round, display: "grid", placeItems: "center", bgcolor: "rgba(242, 240, 236, 0.06)", color: "inherit" }}>
        <Icon sx={{ fontSize: "3.8cqw" }} />
      </Box>
      <Box>
        <Box sx={{ fontSize: "3.3cqw", fontWeight: font.weight.semibold, color: "inherit", lineHeight: 1.25 }}>{stop.label}</Box>
        <Box sx={{ fontSize: "2.7cqw", color: INK.muted, lineHeight: 1.3 }}>{stop.detail}</Box>
      </Box>
    </Box>
  );
}

/**
 * The loop: a ring with an orbiting ember node, four stops of the product story, and the result in the centre. Decorative.
 * Everything inside is sized in container units (cqw = 1% of the ring's width), so the picture scales as one unit and
 * the card never meets the stops, whatever the screen size or zoom. The ring follows the screen height (a 1280x720
 * laptop shows the whole panel) and keeps 40% of the panel's width free for the side stops.
 */
function LoopStory() {
  return (
    <Box aria-hidden sx={{ position: "relative", containerType: "inline-size", width: "min(420px, 46vh, 60%)", aspectRatio: "1 / 1", mx: "auto" }}>
      <Box component="svg" viewBox="0 0 200 200" sx={{ position: "absolute", inset: 0, width: "100%", height: "100%", overflow: "visible" }}>
        <circle cx="100" cy="100" r="100" fill="none" stroke={INK.lineStrong} strokeWidth="1" />
      </Box>
      {/* The node rides the ring: a rotating layer with the node pinned to its top edge. */}
      <Box sx={{ position: "absolute", inset: 0, animation: `${orbit} ${LAP}s linear infinite`, ...still }}>
        <Box sx={{ position: "absolute", top: 0, left: "50%", width: 14, height: 14, ml: "-7px", mt: "-7px", borderRadius: radii.round, bgcolor: INK.ember, boxShadow: `0 0 0 6px ${INK.emberFill}, 0 0 24px ${INK.ember}` }} />
      </Box>
      {STOPS.map((stop, index) => (
        <Stop key={stop.label} stop={stop} index={index} />
      ))}
      <Box
        sx={{
          position: "absolute",
          top: "50%",
          left: "50%",
          transform: "translate(-50%, -50%)",
          width: "48cqw",
          boxSizing: "border-box",
          p: "3.6cqw",
          borderRadius: "3.5cqw",
          bgcolor: INK.surface,
          border: `1px solid ${INK.line}`,
          boxShadow: "0 24px 60px rgba(0, 0, 0, 0.45)",
          animation: `${float} 6s ${motion.ease} infinite`,
          ...still,
        }}
      >
        <Box sx={{ display: "inline-flex", alignItems: "center", gap: "1.2cqw", px: "1.8cqw", minHeight: "5cqw", borderRadius: radii.sm, bgcolor: INK.successFill, color: INK.success, fontSize: "2.7cqw", fontWeight: font.weight.semibold, whiteSpace: "nowrap" }}>
          <CheckRoundedIcon sx={{ fontSize: "3.2cqw" }} />
          Launch kit ready
        </Box>
        <Typography sx={{ mt: "3cqw", ...typography.subheading, fontSize: "4.2cqw", lineHeight: 1.25, color: INK.text }}>Your latest feature</Typography>
        <Typography sx={{ mt: "1.2cqw", fontSize: "3cqw", color: INK.muted, lineHeight: 1.45 }}>Explained for your buyers, in your voice, from what actually shipped.</Typography>
        <Box sx={{ mt: "3cqw", display: "grid", gap: "1.4cqw" }}>
          {["Release notes", "One-pager", "Social post"].map((format) => (
            <Box key={format} sx={{ display: "flex", alignItems: "center", gap: "1.8cqw", fontSize: "3.2cqw", color: INK.text }}>
              <CheckRoundedIcon sx={{ fontSize: "3.5cqw", color: INK.success }} />
              {format}
            </Box>
          ))}
        </Box>
      </Box>
    </Box>
  );
}

/** The four sign-up steps (AC-4622), shown in the brand panel instead of the loop while someone signs up. */
export const SIGNUP_STEPS = [
  { title: "Sign up", detail: "Your work email" },
  { title: "Your account", detail: "Name and password" },
  { title: "Your workspace", detail: "Company name and address" },
  { title: "About you", detail: "Three quick questions" },
] as const;

function SignupSteps({ current }: { current: number }) {
  return (
    <Box component="ol" aria-label="Sign-up steps" sx={{ listStyle: "none", m: 0, p: 0, display: "grid", gap: 0.75, maxWidth: 360 }}>
      {SIGNUP_STEPS.map((item, index) => {
        const n = index + 1;
        const done = n < current;
        const now = n === current;
        return (
          <Box component="li" key={item.title} aria-current={now ? "step" : undefined}
            sx={{ display: "flex", alignItems: "center", gap: 1.75, px: 1.75, py: 1.5, borderRadius: radii.lg, color: now ? INK.text : INK.muted,
              bgcolor: now ? INK.surface : "transparent", border: `1px solid ${now ? INK.line : "transparent"}` }}>
            <Box component="span" sx={{ width: 28, height: 28, flexShrink: 0, borderRadius: radii.round, display: "grid", placeItems: "center",
              fontSize: font.size.label, fontWeight: font.weight.semibold,
              border: `1px solid ${now ? INK.ember : done ? "transparent" : INK.lineStrong}`,
              bgcolor: now ? INK.ember : done ? INK.emberFill : "transparent", color: now ? INK.bg : done ? INK.ember : "inherit" }}>
              {done ? <CheckRoundedIcon sx={{ fontSize: 16 }} aria-hidden /> : n}
            </Box>
            <Box>
              <Box sx={{ fontWeight: font.weight.semibold, fontSize: font.size.body, lineHeight: 1.25 }}>
                {item.title}
                {done ? <Box component="span" sx={{ position: "absolute", width: 1, height: 1, overflow: "hidden", clip: "rect(0 0 0 0)" }}> (done)</Box> : null}
              </Box>
              <Box sx={{ fontSize: font.size.caption, color: INK.muted }}>{item.detail}</Box>
            </Box>
          </Box>
        );
      })}
    </Box>
  );
}

/** Below 900px the brand panel is hidden: a small "Step 2 of 4" bar above the form instead. */
function StepBar({ current }: { current: number }) {
  return (
    <Box sx={{ display: { xs: "flex", md: "none" }, alignItems: "center", gap: 1.25, mb: 2.5, fontSize: font.size.caption, fontWeight: font.weight.semibold, color: color.muted }}>
      <span>Step {current} of {SIGNUP_STEPS.length}</span>
      <Box component="span" aria-hidden sx={{ display: "flex", gap: 0.5 }}>
        {SIGNUP_STEPS.map((item, index) => (
          <Box key={item.title} component="span" sx={{ width: 22, height: 4, borderRadius: 2, bgcolor: index < current ? color.brand : color.hairline }} />
        ))}
      </Box>
    </Box>
  );
}

/**
 * The sign-in family (sign in, sign up, invitations, password reset, workspace entry): the brand panel on
 * the left, the form on the right. Below 900px only the form shows. `step` (1-4) marks a sign-up step: the
 * panel lists the steps instead of the loop. `wide` gives the form more room (the "About you" choices).
 */
export function AuthFrame({ children, step, wide }: { children: ReactNode; card?: boolean; step?: number; wide?: boolean }) {
  return (
    <Box sx={{ minHeight: "100vh", display: "grid", gridTemplateColumns: { xs: "1fr", md: "minmax(0, 1.1fr) minmax(0, 1fr)" }, bgcolor: color.page }}>
      <Box sx={{ display: { xs: "none", md: "block" }, p: 1.5 }}>
        <Box
          component="aside"
          sx={{
            position: "relative",
            overflow: "hidden",
            height: "100%",
            minHeight: "calc(100vh - 24px)",
            boxSizing: "border-box",
            borderRadius: "24px",
            border: `1px solid ${INK.line}`,
            bgcolor: INK.bg,
            backgroundImage: "radial-gradient(60% 50% at 50% 38%, rgba(255, 106, 61, 0.08) 0%, transparent 70%)",
            color: INK.text,
            display: "flex",
            flexDirection: "column",
            justifyContent: "space-between",
            gap: 5,
            p: { md: 5, lg: 7 },
            "@media (max-height: 800px)": { p: 4, gap: 2 },
          }}
        >
          <Rise step={0} sx={{ color: INK.text }}>
            <Logo height={26} />
          </Rise>
          <Rise step={1} sx={{ py: step ? 2 : 7, "@media (max-height: 800px)": { py: 2 }, "@media (max-height: 600px)": { display: "none" } }}>
            {step ? <SignupSteps current={step} /> : <LoopStory />}
          </Rise>
          <Rise step={2}>
            <Typography component="p" sx={{ ...typography.display, fontSize: { md: 36, lg: font.size.display }, "@media (max-height: 800px)": { fontSize: 32 }, color: INK.text, maxWidth: 480 }}>
              Every release,{" "}
              <Box component="em" sx={{ fontStyle: "italic", color: INK.ember }}>
                launched.
              </Box>
            </Typography>
            <Typography sx={{ ...typography.bodyLg, color: INK.muted, mt: 1.5, maxWidth: 440 }}>
              Loop watches what your team ships, writes the launch content from the code, and files it where you work.
            </Typography>
          </Rise>
        </Box>
      </Box>
      <Box sx={{ display: "flex", flexDirection: "column", minHeight: "100vh", px: { xs: 3, sm: 6, lg: 10 }, py: { xs: 3, md: 5 }, "@media (max-height: 800px)": { py: 3 } }}>
        <Box sx={{ display: { xs: "block", md: "none" }, color: color.text }}>
          <Logo height={26} />
        </Box>
        <Box component="main" sx={{ flex: 1, display: "flex", alignItems: "center", justifyContent: "center", py: 6, "@media (max-height: 800px)": { py: 3 } }}>
          <Rise step={1} sx={{ width: "100%", maxWidth: wide ? 560 : 380 }}>
            {step ? <StepBar current={step} /> : null}
            {children}
          </Rise>
        </Box>
        <Typography sx={{ ...typography.caption, color: color.subtle, textAlign: { md: "center" } }}>Loop · Each workspace keeps its own connections, data and runs.</Typography>
      </Box>
    </Box>
  );
}
