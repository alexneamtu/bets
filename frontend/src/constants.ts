export const CONFIDENCE_THRESHOLDS = {
  HIGH: 0.1,
  MEDIUM: 0.05,
} as const;

export const EDGE_THRESHOLDS = {
  BET: 5.0,
  CONSIDER: 2.0,
} as const;

export const RECOMMENDATION_COLORS = {
  BET: "success",
  CONSIDER: "warning",
  SKIP: "danger",
} as const;

// Sport icons used throughout the app
export const SPORT_ICONS: Record<string, string> = {
  football: "⚽",
  tennis: "🎾",
};

// Sport filter labels for filter buttons (with text)
export const SPORT_FILTER_LABELS: Record<string, string> = {
  all: "All Sports",
  football: "Football",
  tennis: "Tennis",
};

// Sport filter icons for compact filter display
export const SPORT_FILTER_ICONS: Record<string, string> = {
  all: "🏆",
  football: "⚽",
  tennis: "🎾",
};
