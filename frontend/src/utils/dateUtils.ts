/**
 * Parse kickoff string handling timezone properly.
 *
 * Kickoff times from the backend are in UTC with Z suffix.
 * This function parses them correctly and returns a Date object
 * that represents the correct moment in time.
 */
export function parseKickoff(kickoff: string): Date {
  if (!kickoff) {
    return new Date();
  }

  // Parse the date string directly - JS handles Z suffix correctly as UTC
  // For naive strings without timezone, assume UTC and add Z suffix
  let kickoffStr = kickoff;
  if (!kickoffStr.endsWith("Z") && !kickoffStr.includes("+") && kickoffStr.split("-").length <= 3) {
    // Naive datetime string - assume UTC
    kickoffStr = kickoffStr + "Z";
  }

  const date = new Date(kickoffStr);

  // Return current date if parsing failed
  if (isNaN(date.getTime())) {
    console.warn(`Invalid kickoff date: ${kickoff}`);
    return new Date();
  }
  return date;
}

/**
 * Format date for display as DD.MM.YYYY HH:MM
 */
export function formatDateDisplay(kickoff: string): string {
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
    return `${day}.${month}.${year}`;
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
