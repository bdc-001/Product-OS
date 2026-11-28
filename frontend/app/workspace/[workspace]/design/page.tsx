"use client";

import AddRoundedIcon from "@mui/icons-material/AddRounded";
import ArrowOutwardRoundedIcon from "@mui/icons-material/ArrowOutwardRounded";
import CampaignOutlinedIcon from "@mui/icons-material/CampaignOutlined";
import DeleteOutlineRoundedIcon from "@mui/icons-material/DeleteOutlineRounded";
import LightbulbOutlinedIcon from "@mui/icons-material/LightbulbOutlined";
import MoreHorizRoundedIcon from "@mui/icons-material/MoreHorizRounded";
import RocketLaunchOutlinedIcon from "@mui/icons-material/RocketLaunchOutlined";
import Box from "@mui/material/Box";
import Checkbox from "@mui/material/Checkbox";
import Chip from "@mui/material/Chip";
import FormControlLabel from "@mui/material/FormControlLabel";
import IconButton from "@mui/material/IconButton";
import LinearProgress from "@mui/material/LinearProgress";
import MenuItem from "@mui/material/MenuItem";
import Radio from "@mui/material/Radio";
import RadioGroup from "@mui/material/RadioGroup";
import Skeleton from "@mui/material/Skeleton";
import Slider from "@mui/material/Slider";
import Switch from "@mui/material/Switch";
import Tab from "@mui/material/Tab";
import Table from "@mui/material/Table";
import TableBody from "@mui/material/TableBody";
import TableCell from "@mui/material/TableCell";
import TableContainer from "@mui/material/TableContainer";
import TableHead from "@mui/material/TableHead";
import TableRow from "@mui/material/TableRow";
import Tabs from "@mui/material/Tabs";
import TextField from "@mui/material/TextField";
import Tooltip from "@mui/material/Tooltip";
import Typography from "@mui/material/Typography";
import { useState, type ReactNode } from "react";
import {
  AppDialog,
  Banner,
  Breadcrumbs,
  CountBadge,
  EmptyState,
  FrostCard,
  InfoPanel,
  ListRow,
  LoadingBlock,
  Logo,
  PageBody,
  PageHeader,
  PillButton,
  Section,
  Segmented,
  SideDrawer,
  StatusChip,
  ToastCard,
  useConfirm,
  useToast,
} from "@/app/ui";
import { PipelineIcon, StatTile, ToneChip } from "@/app/ui/platform";
import Stack from "@/app/ui/stack";
import { accent, color, darkPalette, font, lightPalette, radii, radius, shadow, space, typography, type PaletteKey } from "@/app/ui/tokens";

/** A token swatch with its light and dark values. */
function Swatch({ token, note }: { token: PaletteKey; note?: string }) {
  return (
    <Box sx={{ minWidth: 0 }}>
      <Box sx={{ height: 56, borderRadius: radii.md, bgcolor: color[token], border: `1px solid ${color.hairline}`, mb: 1 }} />
      <Typography sx={{ ...typography.label, color: color.text }}>{token}</Typography>
      <Typography sx={{ fontVariantNumeric: "tabular-nums", fontSize: font.size.micro, color: color.muted }}>
        {lightPalette[token]} · {darkPalette[token]}
      </Typography>
      {note ? <Typography sx={{ fontSize: font.size.micro, color: color.muted, mt: 0.25 }}>{note}</Typography> : null}
    </Box>
  );
}

function Grid({ children, min = 150 }: { children: ReactNode; min?: number }) {
  return <Box sx={{ display: "grid", gridTemplateColumns: `repeat(auto-fill, minmax(${min}px, 1fr))`, gap: 2, mb: 1 }}>{children}</Box>;
}

function Specimen({ label, children }: { label: string; children: ReactNode }) {
  return (
    <Box sx={{ display: "grid", gridTemplateColumns: { xs: "1fr", md: "180px 1fr" }, gap: { xs: 0.5, md: 3 }, alignItems: "baseline", py: 1.5, borderBottom: `1px solid ${color.hairline}` }}>
      <Typography sx={{ fontVariantNumeric: "tabular-nums", fontSize: font.size.label, color: color.muted }}>{label}</Typography>
      <Box sx={{ minWidth: 0 }}>{children}</Box>
    </Box>
  );
}

