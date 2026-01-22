// Match and Odds types
export interface Odds {
  "1": number;
  X?: number; // Optional for tennis matches (no draw)
  "2": number;
}

export interface Match {
  id: number;
  home_team: string;
  away_team: string;
  odds: Odds;
  kickoff: string;
  league?: string;
  sport?: string;
  status?: "upcoming" | "live" | "completed" | "canceled" | "postponed";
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

export interface MatchResult {
  home_score: number;
  away_score: number;
  status: string;
}

export interface Sentiment {
  score: number;
  interpretation: "positive" | "neutral" | "negative";
}

export interface AnalysisResult {
  match_id: number;
  prediction: Prediction;
  sentiment: Sentiment;
  recommendation: Recommendation;
  result?: MatchResult;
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
  draw_odds?: number; // Optional - null for tennis
  away_odds: number;
  best_bet: "Home" | "Draw" | "Away" | "Player 1" | "Player 2";
  odds: number;
  edge_percent: number;
  model_probability: number;
  implied_probability: number;
  stake_ron: number;
  potential_win_ron: number;
  news_summary?: string;
  key_factors?: string[];
  sport?: string;
}

// Ticket types
export interface TicketSelection {
  home_team: string;
  away_team: string;
  bet_code: string; // "1", "X", or "2"
  odds: number;
  edge_percent: number;
}

export interface TicketRecommendation {
  ticket_type: "accumulator" | "system";
  selections: TicketSelection[];
  combined_odds: number;
  stake_ron: number;
  potential_win_ron: number;
  description: string;
}

export interface TicketResult {
  date: string;
  ticket_type: string;
  selections_won: number;
  selections_total: number;
  combined_odds: number;
  stake_ron: number;
  profit_ron: number;
  won: boolean;
}

export interface TicketStats {
  total_tickets: number;
  won_tickets: number;
  win_rate: number;
  total_staked: number;
  total_profit: number;
  roi: number;
}

export interface ValueBetsResponse {
  value_bets: ValueBet[];
  total_matches_analyzed: number;
  daily_budget_ron: number;
  min_edge_threshold: number;
  recommended_ticket?: TicketRecommendation;
  alternative_ticket?: TicketRecommendation;
}

export interface TicketResultsResponse {
  results: TicketResult[];
  stats: TicketStats;
}

// Daily Pick types
export interface DailyPickSelection {
  home_team: string;
  away_team: string;
  bet_code: string; // "1", "X", or "2"
  odds: number;
  edge_percent: number;
  match_id?: number;
  kickoff?: string;
  sport?: string;
  result?: "won" | "lost" | "pending" | "partial";
  home_score?: number;
  away_score?: number;
  key_factors?: string[];
}

export interface DailyPickTicket {
  ticket_type?: string;
  description?: string;
  selections: DailyPickSelection[];
  combined_odds: number;
  stake: number;
  potential_win: number;
  confidence?: number;
  result: "pending" | "won" | "lost" | "partial";
  pnl?: number;
  placed?: boolean;
}

export interface DailyPickResponse {
  date: string;
  best_bet: DailyPickTicket;
  alternative: DailyPickTicket;
}

export interface RecentPicksResponse {
  picks: DailyPickResponse[];
  this_week_pnl: number;
  days_profitable: number;
  total_days: number;
}

export interface TrackRecordStats {
  total_picks: number;
  wins: number;
  win_rate: number;
  total_pnl: number;
  total_staked: number;
  roi: number;
}

export interface TrackRecordResponse {
  best_bet: TrackRecordStats;
  alternative: TrackRecordStats;
  daily_history: DailyPickResponse[];
}
