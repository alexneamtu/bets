import { useEffect, useState } from "react";
import { useParams, useNavigate } from "react-router-dom";
import { fetchMatchResearch, fetchMatch, analyzeMatch } from "../services/api";
import { formatDateDisplay } from "../utils/dateUtils";
import type { Match, MatchResearch as MatchResearchType, AnalysisResult } from "../types";

function MatchResearchPage() {
  const { matchId } = useParams<{ matchId: string }>();
  const navigate = useNavigate();

  const [match, setMatch] = useState<Match | null>(null);
  const [research, setResearch] = useState<MatchResearchType | null>(null);
  const [analysis, setAnalysis] = useState<AnalysisResult | null>(null);
  const [loading, setLoading] = useState(true);
  const [analyzing, setAnalyzing] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    const loadData = async () => {
      if (!matchId) return;

      setLoading(true);
      setError(null);

      try {
        const id = parseInt(matchId, 10);

        // Fetch match, research, and analysis in parallel
        const [matchResult, researchResult, analysisResult] = await Promise.allSettled([
          fetchMatch(id),
          fetchMatchResearch(id),
          analyzeMatch(id),
        ]);

        if (matchResult.status === "rejected") {
          setError("Match not found");
          setLoading(false);
          return;
        }

        setMatch(matchResult.value);
        setLoading(false);

        if (researchResult.status === "fulfilled") {
          setResearch(researchResult.value);
        }
        if (analysisResult.status === "fulfilled") {
          setAnalysis(analysisResult.value);
        }
      } catch (err) {
        setError("Failed to load match data");
        console.error(err);
        setLoading(false);
      }
    };

    loadData();
  }, [matchId]);

  const handleAnalyze = async () => {
    if (!matchId || analyzing) return;

    setAnalyzing(true);
    try {
      const result = await analyzeMatch(parseInt(matchId, 10));
      setAnalysis(result);
    } catch (err) {
      console.error("Failed to analyze:", err);
    } finally {
      setAnalyzing(false);
    }
  };

  const getSentimentIcon = (sentiment: string) => {
    switch (sentiment) {
      case "negative":
        return "🔴";
      case "positive":
        return "🟢";
      default:
        return "⚪";
    }
  };

  if (loading) {
    return (
      <div className="container mt-4">
        <div className="text-center">
          <div className="spinner-border" role="status">
            <span className="visually-hidden">Loading...</span>
          </div>
          <p className="mt-2">Loading research data...</p>
        </div>
      </div>
    );
  }

  if (error || !match) {
    return (
      <div className="container mt-4">
        <div className="alert alert-danger">{error || "Failed to load data"}</div>
        <button className="btn btn-secondary" onClick={() => navigate("/")}>
          ← Back to Dashboard
        </button>
      </div>
    );
  }

  return (
    <div className="container mt-4">
      <button className="btn btn-outline-secondary mb-3" onClick={() => navigate("/")}>
        ← Back to Dashboard
      </button>

      <div className="card mb-4">
        <div className="card-body text-center">
          <h2>
            {match.home_team} vs {match.away_team}
            <a
              href={`https://www.sofascore.com/match/${match.id}`}
              target="_blank"
              rel="noopener noreferrer"
              className="ms-2 text-info"
              title="Live score on SofaScore"
              style={{ fontSize: "0.6em", verticalAlign: "middle" }}
            >
              <svg xmlns="http://www.w3.org/2000/svg" width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
                <circle cx="12" cy="12" r="10"/>
                <polyline points="12 6 12 12 16 14"/>
              </svg>
            </a>
          </h2>
          <p className="text-muted">{formatDateDisplay(match.kickoff)} | {match.league}</p>

          {/* Show Final Result if available */}
          {analysis?.result && (
            <div className="mt-3">
              <div className="badge bg-dark fs-3 px-4 py-2">
                {analysis.result.home_score} - {analysis.result.away_score}
              </div>
              <p className="text-success mt-2 mb-0">
                <strong>Final Result</strong>
              </p>
            </div>
          )}

          {/* Analyze Button */}
          <div className="mt-3">
            <button
              className="btn btn-primary btn-lg"
              onClick={handleAnalyze}
              disabled={analyzing}
            >
              {analyzing ? (
                <>
                  <span className="spinner-border spinner-border-sm me-2" />
                  Analyzing...
                </>
              ) : analysis ? (
                "Re-analyze"
              ) : (
                "Analyze Match"
              )}
            </button>
          </div>
        </div>
      </div>

      <div className="row mb-4">
        <div className="col-md-6">
          <div className="card h-100">
            <div className="card-header">Your Prediction</div>
            <div className="card-body">
              {analysis ? (
                <>
                  <p>{match.sport === "tennis" ? "Player 1" : "Home"}: {(analysis.prediction.probabilities.home_win * 100).toFixed(0)}%</p>
                  {match.sport !== "tennis" && (
                    <p>Draw: {(analysis.prediction.probabilities.draw * 100).toFixed(0)}%</p>
                  )}
                  <p>{match.sport === "tennis" ? "Player 2" : "Away"}: {(analysis.prediction.probabilities.away_win * 100).toFixed(0)}%</p>
                  {match.sport !== "tennis" && (
                    <p className="mb-0">
                      <strong>xG: {analysis.prediction.expected_score}</strong>
                    </p>
                  )}
                </>
              ) : (
                <p>Loading analysis...</p>
              )}
            </div>
          </div>
        </div>
        <div className="col-md-6">
          <div className="card h-100">
            <div className="card-header">Bookmaker Odds</div>
            <div className="card-body">
              <p>{match.sport === "tennis" ? "Player 1" : "1"}: {match.odds["1"]}</p>
              {match.sport !== "tennis" && <p>X: {match.odds["X"]}</p>}
              <p>{match.sport === "tennis" ? "Player 2" : "2"}: {match.odds["2"]}</p>
              {analysis && analysis.recommendation.ev > 0 && (
                <p className="text-success mb-0">
                  <strong>Value: +{analysis.recommendation.edge_percentage.toFixed(1)}% {analysis.recommendation.outcome}</strong>
                </p>
              )}
              {/* Show bet outcome if result is available */}
              {analysis?.result && analysis.recommendation.ev > 0 && (() => {
                const homeWon = analysis.result.home_score > analysis.result.away_score;
                const awayWon = analysis.result.away_score > analysis.result.home_score;
                const draw = analysis.result.home_score === analysis.result.away_score;
                const recommendedOutcome = analysis.recommendation.outcome;

                let betWon = false;
                if (recommendedOutcome === "Home Win" && homeWon) betWon = true;
                if (recommendedOutcome === "Away Win" && awayWon) betWon = true;
                if (recommendedOutcome === "Draw" && draw) betWon = true;
                if (recommendedOutcome === "Player 1" && homeWon) betWon = true;
                if (recommendedOutcome === "Player 2" && awayWon) betWon = true;

                return (
                  <div className={`mt-2 p-2 rounded ${betWon ? "bg-success" : "bg-danger"} text-white`}>
                    <strong>{betWon ? "✓ BET WON" : "✗ BET LOST"}</strong>
                  </div>
                );
              })()}
            </div>
          </div>
        </div>
      </div>

      {research ? (
        <>
          <div className="card mb-4">
            <div className="card-header">News &amp; Team State</div>
            <div className="card-body">
              {research.news_items.length > 0 ? (
                <ul className="list-unstyled mb-0">
                  {research.news_items.map((item, idx) => (
                    <li key={idx} className="mb-2">
                      {getSentimentIcon(item.sentiment)} {item.headline}
                      <span className="text-muted ms-2">- {item.source}</span>
                    </li>
                  ))}
                </ul>
              ) : (
                <p className="text-muted mb-0">No recent news found</p>
              )}
            </div>
          </div>

          <div className="card mb-4">
            <div className="card-header">Tipster Predictions</div>
            <div className="card-body">
              {research.tipster_predictions.length > 0 ? (
                <>
                  <ul className="list-unstyled">
                    {research.tipster_predictions.map((tip, idx) => (
                      <li key={idx} className="mb-2">
                        <strong>{tip.source}:</strong> {tip.prediction}
                        {tip.reasoning && <span className="text-muted"> - &quot;{tip.reasoning}&quot;</span>}
                      </li>
                    ))}
                  </ul>
                  <p className="mb-0">
                    <strong>{research.consensus}</strong>
                  </p>
                </>
              ) : (
                <p className="text-muted mb-0">No predictions found</p>
              )}
            </div>
          </div>

          <div className="card mb-4">
            <div className="card-header">Key Factors</div>
            <div className="card-body">
              {research.key_factors.length > 0 ? (
                <ul className="mb-0">
                  {research.key_factors.map((factor, idx) => (
                    <li key={idx}>{factor}</li>
                  ))}
                </ul>
              ) : (
                <p className="text-muted mb-0">No key factors identified</p>
              )}
            </div>
          </div>

          {research.cached && (
            <p className="text-muted text-center">
              <small>Data cached at {formatDateDisplay(research.fetched_at)}</small>
            </p>
          )}
        </>
      ) : (
        <div className="alert alert-info">
          Loading research data... (This may take a moment)
        </div>
      )}
    </div>
  );
}

export default MatchResearchPage;
