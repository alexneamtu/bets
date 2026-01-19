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

// Research types
export interface NewsItem {
  headline: string;
  source: string;
  url: string;
  sentiment: "negative" | "neutral" | "positive";
  category: "injury" | "lineup" | "form" | "suspension" | "general";
}

export interface TipsterPrediction {
  source: string;
  prediction: string;
  confidence: "low" | "medium" | "high";
  reasoning: string;
}

export interface MatchResearch {
  match_id: number;
  home_team: string;
  away_team: string;
  news_items: NewsItem[];
  tipster_predictions: TipsterPrediction[];
  consensus: string;
  key_factors: string[];
  fetched_at: string;
  cached: boolean;
}

// Value Bet types
export interface ValueBet {
  match_id: number;
  home_team: string;
  away_team: string;
  league: string;
  kickoff: string;
  home_odds: number;
  draw_odds: number;
  away_odds: number;
  best_bet: "Home" | "Draw" | "Away";
  odds: number;
  edge_percent: number;
  model_probability: number;
  implied_probability: number;
  stake_ron: number;
  potential_win_ron: number;
  news_summary?: string;
  key_factors?: string[];
}

export interface ValueBetsResponse {
  value_bets: ValueBet[];
  total_matches_analyzed: number;
  daily_budget_ron: number;
  min_edge_threshold: number;
}
