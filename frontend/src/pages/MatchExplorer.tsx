import { useState, useEffect, useCallback, useRef } from "react";
import { Link } from "react-router-dom";
import MatchCard from "../components/MatchCard";
import MatchCardSkeleton from "../components/MatchCardSkeleton";
import { fetchMatches, triggerResultsChecker, getJobStatus } from "../services/api";
import { useScraper } from "../contexts/ScraperContext";
import type { Match } from "../types";

type SportFilter = "all" | "football" | "tennis";
type StatusFilter = "all" | "upcoming" | "completed";

const SPORT_ICONS: Record<SportFilter, string> = {
  all: "All Sports",
  football: "Football",
  tennis: "Tennis",
};

const STATUS_LABELS: Record<StatusFilter, string> = {
  all: "All",
  upcoming: "Upcoming",
  completed: "Completed",
};

function MatchExplorer() {
  const { scraperState, startScraper } = useScraper();
  const [matches, setMatches] = useState<Match[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [sportFilter, setSportFilter] = useState<SportFilter>("all");
  const [statusFilter, setStatusFilter] = useState<StatusFilter>("all");

  // Results checker state
  const [checkerState, setCheckerState] = useState({
    isRunning: false,
    progress: 0,
    message: "",
    jobId: null as string | null,
  });
  const checkerPollInterval = useRef<number | null>(null);

  const loadMatches = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const data = await fetchMatches(sportFilter, statusFilter);
      setMatches(data);
    } catch (err) {
      setError("Failed to load matches. Make sure the backend server is running.");
      console.error("Error loading matches:", err);
    } finally {
      setLoading(false);
    }
  }, [sportFilter, statusFilter]);

  useEffect(() => {
    loadMatches();
  }, [loadMatches]);

  // Results checker polling
  useEffect(() => {
    if (checkerState.jobId && checkerState.isRunning) {
      checkerPollInterval.current = window.setInterval(async () => {
        try {
          const status = await getJobStatus(checkerState.jobId!);
          setCheckerState((prev) => ({
            ...prev,
            progress: status.progress,
            message: status.message,
          }));

          if (status.status === "completed" || status.status === "failed") {
            if (checkerPollInterval.current) {
              clearInterval(checkerPollInterval.current);
            }
            setCheckerState({
              isRunning: false,
              progress: 0,
              message: "",
              jobId: null,
            });
            if (status.status === "completed") {
              loadMatches();
            }
          }
        } catch (err) {
          console.error("Failed to poll checker status:", err);
        }
      }, 1000);
    }

    return () => {
      if (checkerPollInterval.current) {
        clearInterval(checkerPollInterval.current);
      }
    };
  }, [checkerState.jobId, checkerState.isRunning, loadMatches]);

  const startChecker = useCallback(async () => {
    if (checkerState.isRunning) return;

    setCheckerState({
      isRunning: true,
      progress: 0,
      message: "Starting...",
      jobId: null,
    });

    try {
      const response = await triggerResultsChecker();
      if (response.job_id) {
        setCheckerState((prev) => ({
          ...prev,
          jobId: response.job_id!,
        }));
      } else {
        setCheckerState({
          isRunning: false,
          progress: 0,
          message: "",
          jobId: null,
        });
        loadMatches();
      }
    } catch (err) {
      setCheckerState({
        isRunning: false,
        progress: 0,
        message: "",
        jobId: null,
      });
      setError("Failed to start results checker.");
      console.error(err);
    }
  }, [checkerState.isRunning, loadMatches]);

  return (
    <div className="container py-4">
      {/* Header */}
      <header className="mb-4">
        <nav aria-label="breadcrumb">
          <ol className="breadcrumb">
            <li className="breadcrumb-item">
              <Link to="/">Home</Link>
            </li>
            <li className="breadcrumb-item active" aria-current="page">
              Match Explorer
            </li>
          </ol>
        </nav>
        <h1 className="display-5">Match Explorer</h1>
        <p className="lead text-muted">
          Browse all available matches and view detailed analysis
        </p>

        {/* Filters */}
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
                {SPORT_ICONS[sport]}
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

          <div className="btn-group">
            <button
              className="btn btn-outline-primary"
              onClick={startScraper}
              disabled={scraperState.isRunning}
              title="Scrape latest odds from bookmakers"
            >
              {scraperState.isRunning ? (
                <>
                  <span className="spinner-border spinner-border-sm me-2" />
                  {scraperState.progress}%
                </>
              ) : (
                "Run Scraper"
              )}
            </button>
            <button
              className="btn btn-outline-success"
              onClick={startChecker}
              disabled={checkerState.isRunning}
              title="Check results for completed matches"
            >
              {checkerState.isRunning ? (
                <>
                  <span className="spinner-border spinner-border-sm me-2" />
                  {checkerState.progress}%
                </>
              ) : (
                "Check Results"
              )}
            </button>
          </div>
        </div>

        {/* Progress bars */}
        {(scraperState.isRunning || checkerState.isRunning) && (
          <div className="mt-3" style={{ maxWidth: "300px" }}>
            {scraperState.isRunning && (
              <div className="mb-2">
                <div className="progress" style={{ height: "8px" }}>
                  <div
                    className="progress-bar progress-bar-striped progress-bar-animated"
                    style={{ width: `${scraperState.progress}%` }}
                  />
                </div>
                <small className="text-muted">{scraperState.message}</small>
              </div>
            )}
            {checkerState.isRunning && (
              <div>
                <div className="progress" style={{ height: "8px" }}>
                  <div
                    className="progress-bar progress-bar-striped progress-bar-animated bg-success"
                    style={{ width: `${checkerState.progress}%` }}
                  />
                </div>
                <small className="text-muted">{checkerState.message}</small>
              </div>
            )}
          </div>
        )}
      </header>

      {/* Error State */}
      {error && (
        <div className="alert alert-danger" role="alert">
          <strong>Error:</strong> {error}
        </div>
      )}

      {/* Loading State */}
      {loading && matches.length === 0 ? (
        <div className="matches-list">
          {[...Array(3)].map((_, i) => (
            <MatchCardSkeleton key={i} />
          ))}
        </div>
      ) : matches.length === 0 ? (
        <div className="alert alert-info" role="alert">
          <h5 className="alert-heading">No matches found</h5>
          <p className="mb-0">
            No matches available with the current filters. Try adjusting the
            sport or status filters, or check back later.
          </p>
        </div>
      ) : (
        <div className="matches-list">
          <div className="d-flex justify-content-between align-items-center mb-3">
            <h4>Available Matches ({matches.length})</h4>
            <small className="text-muted">
              Click &quot;Analyze&quot; to see predictions and recommendations
            </small>
          </div>
          {matches.map((match) => (
            <MatchCard key={match.id} match={match} />
          ))}
        </div>
      )}

      {/* Footer */}
      <footer className="mt-5 pt-4 border-top text-center text-muted">
        <small>
          <strong>Tip:</strong> For the best daily picks based on value analysis,
          check the{" "}
          <Link to="/">home page</Link>.
        </small>
      </footer>
    </div>
  );
}

export default MatchExplorer;
