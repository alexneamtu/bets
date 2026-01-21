import { useState, useEffect, useCallback } from "react";
import { Link } from "react-router-dom";
import TicketCard from "../components/TicketCard";
import { fetchTodaysPicks, fetchRecentPicks, markPickAsPlaced } from "../services/api";
import type { DailyPickResponse, RecentPicksResponse } from "../types";

function HomePage() {
  const [todaysPicks, setTodaysPicks] = useState<DailyPickResponse | null>(null);
  const [recentPicks, setRecentPicks] = useState<RecentPicksResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [markingBestBet, setMarkingBestBet] = useState(false);
  const [markingAlt, setMarkingAlt] = useState(false);

  const loadData = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const [today, recent] = await Promise.all([
        fetchTodaysPicks(),
        fetchRecentPicks(7),
      ]);
      setTodaysPicks(today);
      setRecentPicks(recent);
    } catch (err) {
      setError("Failed to load picks. Make sure the backend server is running.");
      console.error("Error loading picks:", err);
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    loadData();
  }, [loadData]);

  const formatDate = (dateStr: string) => {
    const date = new Date(dateStr);
    return date.toLocaleDateString("en-US", {
      weekday: "short",
      month: "short",
      day: "numeric",
    });
  };

  const getWeeklyPnlClass = () => {
    if (!recentPicks) return "";
    return recentPicks.this_week_pnl >= 0 ? "text-success" : "text-danger";
  };

  const getWeeklyPnlSign = () => {
    if (!recentPicks) return "";
    return recentPicks.this_week_pnl >= 0 ? "+" : "";
  };

  const handleMarkBestBetPlaced = async (placed: boolean) => {
    if (!todaysPicks) return;
    setMarkingBestBet(true);
    try {
      await markPickAsPlaced(todaysPicks.date, "best_bet", placed);
      setTodaysPicks({
        ...todaysPicks,
        best_bet: { ...todaysPicks.best_bet, placed },
      });
    } catch (err) {
      console.error("Failed to mark as placed:", err);
    } finally {
      setMarkingBestBet(false);
    }
  };

  const handleMarkAltPlaced = async (placed: boolean) => {
    if (!todaysPicks) return;
    setMarkingAlt(true);
    try {
      await markPickAsPlaced(todaysPicks.date, "alt", placed);
      setTodaysPicks({
        ...todaysPicks,
        alternative: { ...todaysPicks.alternative, placed },
      });
    } catch (err) {
      console.error("Failed to mark as placed:", err);
    } finally {
      setMarkingAlt(false);
    }
  };

  return (
    <div className="container py-4">
      {/* Header */}
      <header className="mb-4">
        <h1 className="display-4">Today&apos;s Picks</h1>
        <p className="lead text-muted">
          AI-powered daily betting recommendations with automatic tracking
        </p>
        <div className="d-flex gap-2">
          <button
            className="btn btn-outline-secondary"
            onClick={loadData}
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
          <Link to="/track-record" className="btn btn-outline-primary">
            View Track Record
          </Link>
          <Link to="/matches" className="btn btn-outline-secondary">
            Browse Matches
          </Link>
        </div>
      </header>

      {/* Error State */}
      {error && (
        <div className="alert alert-danger" role="alert">
          <strong>Error:</strong> {error}
        </div>
      )}

      {/* Loading State */}
      {loading && (
        <div className="text-center py-5">
          <div className="spinner-border text-primary" role="status">
            <span className="visually-hidden">Loading...</span>
          </div>
          <p className="mt-2 text-muted">Loading picks...</p>
        </div>
      )}

      {/* Main Content */}
      {!loading && !error && (
        <>
          {/* Today's Picks Section */}
          <section className="mb-5">
            <h2 className="h4 mb-3">
              {todaysPicks
                ? `Picks for ${formatDate(todaysPicks.date)}`
                : "Today's Picks"}
            </h2>

            {todaysPicks ? (
              <div className="row g-4">
                <div className="col-md-6">
                  <TicketCard
                    ticket={todaysPicks.best_bet}
                    title="Best Bet"
                    variant="primary"
                    onMarkPlaced={handleMarkBestBetPlaced}
                    markingPlaced={markingBestBet}
                  />
                </div>
                <div className="col-md-6">
                  <TicketCard
                    ticket={todaysPicks.alternative}
                    title="Alternative"
                    variant="secondary"
                    onMarkPlaced={handleMarkAltPlaced}
                    markingPlaced={markingAlt}
                  />
                </div>
              </div>
            ) : (
              <div className="alert alert-info">
                <h5 className="alert-heading">No picks available yet</h5>
                <p className="mb-0">
                  Today&apos;s picks will be generated when the daily job runs. Check
                  back later or trigger a refresh from the admin panel.
                </p>
              </div>
            )}
          </section>

          {/* Weekly Summary */}
          {recentPicks && (
            <section className="mb-5">
              <div className="card bg-light">
                <div className="card-body">
                  <div className="row text-center">
                    <div className="col-md-4">
                      <h6 className="text-muted mb-1">This Week</h6>
                      <h3 className={getWeeklyPnlClass()}>
                        {getWeeklyPnlSign()}{recentPicks.this_week_pnl.toFixed(2)} RON
                      </h3>
                    </div>
                    <div className="col-md-4">
                      <h6 className="text-muted mb-1">Days Profitable</h6>
                      <h3>
                        {recentPicks.days_profitable}/{recentPicks.total_days}
                      </h3>
                    </div>
                    <div className="col-md-4">
                      <h6 className="text-muted mb-1">Win Rate</h6>
                      <h3>
                        {recentPicks.total_days > 0
                          ? ((recentPicks.days_profitable / recentPicks.total_days) * 100).toFixed(0)
                          : 0}
                        %
                      </h3>
                    </div>
                  </div>
                </div>
              </div>
            </section>
          )}

          {/* Recent Results Section */}
          {recentPicks && recentPicks.picks.length > 0 && (
            <section className="mb-5">
              <h2 className="h4 mb-3">Recent Results</h2>

              <div className="table-responsive">
                <table className="table table-hover">
                  <thead className="table-light">
                    <tr>
                      <th>Date</th>
                      <th>Best Bet</th>
                      <th>Alternative</th>
                      <th className="text-end">Total P/L</th>
                    </tr>
                  </thead>
                  <tbody>
                    {recentPicks.picks.map((pick) => {
                      const bestBetPnl = pick.best_bet.pnl ?? 0;
                      const altPnl = pick.alternative.pnl ?? 0;
                      const totalPnl = bestBetPnl + altPnl;
                      const totalPnlClass = totalPnl >= 0 ? "text-success" : "text-danger";

                      return (
                        <tr key={pick.date}>
                          <td>{formatDate(pick.date)}</td>
                          <td>
                            <span
                              className={`badge ${
                                pick.best_bet.result === "won"
                                  ? "bg-success"
                                  : pick.best_bet.result === "lost"
                                  ? "bg-danger"
                                  : "bg-warning text-dark"
                              }`}
                            >
                              {pick.best_bet.result}
                            </span>
                            {pick.best_bet.pnl != null && (
                              <small className="ms-2">
                                {pick.best_bet.pnl >= 0 ? "+" : ""}
                                {pick.best_bet.pnl.toFixed(2)}
                              </small>
                            )}
                          </td>
                          <td>
                            <span
                              className={`badge ${
                                pick.alternative.result === "won"
                                  ? "bg-success"
                                  : pick.alternative.result === "lost"
                                  ? "bg-danger"
                                  : "bg-warning text-dark"
                              }`}
                            >
                              {pick.alternative.result}
                            </span>
                            {pick.alternative.pnl != null && (
                              <small className="ms-2">
                                {pick.alternative.pnl >= 0 ? "+" : ""}
                                {pick.alternative.pnl.toFixed(2)}
                              </small>
                            )}
                          </td>
                          <td className={`text-end fw-bold ${totalPnlClass}`}>
                            {totalPnl >= 0 ? "+" : ""}
                            {totalPnl.toFixed(2)} RON
                          </td>
                        </tr>
                      );
                    })}
                  </tbody>
                </table>
              </div>

              <div className="text-center">
                <Link to="/track-record" className="btn btn-primary">
                  View Full Track Record
                </Link>
              </div>
            </section>
          )}
        </>
      )}

      {/* Footer */}
      <footer className="mt-5 pt-4 border-top text-center text-muted">
        <small>
          <strong>Disclaimer:</strong> This tool is for educational purposes only.
          Betting involves risk. Always bet responsibly.
        </small>
      </footer>
    </div>
  );
}

export default HomePage;
