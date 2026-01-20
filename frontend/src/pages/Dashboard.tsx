import { useState, useEffect, useCallback } from "react";
import MatchCard from "../components/MatchCard";
import MatchCardSkeleton from "../components/MatchCardSkeleton";
import { fetchMatches } from "../services/api";
import type { Match } from "../types";

type SportFilter = "all" | "football" | "tennis";
type StatusFilter = "all" | "upcoming" | "completed";

const SPORT_ICONS: Record<SportFilter, string> = {
  all: "🏆",
  football: "⚽",
  tennis: "🎾",
};

const STATUS_LABELS: Record<StatusFilter, string> = {
  all: "All",
  upcoming: "Upcoming",
  completed: "Completed",
};

function Dashboard() {
  const [matches, setMatches] = useState<Match[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [sportFilter, setSportFilter] = useState<SportFilter>("all");
  const [statusFilter, setStatusFilter] = useState<StatusFilter>("all");

  const loadMatches = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const data = await fetchMatches(sportFilter, statusFilter);
      setMatches(data);
    } catch (err) {
      setError(
        "Failed to load matches. Make sure the backend server is running.",
      );
      console.error("Error loading matches:", err);
    } finally {
      setLoading(false);
    }
  }, [sportFilter, statusFilter]);

  useEffect(() => {
    loadMatches();
  }, [loadMatches]);

  return (
    <div className="container py-4">
      <header className="mb-4">
        <h1 className="display-4">Sports Betting Optimizer</h1>
        <p className="lead text-muted">
          Statistical predictions with Expected Value analysis for football and
          tennis matches worldwide
        </p>
        <div className="d-flex gap-3 align-items-center flex-wrap">
          {/* Sport Filter */}
          <div className="btn-group" role="group" aria-label="Sport filter">
            {(["all", "football", "tennis"] as SportFilter[]).map((sport) => (
              <button
                key={sport}
                type="button"
                className={`btn ${sportFilter === sport ? "btn-primary" : "btn-outline-primary"}`}
                onClick={() => setSportFilter(sport)}
              >
                {SPORT_ICONS[sport]} {sport.charAt(0).toUpperCase() + sport.slice(1)}
              </button>
            ))}
          </div>
          {/* Status Filter */}
          <div className="btn-group" role="group" aria-label="Status filter">
            {(["all", "upcoming", "completed"] as StatusFilter[]).map((status) => (
              <button
                key={status}
                type="button"
                className={`btn ${statusFilter === status ? "btn-secondary" : "btn-outline-secondary"}`}
                onClick={() => setStatusFilter(status)}
              >
                {STATUS_LABELS[status]}
              </button>
            ))}
          </div>
          <button
            className="btn btn-outline-secondary"
            onClick={loadMatches}
            disabled={loading}
          >
            {loading ? (
              <>
                <span className="spinner-border spinner-border-sm me-2" />
                Loading...
              </>
            ) : (
              "Refresh"
            )}
          </button>
        </div>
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
