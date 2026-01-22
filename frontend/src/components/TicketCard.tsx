import { useState } from "react";
import { Link } from "react-router-dom";
import { formatDateDisplay, formatDateFull, getMatchStatusFromKickoff, type MatchStatus } from "../utils/dateUtils";
import { SPORT_ICONS } from "../constants";
import type { DailyPickTicket } from "../types";

interface TicketCardProps {
  ticket: DailyPickTicket;
  title: string;
  variant?: "primary" | "secondary";
  onMarkPlaced?: (placed: boolean) => void;
  markingPlaced?: boolean;
}

const BET_CODE_LABELS: Record<string, string> = {
  "1": "Home",
  "X": "Draw",
  "2": "Away",
};

const STATUS_CONFIG: Record<MatchStatus, { icon: string; className: string }> = {
  upcoming: { icon: "🕐", className: "text-primary" },
  live: { icon: "🔴", className: "text-danger" },
  completed: { icon: "⚫", className: "text-secondary" },
  canceled: { icon: "✗", className: "text-dark" },
  postponed: { icon: "⏸", className: "text-warning" },
};

const getSelectionStatusInfo = (
  sel: { kickoff?: string; result?: string }
): { icon: string; className: string; tooltip: string } => {
  // If we have a result, show won/lost
  if (sel.result && sel.result !== "pending") {
    if (sel.result === "won") {
      return { icon: "✓", className: "text-success", tooltip: "Bet Won" };
    }
    return { icon: "✗", className: "text-danger", tooltip: "Bet Lost" };
  }

  // Otherwise show time-based status
  if (!sel.kickoff) {
    return { icon: "🕐", className: "text-primary", tooltip: "Upcoming" };
  }
  const status = getMatchStatusFromKickoff(sel.kickoff);
  const config = STATUS_CONFIG[status];
  return { icon: config.icon, className: config.className, tooltip: status.charAt(0).toUpperCase() + status.slice(1) };
};

