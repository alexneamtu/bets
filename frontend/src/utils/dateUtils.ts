/**
 * Parse kickoff string handling timezone properly
 */
export function parseKickoff(kickoff: string): Date {
  let kickoffStr = kickoff;
  // Remove Z suffix if present (treat as local time)
  if (kickoffStr.endsWith("Z")) {
    kickoffStr = kickoffStr.slice(0, -1);
  }
  return new Date(kickoffStr);
}

/**
 * Format date as DD.MM.YYYY HH:MM
 */
export function formatDateShort(kickoff: string): string {
  try {
    const date = parseKickoff(kickoff);
    const day = date.getDate().toString().padStart(2, "0");
    const month = (date.getMonth() + 1).toString().padStart(2, "0");
    const year = date.getFullYear();
    const hours = date.getHours().toString().padStart(2, "0");
    const minutes = date.getMinutes().toString().padStart(2, "0");
    return `${day}.${month}.${year} ${hours}:${minutes}`;
  } catch {
    return kickoff;
  }
}

/**
 * Format date for display (shorter version with day name)
 */
export function formatDateDisplay(kickoff: string): string {
  try {
    const date = parseKickoff(kickoff);
    const day = date.getDate().toString().padStart(2, "0");
    const month = (date.getMonth() + 1).toString().padStart(2, "0");
    const hours = date.getHours().toString().padStart(2, "0");
    const minutes = date.getMinutes().toString().padStart(2, "0");
    const dayName = date.toLocaleDateString("en-US", { weekday: "short" });
    return `${dayName} ${day}.${month} ${hours}:${minutes}`;
  } catch {
    return kickoff;
  }
}

/**
 * Format date for tooltip (full version)
 */
export function formatDateFull(kickoff: string): string {
  try {
    const date = parseKickoff(kickoff);
    const day = date.getDate().toString().padStart(2, "0");
    const month = (date.getMonth() + 1).toString().padStart(2, "0");
    const year = date.getFullYear();
    const hours = date.getHours().toString().padStart(2, "0");
    const minutes = date.getMinutes().toString().padStart(2, "0");
    const dayName = date.toLocaleDateString("en-US", { weekday: "long" });
    return `${dayName}, ${day}.${month}.${year} ${hours}:${minutes}`;
  } catch {
    return kickoff;
  }
}

/**
 * Format date-only string (YYYY-MM-DD) as DD.MM.YYYY
 */
export function formatDateOnly(dateStr: string): string {
  try {
    const date = new Date(dateStr + "T00:00:00");
    const day = date.getDate().toString().padStart(2, "0");
    const month = (date.getMonth() + 1).toString().padStart(2, "0");
    const year = date.getFullYear();
    const dayName = date.toLocaleDateString("en-US", { weekday: "short" });
    return `${dayName} ${day}.${month}.${year}`;
  } catch {
    return dateStr;
  }
}

/**
 * Determine match status from kickoff time
 */
export type MatchStatus = "upcoming" | "live" | "completed" | "canceled" | "postponed";

export function getMatchStatusFromKickoff(kickoff: string): MatchStatus {
  try {
    const kickoffTime = parseKickoff(kickoff);
    const now = new Date();
    const timeDiff = now.getTime() - kickoffTime.getTime();
    const hoursPassed = timeDiff / (1000 * 60 * 60);

    if (timeDiff < 0) return "upcoming";
    if (hoursPassed < 3) return "live";
    return "completed";
  } catch {
    return "upcoming";
  }
}
