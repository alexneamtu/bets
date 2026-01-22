import React, { useState, useEffect, useRef } from "react";
import { Link } from "react-router-dom";
import ValueBadge from "./ValueBadge";
import { analyzeMatch } from "../services/api";
import { analysisQueue } from "../utils/fetchQueue";
import { formatDateDisplay, formatDateFull, parseKickoff, type MatchStatus } from "../utils/dateUtils";
import { SPORT_ICONS } from "../constants";
import type { Match, AnalysisResult, RecommendationAdvice } from "../types";

interface MatchCardProps {
  match: Match;
}

const STATUS_CONFIG: Record<MatchStatus, { icon: string; label: string; badgeClass: string }> = {
  upcoming: { icon: "🕐", label: "Upcoming", badgeClass: "bg-primary" },
  live: { icon: "🔴", label: "Live", badgeClass: "bg-danger" },
  completed: { icon: "⚫", label: "Completed", badgeClass: "bg-secondary" },
  canceled: { icon: "✗", label: "Canceled", badgeClass: "bg-dark" },
  postponed: { icon: "⏸", label: "Postponed", badgeClass: "bg-warning text-dark" },
};

// Estimated maximum match duration by sport (in hours)
// Football: ~2 hours (90 min + halftime + stoppage + possible extra time)
// Tennis: ~5 hours (Grand Slam matches can go 5+ hours)
const MATCH_DURATION_HOURS: Record<string, number> = {
  football: 3,
  tennis: 5,
};

// Cache analysis results in localStorage
const ANALYSIS_CACHE_KEY = "match_analysis_cache";
const CACHE_MAX_ENTRIES = 100;

function cleanupExpiredCache(): void {
  try {
    const cache = JSON.parse(localStorage.getItem(ANALYSIS_CACHE_KEY) || "{}");
    const now = Date.now();
    let changed = false;

    // Remove expired entries
    for (const key of Object.keys(cache)) {
      if (cache[key].expiresAt <= now) {
        delete cache[key];
        changed = true;
      }
    }

    // If still too many entries, remove oldest
    const entries = Object.entries(cache);
    if (entries.length > CACHE_MAX_ENTRIES) {
      entries.sort((a, b) => (a[1] as { expiresAt: number }).expiresAt - (b[1] as { expiresAt: number }).expiresAt);
      const toRemove = entries.slice(0, entries.length - CACHE_MAX_ENTRIES);
      for (const [key] of toRemove) {
        delete cache[key];
      }
      changed = true;
    }

    if (changed) {
      localStorage.setItem(ANALYSIS_CACHE_KEY, JSON.stringify(cache));
    }
  } catch {
    // Ignore cache errors
  }
}

function getAnalysisFromCache(matchId: number): AnalysisResult | null {
  try {
    const cache = JSON.parse(localStorage.getItem(ANALYSIS_CACHE_KEY) || "{}");
    const cached = cache[matchId];
    if (cached && cached.expiresAt > Date.now()) {
      return cached.data;
    }
    // Cleanup expired entries periodically (1 in 10 cache reads)
    if (Math.random() < 0.1) {
      cleanupExpiredCache();
    }
  } catch {
    // Ignore cache errors
  }
  return null;
}

function saveAnalysisToCache(matchId: number, data: AnalysisResult): void {
  try {
    const cache = JSON.parse(localStorage.getItem(ANALYSIS_CACHE_KEY) || "{}");
    // Cache for 1 hour
    cache[matchId] = { data, expiresAt: Date.now() + 60 * 60 * 1000 };
    localStorage.setItem(ANALYSIS_CACHE_KEY, JSON.stringify(cache));
  } catch {
    // Ignore cache errors
  }
}

