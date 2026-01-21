import { useState, useEffect, useCallback, useRef } from "react";
import { Link } from "react-router-dom";
import MatchCard from "../components/MatchCard";
import MatchCardSkeleton from "../components/MatchCardSkeleton";
import { fetchMatches, triggerResultsChecker, getJobStatus } from "../services/api";
import { useScraper } from "../contexts/ScraperContext";
import type { Match } from "../types";

type SportFilter = "all" | "football" | "tennis";
type StatusFilter = "all" | "upcoming" | "live" | "completed" | "canceled" | "postponed";
type SortOption = "kickoff_asc" | "kickoff_desc" | "league" | "home_team";

const SPORT_ICONS: Record<SportFilter, string> = {
  all: "All Sports",
  football: "Football",
  tennis: "Tennis",
};

const STATUS_LABELS: Record<StatusFilter, string> = {
  all: "All",
  upcoming: "🕐 Upcoming",
  live: "🔴 Live",
  completed: "✓ Completed",
  canceled: "✗ Canceled",
  postponed: "⏸ Postponed",
};

const SORT_OPTIONS: Record<SortOption, string> = {
  kickoff_asc: "Kickoff (earliest)",
  kickoff_desc: "Kickoff (latest)",
  league: "League",
  home_team: "Team A-Z",
};

function MatchExplorer() {
  const { scraperState, startScraper } = useScraper();
  const [matches, setMatches] = useState<Match[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [sportFilter, setSportFilter] = useState<SportFilter>("all");
  const [statusFilter, setStatusFilter] = useState<StatusFilter>("all");
  const [searchQuery, setSearchQuery] = useState("");
  const [sortBy, setSortBy] = useState<SortOption>("kickoff_asc");

  // Results checker state
  const [checkerState, setCheckerState] = useState({
    isRunning: false,
    progress: 0,
    message: "",
    jobId: null as string | null,
  });
  const checkerPollInterval = useRef<number | null>(null);

  // Helper to determine match status from kickoff time
  const getMatchStatusFromKickoff = (kickoff: string): StatusFilter => {
    try {
      let kickoffStr = kickoff;
      if (kickoffStr.endsWith("Z")) kickoffStr = kickoffStr.slice(0, -1);
      const kickoffTime = new Date(kickoffStr);
      const now = new Date();
      const timeDiff = now.getTime() - kickoffTime.getTime();
      const hoursPassed = timeDiff / (1000 * 60 * 60);

      if (timeDiff < 0) return "upcoming";
      if (hoursPassed < 3) return "live";
      return "completed";
    } catch {
      return "upcoming";
    }
  };

  const loadMatches = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      // For live/canceled/postponed, fetch all and filter client-side
      const backendFilter = ["all", "live", "canceled", "postponed"].includes(statusFilter)
        ? "all"
        : statusFilter;

      let data = await fetchMatches(sportFilter, backendFilter);

      // Client-side filtering for statuses not handled by backend
      if (statusFilter === "live") {
        data = data.filter(m => getMatchStatusFromKickoff(m.kickoff) === "live");
      } else if (statusFilter === "canceled") {
        data = data.filter(m => m.status === "canceled");
      } else if (statusFilter === "postponed") {
        data = data.filter(m => m.status === "postponed");
      }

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
          {/* Search */}
          <input
            type="text"
            className="form-control"
            placeholder="Search team or player..."
            value={searchQuery}
            onChange={(e) => setSearchQuery(e.target.value)}
            style={{ maxWidth: "220px" }}
          />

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
            {(["all", "upcoming", "live", "completed", "canceled", "postponed"] as StatusFilter[]).map((status) => (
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

          {/* Sort */}
          <select
            className="form-select"
            value={sortBy}
            onChange={(e) => setSortBy(e.target.value as SortOption)}
            style={{ maxWidth: "180px" }}
          >
            {(Object.keys(SORT_OPTIONS) as SortOption[]).map((option) => (
              <option key={option} value={option}>
                {SORT_OPTIONS[option]}
              </option>
            ))}
          </select>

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
        (() => {
          // Filter by search query
          let filteredMatches = searchQuery.trim()
            ? matches.filter((match) => {
                const query = searchQuery.toLowerCase();
                return (
                  match.home_team.toLowerCase().includes(query) ||
                  match.away_team.toLowerCase().includes(query)
                );
              })
            : [...matches];

          // Sort matches
          filteredMatches.sort((a, b) => {
            const parseKickoff = (k: string) => {
              try {
                return new Date(k.endsWith("Z") ? k.slice(0, -1) : k).getTime();
              } catch {
                return 0;
              }
            };

            switch (sortBy) {
              case "kickoff_asc":
                return parseKickoff(a.kickoff) - parseKickoff(b.kickoff);
              case "kickoff_desc":
                return parseKickoff(b.kickoff) - parseKickoff(a.kickoff);
              case "league":
                return (a.league || "").localeCompare(b.league || "");
              case "home_team":
                return a.home_team.localeCompare(b.home_team);
              default:
                return 0;
            }
          });

          return (
            <div className="matches-list">
              <div className="d-flex justify-content-between align-items-center mb-3">
                <h4>
                  {searchQuery.trim()
                    ? `Matches for "${searchQuery}" (${filteredMatches.length})`
                    : `Available Matches (${matches.length})`}
                </h4>
                <small className="text-muted">
                  Click &quot;Analyze&quot; to see predictions and recommendations
                </small>
              </div>
              {filteredMatches.length === 0 ? (
                <div className="alert alert-warning">
                  No matches found for &quot;{searchQuery}&quot;. Try a different search term.
                </div>
              ) : (
                filteredMatches.map((match) => (
                  <MatchCard key={match.id} match={match} />
                ))
              )}
            </div>
          );
        })()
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
