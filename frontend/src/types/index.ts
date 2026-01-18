// Match and Odds types
export interface Odds {
  "1": number;
  X: number;
  "2": number;
}

export interface Match {
  id: number;
  home_team: string;
  away_team: string;
  odds: Odds;
  kickoff: string;
  league?: string;
}

// Analysis types
export interface Probabilities {
  home_win: number;
  draw: number;
  away_win: number;
}

export interface Prediction {
  expected_score: string;
  probabilities: Probabilities;
  expected_home_goals: number;
  expected_away_goals: number;
  most_likely_score: string;
  most_likely_score_probability: number;
}

export type RecommendationAdvice = "BET" | "CONSIDER" | "SKIP";
export type Confidence = "high" | "medium" | "low";

export interface Recommendation {
  outcome: string;
  ev: number;
  edge_percentage: number;
  advice: RecommendationAdvice;
  confidence: Confidence;
  recommended_bet: number;
  kelly_fraction: number;
}

export interface AnalysisResult {
  match_id: number;
  prediction: Prediction;
  recommendation: Recommendation;
}

// API response types
export interface MatchesResponse {
  matches: Match[];
}
