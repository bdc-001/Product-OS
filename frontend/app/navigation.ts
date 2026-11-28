import SchoolOutlinedIcon from "@mui/icons-material/SchoolOutlined";
import FolderOpenOutlinedIcon from "@mui/icons-material/FolderOpenOutlined";
import FactCheckOutlinedIcon from "@mui/icons-material/FactCheckOutlined";
import type { ElementType } from "react";
import AccountTreeOutlinedIcon from "@mui/icons-material/AccountTreeOutlined";
import AdminPanelSettingsOutlinedIcon from "@mui/icons-material/AdminPanelSettingsOutlined";
import BadgeOutlinedIcon from "@mui/icons-material/BadgeOutlined";
import BusinessCenterOutlinedIcon from "@mui/icons-material/BusinessCenterOutlined";
import CableOutlinedIcon from "@mui/icons-material/CableOutlined";
import CalendarTodayOutlinedIcon from "@mui/icons-material/CalendarTodayOutlined";
import CampaignOutlinedIcon from "@mui/icons-material/CampaignOutlined";
import ChatBubbleOutlineRoundedIcon from "@mui/icons-material/ChatBubbleOutlineRounded";
import CodeOutlinedIcon from "@mui/icons-material/CodeOutlined";
import ConfirmationNumberOutlinedIcon from "@mui/icons-material/ConfirmationNumberOutlined";
import DescriptionOutlinedIcon from "@mui/icons-material/DescriptionOutlined";
import ForkRightOutlinedIcon from "@mui/icons-material/ForkRightOutlined";
import GroupOutlinedIcon from "@mui/icons-material/GroupOutlined";
import HomeOutlinedIcon from "@mui/icons-material/HomeOutlined";
import MapOutlinedIcon from "@mui/icons-material/MapOutlined";
import MenuBookOutlinedIcon from "@mui/icons-material/MenuBookOutlined";
import NewReleasesOutlinedIcon from "@mui/icons-material/NewReleasesOutlined";
import NotesOutlinedIcon from "@mui/icons-material/NotesOutlined";
import NotificationsNoneOutlinedIcon from "@mui/icons-material/NotificationsNoneOutlined";
import PaletteOutlinedIcon from "@mui/icons-material/PaletteOutlined";
import PointOfSaleOutlinedIcon from "@mui/icons-material/PointOfSaleOutlined";
import EventRepeatOutlinedIcon from "@mui/icons-material/EventRepeatOutlined";
import RecentActorsOutlinedIcon from "@mui/icons-material/RecentActorsOutlined";
import TaskAltOutlinedIcon from "@mui/icons-material/TaskAltOutlined";
import TravelExploreOutlinedIcon from "@mui/icons-material/TravelExploreOutlined";
import RecordVoiceOverOutlinedIcon from "@mui/icons-material/RecordVoiceOverOutlined";
import TuneOutlinedIcon from "@mui/icons-material/TuneOutlined";
import VideoCameraFrontOutlinedIcon from "@mui/icons-material/VideoCameraFrontOutlined";
import ViewQuiltOutlinedIcon from "@mui/icons-material/ViewQuiltOutlined";
import { pageModule, viewableLinks, type Level, type ModuleId } from "@/app/access";
import { hiddenInMarketingOnly, marketingOnlyOutputs, marketingOnlySettings } from "@/app/marketing-mode";
import { isSalesPage, withoutSales } from "@/app/sales-mode";
import type { Category } from "@/app/ui/tokens";

export type NavLink = {
  href: string;
  label: string;
  Icon: ElementType;
  group: string;
  category?: Category;
  /** Pipelines whose output this page shows; the link hides when all of them are turned off. */
  pipelines?: string[];
  /** Extra path prefixes that count as this page. */
  also?: string[];
  /** Path prefixes under `href` that belong to another page (Opportunities owns `/sales/<id>`, not `/sales/tasks`). */
  except?: string[];
  keywords?: string;
  /** A product-management page: hidden in marketing-only mode (app/marketing-mode.ts). */
  pm?: boolean;
  /** A Sales page: hidden when the workspace's Sales section is off (app/sales-mode.ts). */
  sales?: boolean;
  /** The module this page belongs to (app/access.ts): hidden, and "no access" when opened, below View. */
  module?: ModuleId;
};

/** The member's level on a module; null while GET /api/me loads (nothing is hidden yet). */
export type LevelFor = ((module: ModuleId) => Level) | null;

/** Platform surfaces: always present. */
export const PRIMARY: NavLink[] = [
  { href: "/", group: "Workspace", label: "Home", Icon: HomeOutlinedIcon, category: "system", keywords: "overview dashboard", module: "product.briefing" },
];

