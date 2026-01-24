import { useEffect, useRef, useCallback, useState } from "react";

interface UsePollingOptions {
  /** Polling interval in milliseconds */
  interval: number;
  /** Whether polling is enabled */
  enabled?: boolean;
  /** Only poll when window is visible */
  pauseWhenHidden?: boolean;
}

interface UsePollingResult {
  /** Whether polling is currently active */
  isPolling: boolean;
  /** Last time data was fetched */
  lastFetched: Date | null;
  /** Manually trigger a refresh */
  refresh: () => void;
  /** Time until next poll in seconds */
  timeUntilNextPoll: number;
}

/**
 * Hook for polling data at regular intervals.
 *
 * Features:
 * - Pauses when browser tab is hidden (optional)
 * - Provides manual refresh
 * - Tracks last fetch time
 * - Shows countdown to next poll
 *
 * @param fetchFn - Async function to call on each poll
 * @param options - Polling configuration
 */
export function usePolling<T>(
  fetchFn: () => Promise<T>,
  options: UsePollingOptions
): UsePollingResult {
  const { interval, enabled = true, pauseWhenHidden = true } = options;

  const [isPolling, setIsPolling] = useState(false);
  const [lastFetched, setLastFetched] = useState<Date | null>(null);
  const [timeUntilNextPoll, setTimeUntilNextPoll] = useState(0);

  const intervalRef = useRef<ReturnType<typeof setInterval> | null>(null);
  const countdownRef = useRef<ReturnType<typeof setInterval> | null>(null);
  const isVisibleRef = useRef(true);

  const doFetch = useCallback(async () => {
    if (!enabled) return;
    if (pauseWhenHidden && !isVisibleRef.current) return;

    setIsPolling(true);
    try {
      await fetchFn();
      setLastFetched(new Date());
      setTimeUntilNextPoll(Math.floor(interval / 1000));
    } catch (error) {
      console.error("Polling fetch failed:", error);
    } finally {
      setIsPolling(false);
    }
  }, [fetchFn, enabled, pauseWhenHidden, interval]);

  // Handle visibility changes
  useEffect(() => {
    if (!pauseWhenHidden) return;

    const handleVisibilityChange = () => {
      isVisibleRef.current = document.visibilityState === "visible";
      // Immediately fetch when becoming visible
      if (isVisibleRef.current && enabled) {
        doFetch();
      }
    };

    document.addEventListener("visibilitychange", handleVisibilityChange);
    return () => {
      document.removeEventListener("visibilitychange", handleVisibilityChange);
    };
  }, [pauseWhenHidden, enabled, doFetch]);

  // Set up polling interval
  useEffect(() => {
    if (!enabled) {
      if (intervalRef.current) {
        clearInterval(intervalRef.current);
        intervalRef.current = null;
      }
      return;
    }

    // Initial fetch
    doFetch();

    // Set up interval
    intervalRef.current = setInterval(doFetch, interval);

    return () => {
      if (intervalRef.current) {
        clearInterval(intervalRef.current);
        intervalRef.current = null;
      }
    };
  }, [enabled, interval, doFetch]);

  // Countdown timer
  useEffect(() => {
    if (!enabled) return;

    countdownRef.current = setInterval(() => {
      setTimeUntilNextPoll((prev) => Math.max(0, prev - 1));
    }, 1000);

    return () => {
      if (countdownRef.current) {
        clearInterval(countdownRef.current);
        countdownRef.current = null;
      }
    };
  }, [enabled]);

  const refresh = useCallback(() => {
    doFetch();
  }, [doFetch]);

  return {
    isPolling,
    lastFetched,
    refresh,
    timeUntilNextPoll,
  };
}

export default usePolling;
