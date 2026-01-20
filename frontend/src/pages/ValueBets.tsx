import { useEffect, useState, useCallback, useRef } from "react";
import { fetchValueBets, fetchMatches, fetchTicketResults, fetchRecommendations, triggerResultsChecker, getJobStatus } from "../services/api";
import type { RecommendationResult, RecommendationsResponse } from "../services/api";
import { useScraper } from "../contexts/ScraperContext";
import ValueBetCard from "../components/ValueBetCard";
import MatchCard from "../components/MatchCard";
import type { ValueBet, Match, TicketRecommendation, TicketResult, TicketStats } from "../types";

type TabType = "value" | "all" | "bets" | "history";
type BetsFilter = "all" | "upcoming" | "completed" | "pending" | "settled";

// Ticket recommendation component with configurable stake
function TicketCard({
  ticket,
  title,
  customStake,
}: {
  ticket: TicketRecommendation;
  title: string;
  customStake?: number;
}) {
  const stake = customStake ?? ticket.stake_ron;
  const potentialWin = stake * ticket.combined_odds;

  return (
    <div className="card border-success mb-4">
      <div className="card-header bg-success text-white">
        <strong>{title}</strong>
        <span className="badge bg-light text-success ms-2">{ticket.description}</span>
      </div>
      <div className="card-body">
        <div className="table-responsive">
          <table className="table table-sm mb-3">
            <thead>
              <tr>
                <th>Match</th>
                <th>Bet</th>
                <th>Odds</th>
                <th>Edge</th>
              </tr>
            </thead>
            <tbody>
              {ticket.selections.map((sel, idx) => (
                <tr key={idx}>
                  <td>
                    <small>{sel.home_team} vs {sel.away_team}</small>
                  </td>
                  <td>
                    <span className="badge bg-primary">{sel.bet_code}</span>
                  </td>
                  <td>{sel.odds.toFixed(2)}</td>
                  <td>
                    <span className="text-success">{sel.edge_percent.toFixed(0)}%</span>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        <div className="row text-center">
          <div className="col">
            <small className="text-muted">Combined Odds</small>
            <div className="fw-bold">{ticket.combined_odds.toFixed(2)}</div>
          </div>
          <div className="col">
            <small className="text-muted">Stake</small>
            <div className="fw-bold">{stake} RON</div>
          </div>
          <div className="col">
            <small className="text-muted">Potential Win</small>
            <div className="fw-bold text-success">{potentialWin.toFixed(0)} RON</div>
          </div>
        </div>
      </div>
    </div>
  );
}

type SportFilter = "all" | "football" | "tennis";

const SPORT_ICONS: Record<SportFilter, string> = {
  all: "🏆",
  football: "⚽",
  tennis: "🎾",
};

// Settings modal component
function SettingsModal({
  show,
  onClose,
  settings,
  onSave,
}: {
  show: boolean;
  onClose: () => void;
  settings: { ticketStake: number; systemStakePerCombo: number };
  onSave: (settings: { ticketStake: number; systemStakePerCombo: number }) => void;
}) {
  const [ticketStake, setTicketStake] = useState(settings.ticketStake);
  const [systemStake, setSystemStake] = useState(settings.systemStakePerCombo);

  useEffect(() => {
    setTicketStake(settings.ticketStake);
    setSystemStake(settings.systemStakePerCombo);
  }, [settings]);

  if (!show) return null;

  const handleSave = () => {
    onSave({ ticketStake, systemStakePerCombo: systemStake });
    onClose();
  };

  return (
    <div className="modal show d-block" tabIndex={-1} style={{ backgroundColor: "rgba(0,0,0,0.5)" }}>
      <div className="modal-dialog modal-dialog-centered">
        <div className="modal-content">
          <div className="modal-header">
            <h5 className="modal-title">Settings</h5>
            <button type="button" className="btn-close" onClick={onClose} />
          </div>
          <div className="modal-body">
            <div className="mb-3">
              <label htmlFor="ticketStake" className="form-label">
                Accumulator Stake (RON)
              </label>
              <input
                type="number"
                className="form-control"
                id="ticketStake"
                value={ticketStake}
                onChange={(e) => setTicketStake(Number(e.target.value))}
                min={1}
                step={5}
              />
              <div className="form-text">Stake for the main accumulator ticket</div>
            </div>
            <div className="mb-3">
              <label htmlFor="systemStake" className="form-label">
                System Stake per Combo (RON)
              </label>
              <input
                type="number"
                className="form-control"
                id="systemStake"
                value={systemStake}
                onChange={(e) => setSystemStake(Number(e.target.value))}
                min={1}
                step={1}
              />
              <div className="form-text">Stake per combination in system bets (2/5 = 10 combos)</div>
            </div>
          </div>
          <div className="modal-footer">
            <button type="button" className="btn btn-secondary" onClick={onClose}>
              Cancel
            </button>
            <button type="button" className="btn btn-primary" onClick={handleSave}>
              Save
            </button>
          </div>
        </div>
      </div>
    </div>
  );
}

function ValueBets() {
  const { scraperState, settings, startScraper, updateSettings, clearError } = useScraper();
  const [activeTab, setActiveTab] = useState<TabType>("value");
  const [sportFilter, setSportFilter] = useState<SportFilter>("all");
  const [valueBets, setValueBets] = useState<ValueBet[]>([]);
  const [allMatches, setAllMatches] = useState<Match[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [stats, setStats] = useState({ totalAnalyzed: 0, budget: 0, threshold: 0 });
  const [recommendedTicket, setRecommendedTicket] = useState<TicketRecommendation | null>(null);
  const [alternativeTicket, setAlternativeTicket] = useState<TicketRecommendation | null>(null);
  const [ticketResults, setTicketResults] = useState<TicketResult[]>([]);
  const [ticketStats, setTicketStats] = useState<TicketStats | null>(null);
  const [showSettings, setShowSettings] = useState(false);

  // Bets/recommendations state
  const [bets, setBets] = useState<RecommendationResult[]>([]);
  const [betsSummary, setBetsSummary] = useState<RecommendationsResponse["summary"] | null>(null);
  const [betsFilter, setBetsFilter] = useState<BetsFilter>("all");

  // Results checker state
  const [checkerState, setCheckerState] = useState({
    isRunning: false,
    progress: 0,
    message: "",
    jobId: null as string | null,
  });
  const checkerPollInterval = useRef<number | null>(null);

  const loadData = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const filterParam = betsFilter === "all" ? undefined : betsFilter;
      const [valueResponse, matchesResponse, resultsResponse, betsResponse] = await Promise.all([
        fetchValueBets(sportFilter),
        fetchMatches(sportFilter),
        fetchTicketResults().catch(() => ({ results: [], stats: null })),
        fetchRecommendations(filterParam as "upcoming" | "completed" | "pending" | "settled" | undefined).catch(() => ({ recommendations: [], summary: null })),
      ]);
      setValueBets(valueResponse.value_bets);
      setAllMatches(matchesResponse);
      setStats({
        totalAnalyzed: valueResponse.total_matches_analyzed,
        budget: valueResponse.daily_budget_ron,
        threshold: valueResponse.min_edge_threshold,
      });
      setRecommendedTicket(valueResponse.recommended_ticket || null);
      setAlternativeTicket(valueResponse.alternative_ticket || null);
      setTicketResults(resultsResponse.results || []);
      setTicketStats(resultsResponse.stats || null);
      setBets(betsResponse.recommendations || []);
      setBetsSummary(betsResponse.summary || null);
    } catch (err) {
      setError("Failed to load data. Make sure the backend server is running.");
      console.error(err);
    } finally {
      setLoading(false);
    }
  }, [sportFilter, betsFilter]);

  useEffect(() => {
    loadData();
  }, [loadData]);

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
            // Reload data after checker completes
            if (status.status === "completed") {
              loadData();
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
  }, [checkerState.jobId, checkerState.isRunning, loadData]);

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
        loadData();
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
  }, [checkerState.isRunning, loadData]);

  // Show scraper errors
  useEffect(() => {
    if (scraperState.error) {
      setError(scraperState.error);
      clearError();
    }
  }, [scraperState.error, clearError]);

  // Calculate system ticket stake (10 combos for 2/5 system)
  const systemTotalStake = settings.systemStakePerCombo * 10;

  if (loading) {
    return (
      <div className="container py-4">
        <div className="d-flex justify-content-center align-items-center" style={{ minHeight: "200px" }}>
          <div className="spinner-border text-primary" role="status">
            <span className="visually-hidden">Loading...</span>
          </div>
        </div>
      </div>
    );
  }

  if (error && !scraperState.isRunning) {
    return (
      <div className="container py-4">
        <div className="alert alert-danger" role="alert">
          {error}
        </div>
      </div>
    );
  }

  return (
    <div className="container py-4">
      <header className="mb-4 d-flex justify-content-between align-items-start">
        <div>
          <h1 className="display-5">Value Bets</h1>
          <p className="lead text-muted mb-0">
            Top betting opportunities with positive expected value
          </p>
          {/* Sport Filter */}
          <div className="btn-group mt-2" role="group" aria-label="Sport filter">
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
        </div>
        <div className="d-flex flex-column align-items-end">
          <div className="btn-group">
            <button
              className="btn btn-outline-secondary"
              onClick={() => setShowSettings(true)}
              title="Settings"
            >
              ⚙️
            </button>
            <button
              className="btn btn-outline-primary"
              onClick={startScraper}
              disabled={scraperState.isRunning}
            >
              {scraperState.isRunning ? (
                <>
                  <span className="spinner-border spinner-border-sm me-2" role="status" />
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
              title="Check results for pending bets"
            >
              {checkerState.isRunning ? (
                <>
                  <span className="spinner-border spinner-border-sm me-2" role="status" />
                  {checkerState.progress}%
                </>
              ) : (
                "Check Results"
              )}
            </button>
          </div>
          {scraperState.isRunning && (
            <div className="mt-2" style={{ width: "200px" }}>
              <div className="progress" style={{ height: "8px" }}>
                <div
                  className="progress-bar progress-bar-striped progress-bar-animated"
                  role="progressbar"
                  style={{ width: `${scraperState.progress}%` }}
                  aria-valuenow={scraperState.progress}
                  aria-valuemin={0}
                  aria-valuemax={100}
                />
              </div>
              <small className="text-muted">{scraperState.message}</small>
            </div>
          )}
          {checkerState.isRunning && (
            <div className="mt-2" style={{ width: "200px" }}>
              <div className="progress" style={{ height: "8px" }}>
                <div
                  className="progress-bar progress-bar-striped progress-bar-animated bg-success"
                  role="progressbar"
                  style={{ width: `${checkerState.progress}%` }}
                  aria-valuenow={checkerState.progress}
                  aria-valuemin={0}
                  aria-valuemax={100}
                />
              </div>
              <small className="text-muted">{checkerState.message}</small>
            </div>
          )}
        </div>
      </header>

      {/* Settings Modal */}
      <SettingsModal
        show={showSettings}
        onClose={() => setShowSettings(false)}
        settings={settings}
        onSave={updateSettings}
      />

      {/* Tabs */}
      <ul className="nav nav-tabs mb-4">
        <li className="nav-item">
          <button
            className={`nav-link ${activeTab === "value" ? "active" : ""}`}
            onClick={() => setActiveTab("value")}
          >
            Value Bets ({valueBets.length})
          </button>
        </li>
        <li className="nav-item">
          <button
            className={`nav-link ${activeTab === "all" ? "active" : ""}`}
            onClick={() => setActiveTab("all")}
          >
            All Matches ({allMatches.length})
          </button>
        </li>
        <li className="nav-item">
          <button
            className={`nav-link ${activeTab === "bets" ? "active" : ""}`}
            onClick={() => setActiveTab("bets")}
          >
            My Bets ({bets.length})
          </button>
        </li>
        <li className="nav-item">
          <button
            className={`nav-link ${activeTab === "history" ? "active" : ""}`}
            onClick={() => setActiveTab("history")}
          >
            Ticket History ({ticketResults.length})
          </button>
        </li>
      </ul>

      {/* Stats bar for value bets tab */}
      {activeTab === "value" && (
        <div className="alert alert-primary py-2 mb-4">
          <small>
            <strong>Stats:</strong> Analyzed {stats.totalAnalyzed} matches |
            Budget: {stats.budget} RON |
            Min Edge: {stats.threshold}% |
            <strong> Your Stakes:</strong> Acca {settings.ticketStake} RON, System {systemTotalStake} RON
          </small>
        </div>
      )}

      {/* Content */}
      {activeTab === "value" ? (
        <div>
          {/* Recommended Tickets */}
          {(recommendedTicket || alternativeTicket) && (
            <div className="mb-4">
              <h5 className="mb-3">Recommended Tickets</h5>
              <div className="row">
                {recommendedTicket && (
                  <div className="col-md-6">
                    <TicketCard
                      ticket={recommendedTicket}
                      title="Best Chance"
                      customStake={settings.ticketStake}
                    />
                  </div>
                )}
                {alternativeTicket && (
                  <div className="col-md-6">
                    <TicketCard
                      ticket={alternativeTicket}
                      title="Alternative"
                      customStake={systemTotalStake}
                    />
                  </div>
                )}
              </div>
            </div>
          )}

          {/* All Value Bets */}
          <h5 className="mb-3">All Value Bets</h5>
          {valueBets.length === 0 ? (
            <div className="text-center text-muted py-5">
              <h5>No value bets found today</h5>
              <p>Check back later or browse all matches</p>
            </div>
          ) : (
            <div className="row">
              {valueBets.map((bet) => (
                <div key={bet.match_id} className="col-md-6 col-lg-4">
                  <ValueBetCard bet={bet} />
                </div>
              ))}
            </div>
          )}
        </div>
      ) : activeTab === "all" ? (
        <div>
          {allMatches.map((match) => (
            <MatchCard key={match.id} match={match} />
          ))}
        </div>
      ) : activeTab === "bets" ? (
        <div>
          {/* Filter buttons */}
          <div className="btn-group mb-3" role="group">
            {(["all", "upcoming", "completed", "pending", "settled"] as BetsFilter[]).map((filter) => (
              <button
                key={filter}
                type="button"
                className={`btn ${betsFilter === filter ? "btn-primary" : "btn-outline-primary"}`}
                onClick={() => setBetsFilter(filter)}
              >
                {filter.charAt(0).toUpperCase() + filter.slice(1)}
              </button>
            ))}
          </div>

          {/* Summary Stats */}
          {betsSummary && (
            <div className="row mb-4">
              <div className="col-md-2">
                <div className="card text-center">
                  <div className="card-body py-2">
                    <div className="h4 mb-0">{betsSummary.total}</div>
                    <small className="text-muted">Total Bets</small>
                  </div>
                </div>
              </div>
              <div className="col-md-2">
                <div className="card text-center">
                  <div className="card-body py-2">
                    <div className="h4 mb-0 text-success">{betsSummary.won}</div>
                    <small className="text-muted">Won</small>
                  </div>
                </div>
              </div>
              <div className="col-md-2">
                <div className="card text-center">
                  <div className="card-body py-2">
                    <div className="h4 mb-0 text-danger">{betsSummary.lost}</div>
                    <small className="text-muted">Lost</small>
                  </div>
                </div>
              </div>
              <div className="col-md-2">
                <div className="card text-center">
                  <div className="card-body py-2">
                    <div className="h4 mb-0">{(betsSummary.win_rate * 100).toFixed(0)}%</div>
                    <small className="text-muted">Win Rate</small>
                  </div>
                </div>
              </div>
              <div className="col-md-4">
                <div className="card text-center">
                  <div className="card-body py-2">
                    <div className={`h4 mb-0 ${betsSummary.total_profit_ron >= 0 ? "text-success" : "text-danger"}`}>
                      {betsSummary.total_profit_ron >= 0 ? "+" : ""}{betsSummary.total_profit_ron.toFixed(2)} RON
                    </div>
                    <small className="text-muted">Total Profit</small>
                  </div>
                </div>
              </div>
            </div>
          )}

          {/* Bets Table */}
          {bets.length === 0 ? (
            <div className="text-center text-muted py-5">
              <h5>No bets found</h5>
              <p>Bets will appear here once recommendations are saved</p>
            </div>
          ) : (
            <div className="table-responsive">
              <table className="table table-hover">
                <thead>
                  <tr>
                    <th>Match</th>
                    <th>Kickoff</th>
                    <th>Bet</th>
                    <th>Odds</th>
                    <th>Edge</th>
                    <th>Score</th>
                    <th>Result</th>
                    <th>Profit</th>
                  </tr>
                </thead>
                <tbody>
                  {bets.map((bet) => (
                    <tr key={bet.id} className={bet.outcome === "won" ? "table-success" : bet.outcome === "lost" ? "table-danger" : ""}>
                      <td>
                        <small>{bet.home_team} vs {bet.away_team}</small>
                        <br />
                        <span className="badge bg-secondary">{bet.league}</span>
                      </td>
                      <td>
                        <small>{bet.kickoff ? new Date(bet.kickoff).toLocaleString() : "-"}</small>
                      </td>
                      <td>
                        <span className="badge bg-primary">{bet.best_bet}</span>
                      </td>
                      <td>{bet.odds?.toFixed(2) ?? "-"}</td>
                      <td>
                        <span className="text-success">{bet.edge_percent?.toFixed(0) ?? "-"}%</span>
                      </td>
                      <td>
                        {bet.home_score !== null && bet.away_score !== null
                          ? `${bet.home_score} - ${bet.away_score}`
                          : "-"}
                      </td>
                      <td>
                        {bet.outcome ? (
                          <span className={`badge ${bet.outcome === "won" ? "bg-success" : bet.outcome === "lost" ? "bg-danger" : "bg-secondary"}`}>
                            {bet.outcome.toUpperCase()}
                          </span>
                        ) : (
                          <span className="badge bg-warning">PENDING</span>
                        )}
                      </td>
                      <td className={bet.profit_ron !== null ? (bet.profit_ron >= 0 ? "text-success" : "text-danger") : ""}>
                        {bet.profit_ron !== null ? `${bet.profit_ron >= 0 ? "+" : ""}${bet.profit_ron.toFixed(2)} RON` : "-"}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </div>
      ) : (
        <div>
          {/* Stats Summary */}
          {ticketStats && (
            <div className="row mb-4">
              <div className="col-md-2">
                <div className="card text-center">
                  <div className="card-body py-2">
                    <div className="h4 mb-0">{ticketStats.total_tickets}</div>
                    <small className="text-muted">Total Tickets</small>
                  </div>
                </div>
              </div>
              <div className="col-md-2">
                <div className="card text-center">
                  <div className="card-body py-2">
                    <div className="h4 mb-0 text-success">{ticketStats.won_tickets}</div>
                    <small className="text-muted">Won</small>
                  </div>
                </div>
              </div>
              <div className="col-md-2">
                <div className="card text-center">
                  <div className="card-body py-2">
                    <div className="h4 mb-0">{ticketStats.win_rate}%</div>
                    <small className="text-muted">Win Rate</small>
                  </div>
                </div>
              </div>
              <div className="col-md-2">
                <div className="card text-center">
                  <div className="card-body py-2">
                    <div className="h4 mb-0">{ticketStats.total_staked} RON</div>
                    <small className="text-muted">Staked</small>
                  </div>
                </div>
              </div>
              <div className="col-md-2">
                <div className="card text-center">
                  <div className="card-body py-2">
                    <div className={`h4 mb-0 ${ticketStats.total_profit >= 0 ? "text-success" : "text-danger"}`}>
                      {ticketStats.total_profit >= 0 ? "+" : ""}{ticketStats.total_profit} RON
                    </div>
                    <small className="text-muted">Profit</small>
                  </div>
                </div>
              </div>
              <div className="col-md-2">
                <div className="card text-center">
                  <div className="card-body py-2">
                    <div className={`h4 mb-0 ${ticketStats.roi >= 0 ? "text-success" : "text-danger"}`}>
                      {ticketStats.roi >= 0 ? "+" : ""}{ticketStats.roi}%
                    </div>
                    <small className="text-muted">ROI</small>
                  </div>
                </div>
              </div>
            </div>
          )}

          {/* Results Table */}
          {ticketResults.length === 0 ? (
            <div className="text-center text-muted py-5">
              <h5>No ticket history yet</h5>
              <p>Results will appear here after tickets are resolved</p>
            </div>
          ) : (
            <div className="table-responsive">
              <table className="table table-hover">
                <thead>
                  <tr>
                    <th>Date</th>
                    <th>Type</th>
                    <th>Selections</th>
                    <th>Odds</th>
                    <th>Stake</th>
                    <th>Result</th>
                    <th>Profit</th>
                  </tr>
                </thead>
                <tbody>
                  {ticketResults.map((result, idx) => (
                    <tr key={idx} className={result.won ? "table-success" : ""}>
                      <td>{result.date}</td>
                      <td>
                        <span className={`badge ${result.ticket_type === "accumulator" ? "bg-primary" : "bg-info"}`}>
                          {result.ticket_type}
                        </span>
                      </td>
                      <td>{result.selections_won}/{result.selections_total}</td>
                      <td>{result.combined_odds.toFixed(2)}</td>
                      <td>{result.stake_ron} RON</td>
                      <td>
                        {result.won ? (
                          <span className="badge bg-success">WON</span>
                        ) : (
                          <span className="badge bg-danger">LOST</span>
                        )}
                      </td>
                      <td className={result.profit_ron >= 0 ? "text-success" : "text-danger"}>
                        {result.profit_ron >= 0 ? "+" : ""}{result.profit_ron.toFixed(2)} RON
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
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

export default ValueBets;
