import { createContext } from "react";

export interface ScraperState {
  isRunning: boolean;
  progress: number;
  message: string;
  error: string | null;
  jobId: string | null;
}

export interface Settings {
  ticketStake: number;
  systemStakePerCombo: number;
}

export interface ScraperContextValue {
  scraperState: ScraperState;
  settings: Settings;
  startScraper: () => Promise<void>;
  updateSettings: (settings: Partial<Settings>) => void;
  clearError: () => void;
}

export const defaultSettings: Settings = {
  ticketStake: 20,
  systemStakePerCombo: 5,
};

export const ScraperContext = createContext<ScraperContextValue | null>(null);
