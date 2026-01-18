import { useState, useEffect } from "react";
import MatchCard from "../components/MatchCard";
import MatchCardSkeleton from "../components/MatchCardSkeleton";
import { fetchMatches } from "../services/api";
import type { Match } from "../types";

function Dashboard() {
  const [matches, setMatches] = useState<Match[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const loadMatches = async () => {
    setLoading(true);
    setError(null);
    try {
      const data = await fetchMatches();
      setMatches(data);
    } catch (err) {
      setError(
        "Failed to load matches. Make sure the backend server is running on http://localhost:8000",
      );
      console.error("Error loading matches:", err);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadMatches();
  }, []);

  return (
    <div className="container py-4">
      <header className="mb-4">
        <h1 className="display-4">Sports Betting Optimizer</h1>
        <p className="lead text-muted">
          Poisson-based predictions with Expected Value analysis for Romanian
          Liga 1
        </p>
        <button
          className="btn btn-outline-primary"
          onClick={loadMatches}
          disabled={loading}
        >
          {loading ? (
            <>
              <span className="spinner-border spinner-border-sm me-2" />
              Loading...
            </>
          ) : (
            <>
              <i className="bi bi-arrow-clockwise me-2"></i>
              Refresh Matches
            </>
          )}
        </button>
      </header>

      {error && (
        <div className="alert alert-danger" role="alert">
          <strong>Error:</strong> {error}
        </div>
      )}

      {loading && matches.length === 0 ? (
        <div className="matches-list">
          {[...Array(3)].map((_, i) => (
            <MatchCardSkeleton key={i} />
          ))}
        </div>
      ) : matches.length === 0 ? (
        <div className="alert alert-info" role="alert">
          No matches available at the moment.
        </div>
      ) : (
        <div className="matches-list">
          <div className="d-flex justify-content-between align-items-center mb-3">
            <h4>Available Matches ({matches.length})</h4>
            <small className="text-muted">
              Click &quot;Analyze&quot; to see predictions and betting
              recommendations
            </small>
          </div>
          {matches.map((match) => (
            <MatchCard key={match.id} match={match} />
          ))}
        </div>
      )}

      <footer className="mt-5 pt-4 border-top text-center text-muted">
        <small>
          <strong>Disclaimer:</strong> This tool is for educational purposes
          only. Betting involves risk. Always bet responsibly.
        </small>
      </footer>
    </div>
  );
}

export default Dashboard;
