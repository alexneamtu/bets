import { useState, useEffect, useCallback, useMemo } from "react";
import { Link } from "react-router-dom";
import TicketCard from "../components/TicketCard";
import PerformanceChart from "../components/PerformanceChart";
import { fetchTrackRecord } from "../services/api";
import { formatDateOnly } from "../utils/dateUtils";
import type { TrackRecordResponse, TrackRecordStats } from "../types";

function StatsCard({ stats, title }: { stats: TrackRecordStats; title: string }) {
  const roiClass = stats.roi >= 0 ? "text-success" : "text-danger";
  const pnlClass = stats.total_pnl >= 0 ? "text-success" : "text-danger";

  return (
    <div className="card h-100">
      <div className="card-header bg-dark text-white">
        <strong>{title}</strong>
      </div>
      <div className="card-body">
        <div className="row text-center g-3">
          <div className="col-6">
            <div className="p-2 bg-light rounded">
              <small className="text-muted d-block">Total Picks</small>
              <h4 className="mb-0">{stats.total_picks}</h4>
            </div>
          </div>
          <div className="col-6">
            <div className="p-2 bg-light rounded">
              <small className="text-muted d-block">Wins</small>
              <h4 className="mb-0 text-success">{stats.wins}</h4>
            </div>
          </div>
          <div className="col-6">
            <div className="p-2 bg-light rounded">
              <small className="text-muted d-block">Win Rate</small>
              <h4 className="mb-0">{(stats.win_rate * 100).toFixed(1)}%</h4>
            </div>
          </div>
          <div className="col-6">
            <div className="p-2 bg-light rounded">
              <small className="text-muted d-block">ROI</small>
              <h4 className={`mb-0 ${roiClass}`}>{(stats.roi * 100).toFixed(1)}%</h4>
            </div>
          </div>
          <div className="col-6">
            <div className="p-2 bg-light rounded">
              <small className="text-muted d-block">Total Staked</small>
              <h5 className="mb-0">{stats.total_staked.toFixed(0)} RON</h5>
            </div>
          </div>
          <div className="col-6">
            <div className="p-2 bg-light rounded">
              <small className="text-muted d-block">Total P/L</small>
              <h5 className={`mb-0 ${pnlClass}`}>
                {stats.total_pnl >= 0 ? "+" : ""}{stats.total_pnl.toFixed(2)} RON
              </h5>
            </div>
          </div>
        </div>
      </div>
    </div>
  );
}

