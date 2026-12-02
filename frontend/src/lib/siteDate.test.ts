import { describe, expect, it } from "vitest";
import {
  DEFAULT_SITE_TIMEZONE,
  formatSiteDate,
  formatStoryDate,
  resolveSiteTimezone,
} from "./siteDate";

// 8:09 PM Eastern on Dec 1 is already Dec 2 in UTC.
const EVENING_EASTERN = new Date("2026-12-02T01:09:00Z");

describe("resolveSiteTimezone", () => {
  it("defaults to New York for missing or invalid zones", () => {
    expect(DEFAULT_SITE_TIMEZONE).toBe("America/New_York");
    expect(resolveSiteTimezone(undefined)).toBe("America/New_York");
    expect(resolveSiteTimezone("Mars/Olympus_Mons")).toBe("America/New_York");
  });

  it("keeps a valid IANA zone", () => {
    expect(resolveSiteTimezone("America/Chicago")).toBe("America/Chicago");
  });
});

describe("formatSiteDate", () => {
  it("formats the radar Updated date in the site timezone, not UTC", () => {
    const opts = { month: "short", day: "numeric", year: "numeric" } as const;
    expect(formatSiteDate(EVENING_EASTERN, "America/New_York", opts)).toBe("Dec 1, 2026");
    expect(formatSiteDate(EVENING_EASTERN, "UTC", opts)).toBe("Dec 2, 2026");
  });
});

describe("formatStoryDate", () => {
  it("uses the site timezone for the calendar day", () => {
    expect(formatStoryDate("2026-12-02T01:09:00Z", "America/New_York", EVENING_EASTERN)).toBe(
      "Dec 1",
    );
  });

  it("adds the year when it differs from the current site-local year", () => {
    expect(formatStoryDate("2025-11-20T15:00:00Z", "America/New_York", EVENING_EASTERN)).toBe(
      "Nov 20, 2025",
    );
  });

  it("returns empty string for missing or invalid input", () => {
    expect(formatStoryDate(null, "America/New_York")).toBe("");
    expect(formatStoryDate("not-a-date", "America/New_York")).toBe("");
  });
});
