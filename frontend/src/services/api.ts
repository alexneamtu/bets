import axios from "axios";
import type { Match, AnalysisResult, MatchesResponse } from "../types";

const API_BASE_URL =
  import.meta.env.VITE_API_BASE_URL || "http://localhost:8000";
const API_TIMEOUT = Number(import.meta.env.VITE_API_TIMEOUT) || 10000;

const api = axios.create({
  baseURL: API_BASE_URL,
  timeout: API_TIMEOUT,
  headers: {
    "Content-Type": "application/json",
  },
});

// Add request interceptor for error handling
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

export const fetchMatches = async (): Promise<Match[]> => {
  const response = await api.get<MatchesResponse>("/api/matches");
  return response.data.matches;
};

export const analyzeMatch = async (
  matchId: number,
): Promise<AnalysisResult> => {
  const response = await api.post<AnalysisResult>(`/api/analyze/${matchId}`);
  return response.data;
};

export default api;
