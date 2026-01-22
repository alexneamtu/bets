import { useState, useCallback, useEffect, ReactNode } from "react";
import { triggerScraper, getJobStatus } from "../services/api";
import {
  ScraperContext,
  ScraperState,
  Settings,
  defaultSettings,
} from "./scraperContextValue";

// Re-export context for consumers
export { ScraperContext } from "./scraperContextValue";
export type { ScraperContextValue, ScraperState, Settings } from "./scraperContextValue";

// Configurable timeouts (in milliseconds)
const SCRAPER_TIMEOUT_MS = 180000; // 3 minutes
const POLL_INTERVAL_MS = 1000; // 1 second

export function ScraperProvider({ children, onScraperComplete }: { children: ReactNode; onScraperComplete?: () => void }) {
  const [scraperState, setScraperState] = useState<ScraperState>({
    isRunning: false,
    progress: 0,
    message: "",
    error: null,
    jobId: null,
  });

  const [settings, setSettings] = useState<Settings>(() => {
    // Load from localStorage on init
    const saved = localStorage.getItem("bettingSettings");
    if (saved) {
      try {
        return { ...defaultSettings, ...JSON.parse(saved) };
      } catch {
        return defaultSettings;
      }
    }
    return defaultSettings;
  });

  // Save settings to localStorage whenever they change
  useEffect(() => {
    localStorage.setItem("bettingSettings", JSON.stringify(settings));
  }, [settings]);

  const updateSettings = useCallback((newSettings: Partial<Settings>) => {
    setSettings((prev) => ({ ...prev, ...newSettings }));
  }, []);

  const clearError = useCallback(() => {
    setScraperState((prev) => ({ ...prev, error: null }));
  }, []);

  // Poll for job status when we have a running job
  useEffect(() => {
    if (!scraperState.isRunning || !scraperState.jobId) return;

    const pollInterval = setInterval(async () => {
      try {
        const status = await getJobStatus(scraperState.jobId!);
        setScraperState((prev) => ({
          ...prev,
          progress: status.progress,
          message: status.message,
        }));

        if (status.status === "completed") {
          clearInterval(pollInterval);
          setScraperState({
            isRunning: false,
            progress: 0,
            message: "",
            error: null,
            jobId: null,
          });
          onScraperComplete?.();
        } else if (status.status === "failed") {
          clearInterval(pollInterval);
          setScraperState((prev) => ({
            ...prev,
            isRunning: false,
            error: status.error || "Scraper failed",
            jobId: null,
          }));
        }
      } catch {
        // Keep polling on network errors
      }
    }, POLL_INTERVAL_MS);

    // Timeout after configured duration
    const timeout = setTimeout(() => {
      clearInterval(pollInterval);
      setScraperState((prev) => {
        if (prev.isRunning) {
          return {
            ...prev,
            isRunning: false,
            error: "Scraper timed out. Check logs for details.",
            jobId: null,
          };
        }
        return prev;
      });
    }, SCRAPER_TIMEOUT_MS);

    return () => {
      clearInterval(pollInterval);
      clearTimeout(timeout);
    };
  }, [scraperState.isRunning, scraperState.jobId, onScraperComplete]);

  const startScraper = useCallback(async () => {
    if (scraperState.isRunning) return;

    setScraperState({
      isRunning: true,
      progress: 0,
      message: "Starting...",
      error: null,
      jobId: null,
    });

    try {
      const response = await triggerScraper();

      if (response.job_id) {
        setScraperState((prev) => ({
          ...prev,
          jobId: response.job_id!,
        }));
      } else {
        // Synchronous mode - completed immediately
        setScraperState({
          isRunning: false,
          progress: 0,
          message: "",
          error: null,
          jobId: null,
        });
        onScraperComplete?.();
      }
    } catch (err) {
      setScraperState({
        isRunning: false,
        progress: 0,
        message: "",
        error: "Failed to start scraper. Please try again.",
        jobId: null,
      });
      console.error(err);
    }
  }, [scraperState.isRunning, onScraperComplete]);

  return (
    <ScraperContext.Provider value={{ scraperState, settings, startScraper, updateSettings, clearError }}>
      {children}
    </ScraperContext.Provider>
  );
}
