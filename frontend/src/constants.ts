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