export default function DesignSystemPage() {
  const [segment, setSegment] = useState("features");
  const [tab, setTab] = useState(0);
  const [dialog, setDialog] = useState(false);
  const [drawer, setDrawer] = useState(false);
  const [row, setRow] = useState("a");
  const [on, setOn] = useState(true);
  const toast = useToast();
  const confirm = useConfirm();

  return (
    <PageBody>
      <PageHeader
        title="Loop UI reference"
        subtitle="The Loop app's own foundations and components, rendered from the live tokens. How your marketing content looks is set in Settings → Content design. Guidelines live in docs/design-system; this page is the reference to check them against."
      />

      <Section title="Brand" description="The ring is the loop between what a team ships and what the market hears; the ember node is a release entering it.">
        <Grid min={220}>
          <FrostCard sx={{ display: "grid", placeItems: "center", minHeight: 140, color: color.text }}>
            <Logo height={40} />
          </FrostCard>
          <FrostCard sx={{ display: "grid", placeItems: "center", minHeight: 140, bgcolor: "#1b1a1f", color: "#f2f0ec", borderColor: "#1b1a1f" }}>
            <Logo height={40} />
          </FrostCard>
          <FrostCard sx={{ display: "flex", alignItems: "center", justifyContent: "center", gap: 3, minHeight: 140, color: color.text }}>
            <Logo variant="mark" height={40} />
            <Logo variant="mark" height={24} />
            <Logo variant="mark" height={16} />
          </FrostCard>
          <FrostCard sx={{ display: "grid", placeItems: "center", minHeight: 140, color: color.text }}>
            <Logo height={40} tone="mono" />
          </FrostCard>
        </Grid>
      </Section>

      <Section title="Colour" description="Ink for actions and text, warm stone neutrals for surfaces, and Ember used sparingly as the signature. Values shown light · dark.">
        <Typography variant="h3" sx={{ mb: 1.5 }}>Brand and ink</Typography>
        <Grid>
          <Swatch token="brand" note="Marks, focus, live and active indicators" />
          <Swatch token="brandText" note="Brand-coloured text (AA)" />
          <Swatch token="brandFill" />
          <Swatch token="ink" note="Primary actions, checked controls" />
          <Swatch token="onInk" />
        </Grid>
        <Typography variant="h3" sx={{ mt: 3, mb: 1.5 }}>Surfaces, text and lines</Typography>
        <Grid>
          <Swatch token="page" />
          <Swatch token="nav" note="Sidebar, subtle panels" />
          <Swatch token="hoverFill" />
          <Swatch token="text" />
          <Swatch token="muted" note="Secondary text (AA)" />
          <Swatch token="subtle" note="Placeholders, disabled" />
          <Swatch token="hairline" />
          <Swatch token="control" note="Input borders (3:1)" />
        </Grid>
        <Typography variant="h3" sx={{ mt: 3, mb: 1.5 }}>Status</Typography>
        <Grid>
          <Swatch token="success" />
          <Swatch token="warning" />
          <Swatch token="danger" />
          <Swatch token="info" />
          <Swatch token="successFill" />
          <Swatch token="warningFill" />
          <Swatch token="dangerFill" />
          <Swatch token="infoFill" />
        </Grid>
        <Typography variant="h3" sx={{ mt: 3, mb: 1.5 }}>Module accents</Typography>
        <Stack direction="row" spacing={2} flexWrap="wrap" useFlexGap>
          {(Object.keys(accent) as (keyof typeof accent)[]).map((key) => (
            <Stack key={key} direction="row" spacing={1} alignItems="center">
              <PipelineIcon icon="campaign" category={key} size={32} />
              <Typography sx={{ ...typography.label }}>{accent[key].label}</Typography>
            </Stack>
          ))}
        </Stack>
      </Section>

      <Section title="Typography" description="Figtree is the one typeface of Loop, from the 44px sign-in promise to 11px overlines. Code uses the system monospace.">
        <Specimen label="display · 44 / 700"><Typography sx={typography.display}>Every release, launched.</Typography></Specimen>
        <Specimen label="headline · 30 / 600"><Typography sx={typography.headline}>Welcome back</Typography></Specimen>
        <Specimen label="title · 20 / 600"><Typography sx={typography.title}>Release 2026-11-14</Typography></Specimen>
        <Specimen label="heading · 17 / 600"><Typography sx={typography.heading}>Campaign history</Typography></Specimen>
        <Specimen label="subheading · 15 / 600"><Typography sx={typography.subheading}>Phone-number rotation</Typography></Specimen>
        <Specimen label="bodyLg · 15"><Typography sx={typography.bodyLg}>Long-form reading: release notes, drafts and generated copy.</Typography></Specimen>
        <Specimen label="body · 14"><Typography sx={typography.body}>The default for interface text, lists and forms.</Typography></Specimen>
        <Specimen label="caption · 13"><Typography sx={{ ...typography.caption, color: color.muted }}>Supporting text, hints and metadata.</Typography></Specimen>
        <Specimen label="label · 12 / 500"><Typography sx={typography.label}>Field labels, chips and table headers</Typography></Specimen>
        <Specimen label="overline · 11 / 600"><Typography sx={{ ...typography.overline, color: color.muted }}>Navigation group</Typography></Specimen>
        <Specimen label="metric · 24 tabular"><Typography sx={typography.metric}>1,284</Typography></Specimen>
        <Specimen label="code · system mono 13"><Typography sx={typography.code}>release/2026-11-14</Typography></Specimen>
      </Section>

      <Section title="Space, radius and depth" description="A 4px grid. Controls 8px corners, cards 12px, dialogs 16px. Depth comes from hairlines first, shadows second.">
        <Stack direction="row" spacing={1.5} alignItems="flex-end" flexWrap="wrap" useFlexGap sx={{ mb: 3 }}>
          {([1, 2, 3, 4, 5, 6, 8, 10, 12, 16] as const).map((key) => (
            <Box key={key} sx={{ textAlign: "center" }}>
              <Box sx={{ width: space[key], height: space[key], bgcolor: color.brand, borderRadius: radii.xs, mx: "auto" }} />
              <Typography sx={{ fontVariantNumeric: "tabular-nums", fontSize: font.size.micro, color: color.muted, mt: 0.5 }}>{space[key]}</Typography>
            </Box>
          ))}
        </Stack>
        <Stack direction="row" spacing={2} flexWrap="wrap" useFlexGap sx={{ mb: 3 }}>
          {(["xs", "sm", "md", "lg", "xl", "pill"] as const).map((key) => (
            <Box key={key} sx={{ textAlign: "center" }}>
              <Box sx={{ width: 64, height: 48, border: `1px solid ${color.hairlineHover}`, bgcolor: color.nav, borderRadius: radii[key] }} />
              <Typography sx={{ fontVariantNumeric: "tabular-nums", fontSize: font.size.micro, color: color.muted, mt: 0.5 }}>{key} {radius[key]}</Typography>
            </Box>
          ))}
        </Stack>
        <Stack direction="row" spacing={2} flexWrap="wrap" useFlexGap>
          {(["rest", "hover", "raised"] as const).map((key) => (
            <Box key={key} sx={{ width: 140, height: 72, borderRadius: radii.lg, bgcolor: color.raised, border: `1px solid ${color.hairline}`, boxShadow: shadow[key], display: "grid", placeItems: "center" }}>
              <Typography sx={{ fontVariantNumeric: "tabular-nums", fontSize: font.size.label, color: color.muted }}>shadow.{key}</Typography>
            </Box>
          ))}
        </Stack>
      </Section>

      <Section title="Actions" description="One filled action per task. Gray for secondary, text for tertiary, danger only for destructive confirmation. Tab through to see the ember focus ring.">
        <Stack direction="row" spacing={1} flexWrap="wrap" useFlexGap alignItems="center" sx={{ mb: 2 }}>
          <PillButton startIcon={<AddRoundedIcon />}>Start campaign</PillButton>
          <PillButton variant="gray">Preview</PillButton>
          <PillButton variant="text">Cancel</PillButton>
          <PillButton variant="danger" startIcon={<DeleteOutlineRoundedIcon />}>Delete</PillButton>
          <PillButton disabled>Disabled</PillButton>
          <PillButton variant="gray" endIcon={<ArrowOutwardRoundedIcon />}>Open in Drive</PillButton>
        </Stack>
        <Stack direction="row" spacing={1} flexWrap="wrap" useFlexGap alignItems="center">
          <PillButton size="small">Small</PillButton>
          <PillButton size="small" variant="gray">Small gray</PillButton>
          <PillButton size="large">Large</PillButton>
          <Tooltip title="More actions">
            <IconButton aria-label="More actions">
              <MoreHorizRoundedIcon />
            </IconButton>
          </Tooltip>
        </Stack>
      </Section>

      <Section title="Inputs and forms">
        <Box sx={{ display: "grid", gridTemplateColumns: { xs: "1fr", md: "repeat(3, minmax(0, 1fr))" }, gap: 2, mb: 2 }}>
          <TextField label="Feature name" placeholder="Phone-number rotation" helperText="As customers would say it." />
          <TextField select label="Channel" defaultValue="linkedin">
            <MenuItem value="linkedin">LinkedIn post</MenuItem>
            <MenuItem value="onepager">One-pager</MenuItem>
            <MenuItem value="film">Launch film</MenuItem>
          </TextField>
          <TextField label="Sheet ID" error defaultValue="not-a-sheet" helperText="Paste the full Google Sheet link." />
          <TextField label="Search" type="search" placeholder="Search features…" />
          <TextField label="Disabled" disabled defaultValue="Read only" />
          <TextField label="Notes" multiline minRows={2} placeholder="Angle, audience, proof points" />
        </Box>
        <Stack direction="row" spacing={3} flexWrap="wrap" useFlexGap alignItems="center">
          <FormControlLabel control={<Checkbox defaultChecked />} label="Buyer-facing" />
          <FormControlLabel control={<Checkbox />} label="Internal" />
          <RadioGroup row defaultValue="brief">
            <FormControlLabel value="brief" control={<Radio />} label="Brief" />
            <FormControlLabel value="deck" control={<Radio />} label="Deck" />
          </RadioGroup>
          <FormControlLabel control={<Switch checked={on} onChange={(event) => setOn(event.target.checked)} />} label="Daily sync" />
          <Box sx={{ width: 200 }}>
            <Slider defaultValue={40} aria-label="Length" />
          </Box>
        </Stack>
      </Section>

      <Section title="Navigation">
        <Breadcrumbs items={[{ label: "Features", href: "/launches" }, { label: "Phone-number rotation", href: "/launches" }, { label: "LinkedIn post" }]} />
        <Box sx={{ maxWidth: 420, mb: 2.5 }}>
          <Segmented value={segment} onChange={setSegment} options={[{ id: "features", label: "Features" }, { id: "campaigns", label: "Campaigns" }, { id: "history", label: "History" }]} />
        </Box>
        <Tabs value={tab} onChange={(_, next) => setTab(next)} aria-label="Example tabs">
          <Tab label="Overview" />
          <Tab label={<Box sx={{ display: "flex", alignItems: "center", gap: 1 }}>Drafts <CountBadge value={4} /></Box>} />
          <Tab label="Approved" />
        </Tabs>
      </Section>

      <Section title="Status">
        <Stack direction="row" spacing={1} flexWrap="wrap" useFlexGap alignItems="center" sx={{ mb: 2 }}>
          <StatusChip label="Draft" />
          <StatusChip label="Approved" tone="success" dot />
          <StatusChip label="Needs review" tone="warning" dot />
          <StatusChip label="Failed" tone="danger" dot />
          <StatusChip label="Syncing" tone="info" dot />
          <StatusChip label="New" tone="brand" />
          <StatusChip label="Ink" tone="ink" />
          <Chip label="Removable" onDelete={() => undefined} />
        </Stack>
        <Stack direction="row" spacing={1} flexWrap="wrap" useFlexGap alignItems="center" sx={{ mb: 2.5 }}>
          <ToneChip tone={{ label: "Running", color: accent.marketing.main, fill: accent.marketing.fill, live: true }} />
          <ToneChip tone={{ label: "Completed", color: color.success, fill: color.successFill }} />
          <ToneChip tone={{ label: "Needs Google", color: color.warning, fill: color.warningFill }} />
        </Stack>
        <Box sx={{ display: "grid", gridTemplateColumns: { xs: "1fr", sm: "repeat(3, minmax(0, 1fr))" }, gap: 2, mb: 2.5 }}>
          <StatTile label="Features discovered" value="93" hint="12 this week" accent={accent.marketing.main} />
          <StatTile label="Campaigns approved" value="31" hint="Across 6 channels" />
          <StatTile label="Last sync" value="2h" hint="Daily at 08:00" />
        </Box>
        <Stack spacing={1} sx={{ maxWidth: 520 }}>
          <LinearProgress variant="determinate" value={62} aria-label="Progress" />
          <LinearProgress aria-label="Working" />
        </Stack>
      </Section>

      <Section title="Content">
        <Box sx={{ display: "grid", gridTemplateColumns: { xs: "1fr", md: "repeat(2, minmax(0, 1fr))" }, gap: 2, mb: 2 }}>
          <FrostCard interactive>
            <Stack direction="row" spacing={1.5} alignItems="flex-start">
              <PipelineIcon icon="campaign" category="marketing" size={36} />
              <Box sx={{ minWidth: 0 }}>
                <Typography sx={typography.subheading}>Phone-number rotation</Typography>
                <Typography sx={{ ...typography.caption, color: color.muted, mt: 0.5 }}>Operators rotate outbound numbers to protect answer rates. Shipped in release/2026-11-14.</Typography>
                <Stack direction="row" spacing={1} sx={{ mt: 1.5 }}>
                  <StatusChip label="Buyer-facing" tone="success" dot />
                  <StatusChip label="Campaigns" />
                </Stack>
              </Box>
            </Stack>
          </FrostCard>
          <InfoPanel title="Share the sheet with Loop" icon={LightbulbOutlinedIcon} action={<PillButton size="small" variant="gray">Copy service-account email</PillButton>}>
            Loop writes discovered features to your Google Sheet. Give the service account Editor access, then run a sync.
          </InfoPanel>
        </Box>
        <Stack spacing={1} sx={{ maxWidth: 560, mb: 2 }}>
          <ListRow selected={row === "a"} onClick={() => setRow("a")}>
            <Typography sx={typography.subheading}>LinkedIn post</Typography>
            <Typography sx={{ ...typography.caption, color: color.muted }}>Selected row</Typography>
          </ListRow>
          <ListRow selected={row === "b"} current onClick={() => setRow("b")}>
            <Typography sx={typography.subheading}>One-pager</Typography>
            <Typography sx={{ ...typography.caption, color: color.muted }}>Current item (ember marker)</Typography>
          </ListRow>
        </Stack>
        <TableContainer>
          <Table size="small">
            <TableHead>
              <TableRow>
                <TableCell>Feature</TableCell>
                <TableCell>Module</TableCell>
                <TableCell>Status</TableCell>
                <TableCell align="right">Assets</TableCell>
              </TableRow>
            </TableHead>
            <TableBody>
              {[
                ["Phone-number rotation", "Campaigns", <StatusChip key="a" label="Approved" tone="success" dot />, 4],
                ["Agent handoff summary", "Agents", <StatusChip key="b" label="Needs review" tone="warning" dot />, 2],
                ["WhatsApp templates", "WhatsApp", <StatusChip key="c" label="Draft" />, 0],
              ].map(([name, module, status, assets]) => (
                <TableRow key={String(name)} hover>
                  <TableCell>{name}</TableCell>
                  <TableCell sx={{ color: color.muted }}>{module}</TableCell>
                  <TableCell>{status}</TableCell>
                  <TableCell align="right" sx={{ fontVariantNumeric: "tabular-nums" }}>{assets}</TableCell>
                </TableRow>
              ))}
            </TableBody>
          </Table>
        </TableContainer>
      </Section>

      <Section title="Feedback">
        <Banner severity="info" title="Discovery is paused">Loop scans 40 release windows per run. The rest continue on the next sync.</Banner>
        <Banner severity="success">Campaign approved and filed in Drive.</Banner>
        <Banner severity="warning">The Google Sheet hasn&apos;t been read yet. Edits wait until the first sync.</Banner>
        <Banner severity="error">Bitbucket refused the connection. Check the deploy key.</Banner>
        <Stack direction="row" spacing={2} flexWrap="wrap" useFlexGap sx={{ my: 2.5 }}>
          <ToastCard tone="success" message="Campaign approved" onClose={() => undefined} />
          <ToastCard tone="error" message="Sync failed: Sheet 403" onClose={() => undefined} />
        </Stack>
        <Box sx={{ display: "grid", gridTemplateColumns: { xs: "1fr", md: "repeat(2, minmax(0, 1fr))" }, gap: 2, mb: 2.5 }}>
          <EmptyState icon={RocketLaunchOutlinedIcon} title="No releases yet" action={<PillButton size="small" variant="gray">Connect a repository</PillButton>}>
            Loop lists every merged release branch here, with the features inside it.
          </EmptyState>
          <EmptyState>Nothing matches these filters.</EmptyState>
        </Box>
        <Box sx={{ display: "grid", gridTemplateColumns: { xs: "1fr", md: "repeat(2, minmax(0, 1fr))" }, gap: 2 }}>
          <LoadingBlock rows={2} height={56} />
          <Stack spacing={1}>
            <Skeleton variant="text" width="60%" />
            <Skeleton variant="text" width="90%" />
            <Skeleton variant="rounded" height={64} />
          </Stack>
        </Box>
      </Section>

      <Section title="Overlays">
        <Stack direction="row" spacing={1} flexWrap="wrap" useFlexGap>
          <PillButton variant="gray" onClick={() => setDialog(true)}>Open dialog</PillButton>
          <PillButton variant="gray" onClick={() => setDrawer(true)}>Open drawer</PillButton>
          <PillButton variant="gray" onClick={async () => toast((await confirm({ title: "Remove this campaign?", body: "Its drafts are deleted. Files already in Drive stay there.", confirmLabel: "Remove campaign", destructive: true })) ? "Campaign removed" : "Kept", { tone: "success" })}>
            Confirm dialog
          </PillButton>
          <PillButton variant="gray" onClick={() => toast("Draft saved", { tone: "success", action: { label: "Undo", onClick: () => undefined } })}>Show toast</PillButton>
        </Stack>
      </Section>

      <AppDialog
        open={dialog}
        onClose={() => setDialog(false)}
        title="Start a campaign"
        actions={
          <>
            <PillButton variant="text" onClick={() => setDialog(false)}>Cancel</PillButton>
            <PillButton onClick={() => setDialog(false)}>Start</PillButton>
          </>
        }
      >
        <Stack spacing={2}>
          <Typography sx={{ ...typography.body, color: color.muted }}>Loop drafts each format from the release evidence. Nothing is published until you approve it.</Typography>
          <TextField label="Angle" placeholder="Why operators care" fullWidth />
        </Stack>
      </AppDialog>
      <SideDrawer open={drawer} onClose={() => setDrawer(false)}>
        <Stack spacing={2}>
          <Stack direction="row" spacing={1} alignItems="center">
            <CampaignOutlinedIcon sx={{ color: color.muted }} />
            <Typography sx={typography.heading}>Campaign detail</Typography>
          </Stack>
          <Typography sx={{ ...typography.body, color: color.muted }}>Side drawers hold detail and edit flows without leaving the list.</Typography>
          <PillButton variant="gray" onClick={() => setDrawer(false)}>Close</PillButton>
        </Stack>
      </SideDrawer>
    </PageBody>
  );
}