function MatchCard({ match }: MatchCardProps) {
  const [analysis, setAnalysis] = useState<AnalysisResult | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [showAnalysis, setShowAnalysis] = useState(false);

  const sportIcon = SPORT_ICONS[match.sport || "football"] || "🏆";

  // Determine match status
  const getMatchStatus = (analysisResult?: AnalysisResult | null): MatchStatus => {
    // Check if match has explicit status from data source
    if (match.status === "canceled") return "canceled";
    if (match.status === "postponed") return "postponed";
    if (match.status === "live") return "live";
    if (match.status === "completed") return "completed";

    // Check analysis result status for canceled/postponed
    const resultStatus = analysisResult?.result?.status?.toLowerCase();
    if (resultStatus?.includes("cancel") || resultStatus?.includes("abandon")) return "canceled";
    if (resultStatus?.includes("postpon") || resultStatus?.includes("delay")) return "postponed";

    // Fallback: determine from kickoff time
    try {
      const kickoffTime = parseKickoff(match.kickoff);
      const now = new Date();
      const timeDiff = now.getTime() - kickoffTime.getTime();
      const hoursPassed = timeDiff / (1000 * 60 * 60);

      if (timeDiff < 0) return "upcoming"; // Hasn't started

      // Use sport-specific match duration (default 3 hours for unknown sports)
      const maxDuration = MATCH_DURATION_HOURS[match.sport || "football"] || 3;
      if (hoursPassed < maxDuration) return "live";
      return "completed";
    } catch {
      return "upcoming";
    }
  };

  // Note: matchStatus is computed after analysis is loaded
  const matchStatus = getMatchStatus(analysis);
  const isCompleted = matchStatus === "completed";
  const isCanceledOrPostponed = matchStatus === "canceled" || matchStatus === "postponed";
  const statusConfig = STATUS_CONFIG[matchStatus];

  // Track if component is mounted to avoid state updates after unmount
  const mountedRef = useRef(true);

  useEffect(() => {
    return () => {
      mountedRef.current = false;
      // Cancel any pending queued request for this match
      analysisQueue.cancel(`analysis-${match.id}`);
    };
  }, [match.id]);

  // Load cached analysis on mount, auto-fetch for completed matches
  useEffect(() => {
    const cached = getAnalysisFromCache(match.id);

    // For completed matches, re-fetch if cache doesn't have result
    if (isCompleted && (!cached || !cached.result)) {
      // Use queue to throttle requests and avoid overwhelming the server
      analysisQueue
        .enqueue(`analysis-${match.id}`, () => analyzeMatch(match.id))
        .then((result) => {
          if (mountedRef.current) {
            setAnalysis(result);
            saveAnalysisToCache(match.id, result);
          }
        })
        .catch(() => {
          // Silently handle auto-fetch failures (timeouts, network errors)
          // Still use cached data if available
          if (mountedRef.current && cached) {
            setAnalysis(cached);
          }
        });
    } else if (cached) {
      setAnalysis(cached);
    }
  }, [match.id, isCompleted]);

  const handleAnalyze = async (e: React.MouseEvent, forceRefresh = false) => {
    e.stopPropagation();

    // If showing analysis and not forcing refresh, just toggle visibility
    if (showAnalysis && !forceRefresh) {
      setShowAnalysis(false);
      return;
    }

    // If we have cached analysis and not forcing refresh, just show it
    if (analysis && !forceRefresh && !showAnalysis) {
      setShowAnalysis(true);
      return;
    }

    // Fetch fresh analysis
    setLoading(true);
    setError(null);
    try {
      const result = await analyzeMatch(match.id);
      setAnalysis(result);
      setShowAnalysis(true);
      saveAnalysisToCache(match.id, result);
    } catch (err) {
      setError("Failed to analyze match. Please try again.");
      console.error(err);
    } finally {
      setLoading(false);
    }
  };

  const handleReanalyze = (e: React.MouseEvent) => {
    handleAnalyze(e, true);
  };

  const getRecommendationClass = (advice: RecommendationAdvice): string => {
    const classes: Record<RecommendationAdvice, string> = {
      BET: "text-success fw-bold",
      CONSIDER: "text-warning fw-bold",
      SKIP: "text-danger",
    };
    return classes[advice] || "";
  };

  const getRecommendationLabel = (advice: RecommendationAdvice): string => {
    const labels: Record<RecommendationAdvice, string> = {
      BET: "Recommended: Place Bet",
      CONSIDER: "Suggested: Consider Betting",
      SKIP: "Not Recommended: Skip",
    };
    return labels[advice] || advice;
  };

  return (
    <div className="card mb-3 shadow-sm">
      <div className="card-body">
        <article aria-label={`Match: ${match.home_team} vs ${match.away_team}`}>
          <header className="row align-items-center">
            <div className="col-md-5">
              <Link
                to={`/match/${match.id}`}
                className="text-decoration-none"
                aria-label={`View details for ${match.home_team} vs ${match.away_team}`}
              >
                <div className="d-flex align-items-center gap-2">
                  <h5 className={`card-title mb-0 text-dark ${isCanceledOrPostponed ? "text-decoration-line-through text-muted" : ""}`}>
                    {match.home_team}
                  </h5>
                  {/* Show score for completed matches */}
                  {analysis?.result && !isCanceledOrPostponed && (
                    <span className="badge bg-dark fs-6">
                      {analysis.result.home_score} - {analysis.result.away_score}
                    </span>
                  )}
                  <h5 className={`card-title mb-0 text-dark ${isCanceledOrPostponed ? "text-decoration-line-through text-muted" : ""}`}>
                    {match.away_team}
                  </h5>
                </div>
              </Link>
              <small className="text-muted">
                <time dateTime={match.kickoff}>
                  {formatDateDisplay(match.kickoff)}
                </time>{" "}
                • {sportIcon} {match.league}
                <span
                  className={`badge ${statusConfig.badgeClass} ms-2`}
                  title={formatDateFull(match.kickoff)}
                  style={{ cursor: "help" }}
                >
                  {statusConfig.icon} {statusConfig.label}
                </span>
                <a
                  href={`https://www.sofascore.com/event/${match.id}`}
                  target="_blank"
                  rel="noopener noreferrer"
                  className="ms-2 text-info"
                  title="Live score on SofaScore"
                  onClick={(e) => e.stopPropagation()}
                >
                  <svg xmlns="http://www.w3.org/2000/svg" width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
                    <circle cx="12" cy="12" r="10"/>
                    <polyline points="12 6 12 12 16 14"/>
                  </svg>
                </a>
              </small>
            </div>

            <div className="col-md-4" aria-label="Match odds">
              <div className="d-flex justify-content-around align-items-center">
                <div className="text-center">
                  <small className="text-muted d-block">{match.sport === "tennis" ? "Player 1" : "Home Win"}</small>
                  <strong aria-label={`Home win odds: ${match.odds["1"]}`}>
                    {match.odds["1"].toFixed(2)}
                  </strong>
                </div>
                {match.sport !== "tennis" && match.odds.X != null && (
                  <div className="text-center">
                    <small className="text-muted d-block">Draw</small>
                    <strong aria-label={`Draw odds: ${match.odds.X}`}>
                      {match.odds.X.toFixed(2)}
                    </strong>
                  </div>
                )}
                <div className="text-center">
                  <small className="text-muted d-block">{match.sport === "tennis" ? "Player 2" : "Away Win"}</small>
                  <strong aria-label={`Away win odds: ${match.odds["2"]}`}>
                    {match.odds["2"].toFixed(2)}
                  </strong>
                </div>
              </div>
            </div>

            <div className="col-md-3 text-end">
              {/* Show analysis preview if cached but not expanded */}
              {analysis && !showAnalysis && (
                <div className="mb-2">
                  <span className={`badge ${analysis.recommendation.advice === "BET" ? "bg-success" : analysis.recommendation.advice === "CONSIDER" ? "bg-warning text-dark" : "bg-secondary"}`}>
                    {analysis.recommendation.advice} {analysis.recommendation.outcome}
                  </span>
                  <small className="d-block text-muted">
                    Edge: {analysis.recommendation.edge_percentage.toFixed(0)}%
                  </small>
                </div>
              )}
              <div className="btn-group">
                <Link
                  to={`/match/${match.id}`}
                  className="btn btn-sm btn-outline-secondary"
                  aria-label={`View full details for ${match.home_team} vs ${match.away_team}`}
                >
                  View
                </Link>
                <button
                  className={`btn btn-sm ${analysis ? "btn-outline-primary" : "btn-primary"}`}
                  onClick={handleAnalyze}
                  disabled={loading}
                  aria-label={`${showAnalysis ? "Hide" : "Show"} quick analysis for ${match.home_team} vs ${match.away_team}`}
                >
                  {loading ? (
                    <>
                      <span
                        className="spinner-border spinner-border-sm me-2"
                        role="status"
                        aria-hidden="true"
                      />
                      Analyzing...
                    </>
                  ) : analysis ? (
                    showAnalysis ? "Hide" : "Show"
                  ) : (
                    "Analyze"
                  )}
                </button>
                {analysis && (
                  <button
                    className="btn btn-sm btn-outline-secondary"
                    onClick={handleReanalyze}
                    disabled={loading}
                    title="Re-analyze with fresh data"
                  >
                    ↻
                  </button>
                )}
              </div>
            </div>
          </header>

          {error && (
            <div className="alert alert-danger mt-3 mb-0" role="alert">
              {error}
            </div>
          )}

          {showAnalysis && analysis && (
            <section
              className="mt-3 pt-3 border-top"
              aria-label="Match analysis results"
            >
              {/* Show result if available */}
              {analysis.result && (
                <div className="alert alert-info mb-3 py-2">
                  <strong>Final Result: </strong>
                  {match.home_team} {analysis.result.home_score} - {analysis.result.away_score} {match.away_team}
                </div>
              )}
              <div className="row">
                <div className="col-md-6">
                  <h6 className="mb-2">
                    Expected Score
                    <ValueBadge
                      ev={analysis.recommendation.ev}
                      edgePercentage={analysis.recommendation.edge_percentage}
                    />
                  </h6>
                  <p className="mb-2">
                    <strong>{analysis.prediction.expected_score}</strong>
                  </p>
                  <small className="text-muted">
                    Probabilities:{" "}
                    {(analysis.prediction.probabilities.home_win * 100).toFixed(1)}%{" "}
                    {match.sport === "tennis" ? "P1" : "Home"}
                    {match.sport !== "tennis" && (
                      <> / {(analysis.prediction.probabilities.draw * 100).toFixed(1)}% Draw</>
                    )}
                    {" "}/ {(analysis.prediction.probabilities.away_win * 100).toFixed(1)}%{" "}
                    {match.sport === "tennis" ? "P2" : "Away"}
                  </small>
                </div>

                <div className="col-md-6">
                  <h6 className="mb-2">Recommendation</h6>
                  <p
                    className={`mb-2 ${getRecommendationClass(analysis.recommendation.advice)}`}
                    aria-label={getRecommendationLabel(
                      analysis.recommendation.advice,
                    )}
                  >
                    {analysis.recommendation.advice === "BET" && (
                      <span className="me-2" aria-hidden="true">
                        ✓
                      </span>
                    )}
                    {analysis.recommendation.advice === "SKIP" && (
                      <span className="me-2" aria-hidden="true">
                        ✗
                      </span>
                    )}
                    {analysis.recommendation.advice}{" "}
                    {analysis.recommendation.outcome}
                  </p>
                  {analysis.recommendation.ev > 0 && (
                    <div>
                      <small className="text-muted d-block">
                        Edge:{" "}
                        {analysis.recommendation.edge_percentage.toFixed(2)}%
                      </small>
                      <small className="text-muted d-block">
                        Suggested bet:{" "}
                        {analysis.recommendation.recommended_bet.toFixed(0)} RON
                      </small>
                      <small className="text-muted d-block">
                        Confidence: {analysis.recommendation.confidence}
                      </small>
                    </div>
                  )}
                </div>
              </div>
            </section>
          )}
        </article>
      </div>
    </div>
  );
}

export default MatchCard;