function TicketCard({ ticket, title, variant = "primary", onMarkPlaced, markingPlaced }: TicketCardProps) {
  const [customStake, setCustomStake] = useState<number | null>(null);

  const effectiveStake = customStake ?? ticket.stake;
  const effectivePotentialWin = effectiveStake * ticket.combined_odds;

  // Get card styling based on result
  const getCardStyle = (): { bg: string; headerBg: string; icon: string } => {
    switch (ticket.result) {
      case "won":
        return { bg: "rgba(25, 135, 84, 0.08)", headerBg: "bg-success", icon: "✓" };
      case "lost":
        return { bg: "rgba(220, 53, 69, 0.08)", headerBg: "bg-danger", icon: "✗" };
      default:
        return {
          bg: "transparent",
          headerBg: variant === "primary" ? "bg-primary" : "bg-secondary",
          icon: "⏳"
        };
    }
  };

  const cardStyle = getCardStyle();

  const getPnlDisplay = () => {
    if (ticket.result === "pending" || ticket.pnl === undefined) {
      return null;
    }
    const pnlClass = ticket.pnl >= 0 ? "text-success" : "text-danger";
    const pnlSign = ticket.pnl >= 0 ? "+" : "";
    return (
      <div className={`h5 mb-0 ${pnlClass}`}>
        {pnlSign}{ticket.pnl.toFixed(2)} RON
      </div>
    );
  };

  if (ticket.selections.length === 0) {
    return (
      <div className="card shadow-sm h-100">
        <div className={`card-header ${cardStyle.headerBg} text-white`}>
          <strong>{title}</strong>
        </div>
        <div className="card-body text-center text-muted">
          <p className="mb-0">No picks available</p>
        </div>
      </div>
    );
  }

  return (
    <div className="card shadow-sm h-100" style={{ backgroundColor: cardStyle.bg }}>
      <div className={`card-header ${cardStyle.headerBg} text-white`}>
        <div className="d-flex justify-content-between align-items-center">
          <strong>{title}</strong>
          <span>{cardStyle.icon}</span>
        </div>
      </div>

      <div className="card-body">
        {/* Selections */}
        <div className="mb-3">
          {ticket.selections.map((sel) => {
            const statusInfo = getSelectionStatusInfo(sel);
            const sportIcon = SPORT_ICONS[sel.sport || "football"] || "🏆";
            // Use composite key from match details for stable React keys
            const selectionKey = sel.match_id
              ? `match-${sel.match_id}`
              : `${sel.home_team}-${sel.away_team}-${sel.bet_code}`;

            return (
              <div
                key={selectionKey}
                className="d-flex justify-content-between align-items-center py-2 border-bottom"
              >
                <div className="flex-grow-1">
                  <div className="fw-semibold">
                    <span
                      className={statusInfo.className}
                      title={sel.kickoff ? `${statusInfo.tooltip} - ${formatDateFull(sel.kickoff)}` : statusInfo.tooltip}
                      style={{ cursor: "help" }}
                    >
                      {statusInfo.icon}
                    </span>{" "}
                    {sel.match_id ? (
                      <>
                        <Link to={`/match/${sel.match_id}`} className="text-decoration-none text-dark">
                          {sel.home_team} vs {sel.away_team}
                          {sel.home_score !== undefined && sel.away_score !== undefined && (
                            <span className="ms-2 text-muted">({sel.home_score}-{sel.away_score})</span>
                          )}
                        </Link>
                        <a
                          href={`https://www.sofascore.com/${sel.sport === "tennis" ? "match" : "match"}/${sel.match_id}`}
                          target="_blank"
                          rel="noopener noreferrer"
                          className="ms-2 text-info"
                          title="View on SofaScore"
                          style={{ fontSize: "0.85em" }}
                        >
                          <svg xmlns="http://www.w3.org/2000/svg" width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
                            <circle cx="12" cy="12" r="10"/>
                            <polyline points="12 6 12 12 16 14"/>
                          </svg>
                        </a>
                      </>
                    ) : (
                      <>
                        {sel.home_team} vs {sel.away_team}
                        {sel.home_score !== undefined && sel.away_score !== undefined && (
                          <span className="ms-2 text-muted">({sel.home_score}-{sel.away_score})</span>
                        )}
                      </>
                    )}
                  </div>
                  <small className="text-muted">
                    {sportIcon} {BET_CODE_LABELS[sel.bet_code] || sel.bet_code} @ {sel.odds.toFixed(2)}
                    {sel.kickoff && (
                      <span className="ms-2">• {formatDateDisplay(sel.kickoff)}</span>
                    )}
                  </small>
                  {sel.key_factors && sel.key_factors.length > 0 && (
                    <div className="mt-1">
                      <small className="text-info" style={{ fontSize: "0.75rem" }}>
                        {sel.key_factors.slice(0, 2).join(" • ")}
                        {sel.key_factors.length > 2 && (
                          <span
                            className="ms-1"
                            title={sel.key_factors.join("\n")}
                            style={{ cursor: "help" }}
                          >
                            (+{sel.key_factors.length - 2} more)
                          </span>
                        )}
                      </small>
                    </div>
                  )}
                </div>
                <span className="badge bg-success">
                  +{sel.edge_percent.toFixed(1)}%
                </span>
              </div>
            );
          })}
        </div>

        {/* Summary */}
        <div className="row text-center mb-3">
          <div className="col-4">
            <small className="text-muted d-block">Combined Odds</small>
            <strong>{ticket.combined_odds.toFixed(2)}</strong>
          </div>
          <div className="col-4">
            <small className="text-muted d-block">Stake</small>
            <div className="d-flex align-items-center justify-content-center gap-1">
              <label htmlFor={`stake-${title}`} className="visually-hidden">
                Stake amount in RON
              </label>
              <input
                id={`stake-${title}`}
                type="number"
                className="form-control form-control-sm text-center"
                style={{ width: "60px" }}
                value={effectiveStake}
                onChange={(e) => {
                  const value = Number(e.target.value);
                  // Validate: must be positive and reasonable (max 10000)
                  if (value >= 1 && value <= 10000) {
                    setCustomStake(value);
                  } else if (e.target.value === "") {
                    setCustomStake(null);
                  }
                }}
                min={1}
                max={10000}
                step={5}
                aria-label="Stake amount"
              />
              <small>RON</small>
            </div>
          </div>
          <div className="col-4">
            <small className="text-muted d-block">Potential</small>
            <strong className="text-success">{effectivePotentialWin.toFixed(0)} RON</strong>
          </div>
        </div>

        {/* Confidence */}
        {ticket.confidence !== undefined && ticket.confidence > 0 && (
          <div className="mb-3">
            <small className="text-muted d-block mb-1">Confidence</small>
            <div className="progress" style={{ height: "8px" }}>
              <div
                className="progress-bar bg-info"
                role="progressbar"
                style={{ width: `${ticket.confidence * 100}%` }}
                aria-valuenow={ticket.confidence * 100}
                aria-valuemin={0}
                aria-valuemax={100}
              />
            </div>
            <small className="text-muted">{(ticket.confidence * 100).toFixed(0)}%</small>
          </div>
        )}

        {/* P/L Result */}
        {getPnlDisplay() && (
          <div className="text-center pt-2 border-top">
            <small className="text-muted d-block">Profit/Loss</small>
            {getPnlDisplay()}
          </div>
        )}

        {/* Mark as Placed Button */}
        {onMarkPlaced && (
          <div className="text-center pt-3 border-top mt-3">
            <button
              className={`btn btn-sm ${ticket.placed ? "btn-success" : "btn-outline-success"}`}
              onClick={() => onMarkPlaced(!ticket.placed)}
              disabled={markingPlaced}
            >
              {markingPlaced ? (
                <span className="spinner-border spinner-border-sm me-1" />
              ) : ticket.placed ? (
                "✓ Placed"
              ) : (
                "Mark as Placed"
              )}
            </button>
          </div>
        )}
      </div>
    </div>
  );
}

export default TicketCard;