/** Where pipeline output lives: Marketing (Loop's main job), Sales, Product, Knowledge. Every group starts folded. */
export const OUTPUTS: NavLink[] = [
  { href: "/launches", group: "Marketing", label: "Launches", Icon: CampaignOutlinedIcon, category: "marketing", pipelines: ["feature-discovery", "campaigns", "launch-films"], keywords: "features launches marketing-worthy runs campaigns mastersheet films posts", module: "marketing.launches" },
  { href: "/avatar", group: "Marketing", label: "Avatar videos", Icon: VideoCameraFrontOutlinedIcon, category: "marketing", pipelines: ["avatar-videos"], keywords: "heygen presenter voice", module: "marketing.avatar_videos" },
  { href: "/competitors", group: "Marketing", label: "Market watch", Icon: TravelExploreOutlinedIcon, category: "marketing", pipelines: ["market-watch"], keywords: "competitors news pricing", module: "marketing.market_watch" },
  { href: "/sales/tasks", group: "Sales", label: "Tasks", Icon: TaskAltOutlinedIcon, category: "sales", keywords: "sales follow-ups today overdue next steps", sales: true, module: "sales.opportunities" },
  { href: "/sales/review", group: "Sales", label: "Review matches", Icon: FactCheckOutlinedIcon, category: "sales", keywords: "sales evidence possible matches meetings emails recordings review", sales: true, module: "sales.opportunities" },
  { href: "/sales/library", group: "Sales", label: "Content library", Icon: FolderOpenOutlinedIcon, category: "sales", keywords: "sales files collateral decks case studies approved sharing", sales: true, module: "sales.opportunities" },
  { href: "/sales/improve", group: "Sales", label: "Improve", Icon: SchoolOutlinedIcon, category: "sales", keywords: "sales objections knowledge gaps learning coaching", sales: true, module: "sales.opportunities" },
  { href: "/sales", group: "Sales", label: "Opportunities", Icon: BusinessCenterOutlinedIcon, category: "sales", except: ["/sales/tasks", "/sales/review", "/sales/library", "/sales/improve"], keywords: "sales deals accounts hubspot pipeline contacts", sales: true, module: "sales.opportunities" },
  { href: "/week", group: "Product", label: "This week", Icon: CalendarTodayOutlinedIcon, category: "product", pipelines: ["briefing", "daily-sync"], keywords: "standup briefing", pm: true, module: "product.briefing" },
  { href: "/jira", group: "Product", label: "Jira", Icon: ConfirmationNumberOutlinedIcon, category: "product", pipelines: ["jira-sync", "copilot"], also: ["/issues"], keywords: "tickets issues board", pm: true, module: "product.jira" },
  { href: "/cliq", group: "Product", label: "Cliq", Icon: ChatBubbleOutlineRoundedIcon, category: "product", pipelines: ["cliq-sync"], keywords: "chat messages", pm: true, module: "product.cliq" },
  { href: "/releases", group: "Product", label: "Releases", Icon: NewReleasesOutlinedIcon, category: "product", pipelines: ["release-notes"], keywords: "release notes branches", module: "marketing.releases" },
  { href: "/prototype", group: "Product", label: "Prototypes", Icon: ViewQuiltOutlinedIcon, category: "product", pipelines: ["prototypes"], keywords: "prototype ui", pm: true, module: "product.prototypes" },
  { href: "/prd", group: "Product", label: "PRDs", Icon: DescriptionOutlinedIcon, category: "product", pipelines: ["prd"], keywords: "requirements spec", pm: true, module: "product.prds" },
  { href: "/roadmap", group: "Product", label: "Roadmap", Icon: MapOutlinedIcon, category: "product", pipelines: ["roadmap"], keywords: "epics quarter", pm: true, module: "product.roadmap" },
  { href: "/codebase", group: "Knowledge", label: "Codebase", Icon: CodeOutlinedIcon, category: "knowledge", pipelines: ["codebase"], keywords: "ask code how does the product work questions", module: "product.codebase" },
  { href: "/notes", group: "Knowledge", label: "Notes", Icon: NotesOutlinedIcon, category: "knowledge", pipelines: ["notes"], keywords: "daily notes learnings", module: "knowledge.notes" },
  { href: "/lms", group: "Knowledge", label: "Library", Icon: MenuBookOutlinedIcon, category: "knowledge", pipelines: ["library"], keywords: "documents pdf lms", module: "knowledge.notes" },
];

export const LINKS: NavLink[] = [...PRIMARY, ...OUTPUTS];

