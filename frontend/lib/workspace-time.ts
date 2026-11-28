/**
 * The open workspace's time zone and locale (its market), for dates and numbers shown anywhere. Set once when the
 * workspace loads (app/workspace.tsx); until then the browser's own zone and language are used. Never a fixed country.
 */
let zone = "";
let locale = "";

export function setWorkspaceTime(timezone?: string | null, marketLocale?: string | null) {
  zone = (timezone || "").trim();
  locale = (marketLocale || "").trim();
}

/** IANA zone, e.g. "Europe/Berlin". */
export function workspaceZone(): string {
  if (zone) return zone;
  try {
    return Intl.DateTimeFormat().resolvedOptions().timeZone || "UTC";
  } catch {
    return "UTC";
  }
}

/** BCP 47 locale for formatting, e.g. "en-IN". */
export function workspaceLocale(): string {
  if (locale) return locale;
  return typeof navigator !== "undefined" && navigator.language ? navigator.language : "en-US";
}

/** The zone's short name for labels ("IST", "CET", "GMT+5:30"). */
export function zoneLabel(at: Date = new Date()): string {
  try {
    const part = new Intl.DateTimeFormat(workspaceLocale(), { timeZone: workspaceZone(), timeZoneName: "short" })
      .formatToParts(at).find((p) => p.type === "timeZoneName");
    return part?.value || workspaceZone();
  } catch {
    return workspaceZone();
  }
}