function TrackRecordPage() {
  const [trackRecord, setTrackRecord] = useState<TrackRecordResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [expandedDate, setExpandedDate] = useState<string | null>(null);

  const loadData = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const data = await fetchTrackRecord();
      setTrackRecord(data);
    } catch (err) {
      setError("Failed to load track record. Make sure the backend server is running.");
      console.error("Error loading track record:", err);
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    loadData();
  }, [loadData]);

  const toggleExpanded = (date: string) => {
    setExpandedDate(expandedDate === date ? null : date);
  };

  // Calculate combined stats
  const getCombinedStats = () => {
    if (!trackRecord) return null;
    const best = trackRecord.best_bet;
    const alt = trackRecord.alternative;
    const totalStaked = best.total_staked + alt.total_staked;
    const totalPnl = best.total_pnl + alt.total_pnl;
    return {
      total_picks: best.total_picks + alt.total_picks,
      total_pnl: totalPnl,
      total_staked: totalStaked,
      // Return 0 ROI when no stakes placed to avoid misleading values
      roi: totalStaked > 0 ? totalPnl / totalStaked : 0,
    };
  };

  const combined = getCombinedStats();

  // Prepare chart data from daily history
  const chartData = useMemo(() => {
    if (!trackRecord) return [];
    return trackRecord.daily_history
      .map((pick) => ({
        date: pick.date,
        pnl: (pick.best_bet.pnl ?? 0) + (pick.alternative.pnl ?? 0),
      }))
      .reverse(); // Show oldest first for timeline
  }, [trackRecord]);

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
              Track Record
            </li>
          </ol>
        </nav>
        <h1 className="display-5">Track Record</h1>
        <p className="lead text-muted">
          Performance history and statistics for all daily picks
        </p>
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
          <p className="mt-2 text-muted">Loading track record...</p>
        </div>
      )}

      {/* Main Content */}
      {!loading && !error && trackRecord && (
        <>
          {/* Combined Summary */}
          {combined && combined.total_picks > 0 && (
            <section className="mb-5">
              <div className="card bg-primary text-white">
                <div className="card-body">
                  <div className="row text-center">
                    <div className="col-md-3">
                      <h6 className="mb-1 opacity-75">Total Picks</h6>
                      <h2 className="mb-0">{combined.total_picks}</h2>
                    </div>
                    <div className="col-md-3">
                      <h6 className="mb-1 opacity-75">Total Staked</h6>
                      <h2 className="mb-0">{combined.total_staked.toFixed(0)} RON</h2>
                    </div>
                    <div className="col-md-3">
                      <h6 className="mb-1 opacity-75">Total P/L</h6>
                      <h2 className="mb-0">
                        {combined.total_pnl >= 0 ? "+" : ""}
                        {combined.total_pnl.toFixed(2)} RON
                      </h2>
                    </div>
                    <div className="col-md-3">
                      <h6 className="mb-1 opacity-75">Overall ROI</h6>
                      <h2 className="mb-0">{(combined.roi * 100).toFixed(1)}%</h2>
                    </div>
                  </div>
                </div>
              </div>
            </section>
          )}

          {/* Performance Chart */}
          {chartData.length > 0 && (
            <section className="mb-5">
              <h2 className="h4 mb-3">Performance Overview</h2>
              <PerformanceChart data={chartData} title="Daily P/L (Last 30 Days)" />
            </section>
          )}

          {/* Stats Cards */}
          <section className="mb-5">
            <h2 className="h4 mb-3">Performance by Ticket Type</h2>
            <div className="row g-4">
              <div className="col-md-6">
                <StatsCard stats={trackRecord.best_bet} title="Best Bet Stats" />
              </div>
              <div className="col-md-6">
                <StatsCard stats={trackRecord.alternative} title="Alternative Stats" />
              </div>
            </div>
          </section>

          {/* Daily History */}
          <section className="mb-5">
            <h2 className="h4 mb-3">Daily History</h2>

            {trackRecord.daily_history.length === 0 ? (
              <div className="alert alert-info">
                No historical data available yet. Check back after some picks have been resolved.
              </div>
            ) : (
              <div className="accordion" id="historyAccordion">
                {trackRecord.daily_history.map((pick) => {
                  const bestBetPnl = pick.best_bet.pnl ?? 0;
                  const altPnl = pick.alternative.pnl ?? 0;
                  const totalPnl = bestBetPnl + altPnl;
                  const isExpanded = expandedDate === pick.date;

                  return (
                    <div className="accordion-item" key={pick.date}>
                      <h2 className="accordion-header" id={`heading-${pick.date}`}>
                        <button
                          className={`accordion-button ${isExpanded ? "" : "collapsed"}`}
                          type="button"
                          onClick={() => toggleExpanded(pick.date)}
                          aria-expanded={isExpanded}
                          aria-controls={`panel-${pick.date}`}
                        >
                          <div className="d-flex justify-content-between align-items-center w-100 me-3">
                            <span className="fw-semibold">{formatDateOnly(pick.date)}</span>
                            <div className="d-flex gap-3 align-items-center">
                              <span>
                                Best:{" "}
                                <span
                                  className={`badge ${
                                    pick.best_bet.result === "won"
                                      ? "bg-success"
                                      : pick.best_bet.result === "lost"
                                      ? "bg-danger"
                                      : pick.best_bet.result === "partial"
                                      ? "bg-info"
                                      : "bg-warning text-dark"
                                  }`}
                                >
                                  {pick.best_bet.result}
                                </span>
                              </span>
                              <span>
                                Alt:{" "}
                                <span
                                  className={`badge ${
                                    pick.alternative.result === "won"
                                      ? "bg-success"
                                      : pick.alternative.result === "lost"
                                      ? "bg-danger"
                                      : pick.alternative.result === "partial"
                                      ? "bg-info"
                                      : "bg-warning text-dark"
                                  }`}
                                >
                                  {pick.alternative.result}
                                </span>
                              </span>
                              <span
                                className={`fw-bold ${totalPnl >= 0 ? "text-success" : "text-danger"}`}
                              >
                                {totalPnl >= 0 ? "+" : ""}{totalPnl.toFixed(2)} RON
                              </span>
                            </div>
                          </div>
                        </button>
                      </h2>
                      <div
                        id={`panel-${pick.date}`}
                        aria-labelledby={`heading-${pick.date}`}
                        className={`accordion-collapse collapse ${isExpanded ? "show" : ""}`}
                      >
                        <div className="accordion-body">
                          <div className="row g-4">
                            <div className="col-md-6">
                              <TicketCard
                                ticket={pick.best_bet}
                                title="Best Bet"
                                variant="primary"
                              />
                            </div>
                            <div className="col-md-6">
                              <TicketCard
                                ticket={pick.alternative}
                                title="Alternative"
                                variant="secondary"
                              />
                            </div>
                          </div>
                        </div>
                      </div>
                    </div>
                  );
                })}
              </div>
            )}
          </section>
        </>
      )}

      {/* Empty State */}
      {!loading && !error && (!trackRecord || trackRecord.daily_history.length === 0) && (
        <div className="text-center py-5">
          <h4 className="text-muted">No track record data available</h4>
          <p className="text-muted">
            Data will appear here once daily picks have been generated and resolved.
          </p>
          <Link to="/" className="btn btn-primary">
            Go to Today&apos;s Picks
          </Link>
        </div>
      )}

      {/* Footer */}
      <footer className="mt-5 pt-4 border-top text-center text-muted">
        <small>
          <strong>Disclaimer:</strong> Past performance does not guarantee future results.
          Betting involves risk. Always bet responsibly.
        </small>
      </footer>
    </div>
  );
}

export default TrackRecordPage;