export const SETTINGS_LINKS: NavLink[] = [
  { href: "/settings/briefing", group: "You", label: "Your briefing", Icon: NotificationsNoneOutlinedIcon, keywords: "briefing delivery email cliq my preferences", pm: true, module: "product.briefing" },
  { href: "/settings", group: "Workspace", label: "General", Icon: TuneOutlinedIcon, keywords: "name timezone theme" },
  { href: "/settings/profile", group: "Workspace", label: "Product profile", Icon: BadgeOutlinedIcon, keywords: "product description brand tone jira scope" },
  { href: "/settings/design", group: "Workspace", label: "Content design", Icon: PaletteOutlinedIcon, keywords: "design system brand colours colors fonts logo wordmark pdf collateral one-pager voice" },
  { href: "/settings/voices", group: "Workspace", label: "Brand voices", Icon: RecordVoiceOverOutlinedIcon, keywords: "voices narrator speaker cartesia elevenlabs heygen tts film audio" },
  { href: "/settings/market-watch", group: "Workspace", label: "Market watch", Icon: TravelExploreOutlinedIcon, keywords: "market watch topics competitors news region words", module: "marketing.market_watch" },
  { href: "/settings/people", group: "Workspace", label: "People", Icon: RecentActorsOutlinedIcon, keywords: "team roster developers qa", pm: true },
  { href: "/settings/pipelines", group: "Automation", label: "Pipelines", Icon: AccountTreeOutlinedIcon, keywords: "runs schedules automation" },
  { href: "/settings/schedules", group: "Automation", label: "Schedules", Icon: EventRepeatOutlinedIcon, keywords: "schedule cron daily sync next run timing" },
  { href: "/settings/connections", group: "Automation", label: "Connections", Icon: CableOutlinedIcon, keywords: "integrations connections api keys personal organization hubspot fireflies jira cliq llm google" },
  { href: "/settings/repositories", group: "Automation", label: "Repositories", Icon: ForkRightOutlinedIcon, keywords: "git branches bitbucket github gitlab" },
  { href: "/settings/sales", group: "Sales", label: "Sales", Icon: PointOfSaleOutlinedIcon, keywords: "sales hubspot pipeline stages fireflies deals", sales: true, module: "sales.opportunities" },
  { href: "/settings/members", group: "Access", label: "Members & roles", Icon: GroupOutlinedIcon, keywords: "invite owner admin member" },
  { href: "/settings/security", group: "Access", label: "Security & audit", Icon: AdminPanelSettingsOutlinedIcon, keywords: "audit log activity" },
];

function matches(href: string, path: string) {
  return href === "/" ? path === "/" : path === href || path.startsWith(`${href}/`);
}

export function isActive(link: Pick<NavLink, "href" | "also" | "except">, path: string): boolean {
  if ((link.except || []).some((prefix) => matches(prefix, path))) return false;
  return matches(link.href, path) || (link.also || []).some((prefix) => matches(prefix, path));
}

/** The settings section a path belongs to; General only owns `/settings` itself. */
export function settingsSection(path: string): NavLink | undefined {
  return SETTINGS_LINKS.find((link) => link.href === path) || SETTINGS_LINKS.find((link) => link.href !== "/settings" && isActive(link, path));
}

export function pageTitle(path: string): string {
  if (path.startsWith("/settings")) return settingsSection(path)?.label || "Settings";
  if (path.startsWith("/issues/")) return "Ticket details";
  if (path.startsWith("/onboarding")) return "Set up your workspace";
  if (path.startsWith("/console")) return "Internal console";
  if (path === "/design" || path.startsWith("/design/")) return "Loop UI reference";
  return LINKS.find((link) => isActive(link, path))?.label || "Workspace";
}

/** Output links, without those whose pipelines are all turned off, without product-management pages in
 * marketing-only mode (where Releases moves into the Marketing group), and without Sales when it is off. */
/** Also without the pages whose module the member's role cannot view (app/access.ts). */
export function visibleOutputs(enabled: Record<string, boolean> | null, marketingOnly = false, salesEnabled = true, levelFor: LevelFor = null): NavLink[] {
  const links = viewableLinks(withoutSales(enabled ? OUTPUTS.filter((link) => !link.pipelines?.length || link.pipelines.some((id) => enabled[id] !== false)) : OUTPUTS, salesEnabled), levelFor);
  return marketingOnly ? marketingOnlyOutputs(links) : links;
}

/** Home and other platform links; marketing-only workspaces land on Launches instead of Home, and roles without
 * the briefing land on their first page (`landingPath`). */
export function primaryLinks(marketingOnly = false, levelFor: LevelFor = null): NavLink[] {
  return marketingOnly ? [] : viewableLinks(PRIMARY, levelFor);
}

/** Settings stay open to everyone; only the pages of a module the role cannot view (Your briefing, Sales) leave. */
export function visibleSettings(marketingOnly = false, salesEnabled = true, levelFor: LevelFor = null): NavLink[] {
  const links = viewableLinks(withoutSales(SETTINGS_LINKS, salesEnabled), levelFor);
  return marketingOnly ? marketingOnlySettings(links) : links;
}

/** The module a page belongs to (undefined: open to every role). */
export function moduleOfPage(path: string): ModuleId | undefined {
  return pageModule(path, [...LINKS, ...SETTINGS_LINKS]);
}

/** Whether a page is hidden in marketing-only mode (the shell then sends you to Launches). */
export function hiddenPage(path: string): boolean {
  return hiddenInMarketingOnly(path, [...OUTPUTS, ...SETTINGS_LINKS]);
}

/** Whether a page belongs to the Sales section (hidden, and redirected to the home page, when Sales is off). */
export function salesPage(path: string): boolean {
  return isSalesPage(path, [...OUTPUTS, ...SETTINGS_LINKS]);
}
