import axios from "axios";
import type {
  Match,
  AnalysisResult,
  MatchesResponse,
  MatchResearch,
  ValueBetsResponse,
  TicketResultsResponse,
  DailyPickResponse,
  RecentPicksResponse,
  TrackRecordResponse,
} from "../types";

const API_BASE_URL =
  import.meta.env.VITE_API_BASE_URL || "http://localhost:8000/api";
const API_TIMEOUT = Number(import.meta.env.VITE_API_TIMEOUT) || 30000;
// Longer timeout for analysis requests (model predictions take longer)
const ANALYSIS_TIMEOUT = 60000;

type TokenGetter = () => Promise<string | null>;
let getToken: TokenGetter | null = null;

export const setTokenGetter = (getter: TokenGetter): void => {
  getToken = getter;
};

const api = axios.create({
  baseURL: API_BASE_URL,
  timeout: API_TIMEOUT,
  headers: {
    "Content-Type": "application/json",
  },
});

// Add request interceptor to include auth token
api.interceptors.request.use(
  async (config) => {
    if (getToken) {
      const token = await getToken();
      if (token) {
        config.headers.Authorization = `Bearer ${token}`;
      }
    }
    return config;
  },
  (error) => Promise.reject(error),
);

// Add response interceptor for error handling
api.interceptors.response.use(
  (response) => response,
  (error) => {
    if (error.response) {
      console.error("API Error:", error.response.status, error.response.data);
    } else if (error.request) {
      console.error("Network Error:", error.message);
    }
    return Promise.reject(error);
  },
);

export const fetchMatches = async (sport?: string, status?: string): Promise<Match[]> => {
  const params = new URLSearchParams();
  if (sport && sport !== "all") params.append("sport", sport);
  if (status && status !== "all") params.append("status", status);
  const queryString = params.toString() ? `?${params.toString()}` : "";
  const response = await api.get<MatchesResponse>(`/matches${queryString}`);
  return response.data.matches;
};

export const fetchMatch = async (matchId: number): Promise<Match> => {
  const response = await api.get<Match>(`/matches/${matchId}`);
  return response.data;
};

export const analyzeMatch = async (
  matchId: number,
): Promise<AnalysisResult> => {
  const response = await api.post<AnalysisResult>(
    `/analyze/${matchId}`,
    null,
    { timeout: ANALYSIS_TIMEOUT }
  );
  return response.data;
};

export const fetchMatchResearch = async (
  matchId: number
): Promise<MatchResearch> => {
  const response = await api.get<MatchResearch>(`/matches/${matchId}/research`);
  return response.data;
};

export const fetchValueBets = async (sport?: string): Promise<ValueBetsResponse> => {
  const params = sport && sport !== "all" ? `?sport=${sport}` : "";
  const response = await api.get<ValueBetsResponse>(`/matches/value${params}`);
  return response.data;
};

export const fetchTicketResults = async (): Promise<TicketResultsResponse> => {
  const response = await api.get<TicketResultsResponse>("/tickets/results");
  return response.data;
};

export interface RecommendationResult {
  id: number;
  date: string | null;
  home_team: string;
  away_team: string;
  league: string;
  kickoff: string | null;
  best_bet: string;
  odds: number | null;
  edge_percent: number | null;
  stake_ron: number | null;
  home_score: number | null;
  away_score: number | null;
  outcome: string | null;
  profit_ron: number | null;
}

export interface RecommendationsResponse {
  recommendations: RecommendationResult[];
  summary: {
    total_profit_ron: number;
    won: number;
    lost: number;
    total: number;
    win_rate: number;
  };
}

export const fetchRecommendations = async (
  status?: "upcoming" | "completed" | "pending" | "settled"
): Promise<RecommendationsResponse> => {
  const params = status ? `?status=${status}` : "";
  const response = await api.get<RecommendationsResponse>(`/recommendations${params}`);
  return response.data;
};

export interface JobStatusResponse {
  job_id: string;
  status: "pending" | "running" | "completed" | "failed";
  progress: number;
  message: string;
  result?: Record<string, unknown>;
  error?: string;
}

export const triggerScraper = async (): Promise<{ status: string; job_id?: string }> => {
  const response = await api.post<{ status: string; job_id?: string }>("/jobs/value-bets/trigger?async_mode=true");
  return response.data;
};

export const triggerResultsChecker = async (): Promise<{ status: string; job_id?: string }> => {
  const response = await api.post<{ status: string; job_id?: string }>("/jobs/results-checker/trigger?async_mode=true");
  return response.data;
};

export const triggerMatchRefresh = async (): Promise<{ status: string; result?: { football_matches: number; tennis_matches: number } }> => {
  const response = await api.post<{ status: string; result?: { football_matches: number; tennis_matches: number } }>("/jobs/match-refresh/trigger");
  return response.data;
};

export const getJobStatus = async (jobId: string): Promise<JobStatusResponse> => {
  const response = await api.get<JobStatusResponse>(`/jobs/${jobId}/status`);
  return response.data;
};

// Daily Picks API functions
export const fetchTodaysPicks = async (): Promise<DailyPickResponse | null> => {
  try {
    const response = await api.get<DailyPickResponse>("/daily-picks/today");
    return response.data;
  } catch (error) {
    // Return null if no picks for today (404)
    if (axios.isAxiosError(error) && error.response?.status === 404) {
      return null;
    }
    throw error;
  }
};

export const fetchRecentPicks = async (limit = 7): Promise<RecentPicksResponse> => {
  const response = await api.get<RecentPicksResponse>(`/daily-picks/recent?limit=${limit}`);
  return response.data;
};

export const fetchTrackRecord = async (): Promise<TrackRecordResponse> => {
  const response = await api.get<TrackRecordResponse>("/track-record");
  return response.data;
};

export interface MarkPlacedResponse {
  date: string;
  ticket_type: string;
  placed: boolean;
  best_bet_placed: boolean;
  alt_placed: boolean;
}

export const markPickAsPlaced = async (
  date: string,
  ticketType: "best_bet" | "alt",
  placed: boolean = true
): Promise<MarkPlacedResponse> => {
  const response = await api.patch<MarkPlacedResponse>(
    `/daily-picks/${date}/placed?ticket_type=${ticketType}&placed=${placed}`
  );
  return response.data;
};

export default api;
