import React, { useState, useEffect } from "react";
import { useNavigate } from "react-router-dom";
import ValueBadge from "./ValueBadge";
import { analyzeMatch } from "../services/api";
import type { Match, AnalysisResult, RecommendationAdvice } from "../types";

interface MatchCardProps {
  match: Match;
}

const SPORT_ICONS: Record<string, string> = {
  football: "⚽",
  tennis: "🎾",
};

// Cache analysis results in localStorage
const ANALYSIS_CACHE_KEY = "match_analysis_cache";

function getAnalysisFromCache(matchId: number): AnalysisResult | null {
  try {
    const cache = JSON.parse(localStorage.getItem(ANALYSIS_CACHE_KEY) || "{}");
    const cached = cache[matchId];
    if (cached && cached.expiresAt > Date.now()) {
      return cached.data;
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
  const navigate = useNavigate();
  const [analysis, setAnalysis] = useState<AnalysisResult | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [showAnalysis, setShowAnalysis] = useState(false);

  const sportIcon = SPORT_ICONS[match.sport || "football"] || "🏆";

  // Load cached analysis on mount
  useEffect(() => {
    const cached = getAnalysisFromCache(match.id);
    if (cached) {
      setAnalysis(cached);
    }
  }, [match.id]);

  const handleAnalyze = async (e: React.MouseEvent) => {
    e.stopPropagation();

    // If showing analysis, hide it
    if (showAnalysis) {
      setShowAnalysis(false);
      return;
    }

    // Always fetch fresh analysis (to get latest result for completed matches)
    setLoading(true);
    setError(null);
    try {
      const result = await analyzeMatch(match.id);
      setAnalysis(result);
      setShowAnalysis(true);
      // Save to cache for future use
      saveAnalysisToCache(match.id, result);
    } catch (err) {
      setError("Failed to analyze match. Please try again.");
      console.error(err);
    } finally {
      setLoading(false);
    }
  };

  const formatKickoff = (kickoffStr: string): string => {
    try {
      const date = new Date(kickoffStr);
      return date.toLocaleString("en-US", {
        month: "short",
        day: "numeric",
        hour: "2-digit",
        minute: "2-digit",
      });
    } catch {
      return kickoffStr;
    }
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

  const handleCardClick = () => {
    navigate(`/match/${match.id}`);
  };

  return (
    <div
      className="card mb-3 shadow-sm"
      style={{ cursor: "pointer" }}
      onClick={handleCardClick}
    >
      <div className="card-body">
        <article aria-label={`Match: ${match.home_team} vs ${match.away_team}`}>
          <header className="row align-items-center">
            <div className="col-md-5">
              <h5 className="card-title mb-1">{match.home_team}</h5>
              <small className="text-muted">vs</small>
              <h5 className="card-title mt-1">{match.away_team}</h5>
              <small className="text-muted">
                <time dateTime={match.kickoff}>
                  {formatKickoff(match.kickoff)}
                </time>{" "}
                • {sportIcon} {match.league}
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
                {match.sport !== "tennis" && (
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
              <button
                className={`btn btn-sm ${analysis ? "btn-outline-primary" : "btn-primary"}`}
                onClick={handleAnalyze}
                disabled={loading}
                aria-label={`Analyze match between ${match.home_team} and ${match.away_team}`}
              >
                {loading ? (
                  <>
                    <span
                      className="spinner-border spinner-border-sm me-2"
                      role="status"
                      aria-hidden="true"
                    />
                    <span className="visually-hidden">Analyzing...</span>
                    Analyzing...
                  </>
                ) : analysis ? (
                  showAnalysis ? "Hide" : "Details"
                ) : (
                  "Analyze"
                )}
              </button>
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
