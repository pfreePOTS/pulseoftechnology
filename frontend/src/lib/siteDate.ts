import { ssrFetchJson } from "./ssrPublicApi";

/**
 * Dates on the public site render in the backend's SITE_TIMEZONE (not the
 * server's UTC clock). Format on the server and pass strings to client
 * components so SSR and hydration markup match.
 */
export const DEFAULT_SITE_TIMEZONE = "America/New_York";

export function resolveSiteTimezone(raw: unknown): string {
  if (typeof raw !== "string" || !raw.trim()) return DEFAULT_SITE_TIMEZONE;
  const zone = raw.trim();
  try {
    new Intl.DateTimeFormat("en-US", { timeZone: zone });
    return zone;
  } catch {
    return DEFAULT_SITE_TIMEZONE;
  }
}

export async function getSiteTimezone(): Promise<string> {
  const data = await ssrFetchJson<{ timezone?: string }>("/api/public/site-settings");
  return resolveSiteTimezone(data?.timezone);
}

export function formatSiteDate(
  date: Date,
  timeZone: string,
  options: Intl.DateTimeFormatOptions,
): string {
  return new Intl.DateTimeFormat("en-US", { ...options, timeZone }).format(date);
}

/** Article teaser label: "Dec 1", or "Nov 20, 2025" outside the current site-local year. */
export function formatStoryDate(
  iso: string | null,
  timeZone: string,
  now: Date = new Date(),
): string {
  if (!iso) return "";
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return "";
  const year = (x: Date) => formatSiteDate(x, timeZone, { year: "numeric" });
  const sameYear = year(d) === year(now);
  return formatSiteDate(d, timeZone, {
    month: "short",
    day: "numeric",
    ...(sameYear ? {} : { year: "numeric" }),
  });
}
