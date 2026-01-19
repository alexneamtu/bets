import { useEffect, useState, useCallback } from "react";
import { fetchValueBets, fetchMatches, fetchTicketResults, triggerScraper, getJobStatus } from "../services/api";
import ValueBetCard from "../components/ValueBetCard";
import MatchCard from "../components/MatchCard";
import type { ValueBet, Match, TicketRecommendation, TicketResult, TicketStats } from "../types";

type TabType = "value" | "all" | "history";

// Ticket recommendation component
function TicketCard({ ticket, title }: { ticket: TicketRecommendation; title: string }) {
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
            <div className="fw-bold">{ticket.stake_ron} RON</div>
          </div>
          <div className="col">
            <small className="text-muted">Potential Win</small>
            <div className="fw-bold text-success">{ticket.potential_win_ron.toFixed(0)} RON</div>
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

function ValueBets() {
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
  const [scraping, setScraping] = useState(false);
  const [scrapingProgress, setScrapingProgress] = useState(0);
  const [scrapingMessage, setScrapingMessage] = useState("");

  const loadData = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const [valueResponse, matchesResponse, resultsResponse] = await Promise.all([
        fetchValueBets(sportFilter),
        fetchMatches(sportFilter),
        fetchTicketResults().catch(() => ({ results: [], stats: null })),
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
    } catch (err) {
      setError("Failed to load data. Make sure the backend server is running.");
      console.error(err);
    } finally {
      setLoading(false);
    }
  }, [sportFilter]);

  useEffect(() => {
    loadData();
  }, [loadData]);

  const handleRunScraper = async () => {
    setScraping(true);
    setScrapingProgress(0);
    setScrapingMessage("Starting...");
    setError(null);

    try {
      const response = await triggerScraper();

      if (response.job_id) {
        // Poll for job status
        const pollInterval = setInterval(async () => {
          try {
            const status = await getJobStatus(response.job_id!);
            setScrapingProgress(status.progress);
            setScrapingMessage(status.message);

            if (status.status === "completed") {
              clearInterval(pollInterval);
              // Reload data after scraping
              await loadData();
              setScraping(false);
              setScrapingProgress(0);
              setScrapingMessage("");
            } else if (status.status === "failed") {
              clearInterval(pollInterval);
              setError(status.error || "Scraper failed");
              setScraping(false);
            }
          } catch {
            // Keep polling on network errors
          }
        }, 1000);

        // Timeout after 3 minutes
        setTimeout(() => {
          clearInterval(pollInterval);
          if (scraping) {
            setScraping(false);
            setError("Scraper timed out. Check logs for details.");
          }
        }, 180000);
      } else {
        // Synchronous mode fallback
        await loadData();
        setScraping(false);
      }
    } catch (err) {
      setError("Failed to run scraper. Please try again.");
      console.error(err);
      setScraping(false);
    }
  };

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

  if (error) {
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
          <button
            className="btn btn-outline-primary"
            onClick={handleRunScraper}
            disabled={scraping}
          >
            {scraping ? (
              <>
                <span className="spinner-border spinner-border-sm me-2" role="status" />
                {scrapingProgress}%
              </>
            ) : (
              "Run Scraper"
            )}
          </button>
          {scraping && (
            <div className="mt-2" style={{ width: "200px" }}>
              <div className="progress" style={{ height: "8px" }}>
                <div
                  className="progress-bar progress-bar-striped progress-bar-animated"
                  role="progressbar"
                  style={{ width: `${scrapingProgress}%` }}
                  aria-valuenow={scrapingProgress}
                  aria-valuemin={0}
                  aria-valuemax={100}
                />
              </div>
              <small className="text-muted">{scrapingMessage}</small>
            </div>
          )}
        </div>
      </header>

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
            Min Edge: {stats.threshold}%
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
                    <TicketCard ticket={recommendedTicket} title="Best Chance" />
                  </div>
                )}
                {alternativeTicket && (
                  <div className="col-md-6">
                    <TicketCard ticket={alternativeTicket} title="Alternative" />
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
