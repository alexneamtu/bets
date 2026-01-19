import { createContext, useContext, useState, useCallback, useEffect, ReactNode } from "react";
import { triggerScraper, getJobStatus } from "../services/api";

interface ScraperState {
  isRunning: boolean;
  progress: number;
  message: string;
  error: string | null;
  jobId: string | null;
}

interface Settings {
  ticketStake: number;
  systemStakePerCombo: number;
}

interface ScraperContextValue {
  scraperState: ScraperState;
  settings: Settings;
  startScraper: () => Promise<void>;
  updateSettings: (settings: Partial<Settings>) => void;
  clearError: () => void;
}

const defaultSettings: Settings = {
  ticketStake: 20,
  systemStakePerCombo: 5,
};

const ScraperContext = createContext<ScraperContextValue | null>(null);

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
    }, 1000);

    // Timeout after 3 minutes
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
    }, 180000);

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

export function useScraper() {
  const context = useContext(ScraperContext);
  if (!context) {
    throw new Error("useScraper must be used within a ScraperProvider");
  }
  return context;
}
