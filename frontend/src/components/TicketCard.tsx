import { useState } from "react";
import { Link } from "react-router-dom";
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

function TicketCard({ ticket, title, variant = "primary", onMarkPlaced, markingPlaced }: TicketCardProps) {
  const [customStake, setCustomStake] = useState<number | null>(null);

  const effectiveStake = customStake ?? ticket.stake;
  const effectivePotentialWin = effectiveStake * ticket.combined_odds;

  const getStatusBadge = () => {
    switch (ticket.result) {
      case "won":
        return <span className="badge bg-success">Won</span>;
      case "lost":
        return <span className="badge bg-danger">Lost</span>;
      default:
        return <span className="badge bg-warning text-dark">Pending</span>;
    }
  };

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

  const headerClass = variant === "primary" ? "bg-primary text-white" : "bg-secondary text-white";

  if (ticket.selections.length === 0) {
    return (
      <div className="card shadow-sm h-100">
        <div className={`card-header ${headerClass}`}>
          <div className="d-flex justify-content-between align-items-center">
            <strong>{title}</strong>
          </div>
        </div>
        <div className="card-body text-center text-muted">
          <p className="mb-0">No picks available</p>
        </div>
      </div>
    );
  }

  return (
    <div className="card shadow-sm h-100">
      <div className={`card-header ${headerClass}`}>
        <div className="d-flex justify-content-between align-items-center">
          <strong>{title}</strong>
          {getStatusBadge()}
        </div>
      </div>

      <div className="card-body">
        {/* Selections */}
        <div className="mb-3">
          {ticket.selections.map((sel, idx) => (
            <div
              key={idx}
              className="d-flex justify-content-between align-items-center py-2 border-bottom"
            >
              <div>
                <div className="fw-semibold">
                  {sel.match_id ? (
                    <Link to={`/match/${sel.match_id}`} className="text-decoration-none text-dark">
                      {sel.home_team} vs {sel.away_team}
                    </Link>
                  ) : (
                    <>{sel.home_team} vs {sel.away_team}</>
                  )}
                </div>
                <small className="text-muted">
                  {BET_CODE_LABELS[sel.bet_code] || sel.bet_code} @ {sel.odds.toFixed(2)}
                </small>
              </div>
              <span className="badge bg-success">
                +{sel.edge_percent.toFixed(1)}%
              </span>
            </div>
          ))}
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
              <input
                type="number"
                className="form-control form-control-sm text-center"
                style={{ width: "60px" }}
                value={effectiveStake}
                onChange={(e) => setCustomStake(Number(e.target.value) || null)}
                min={1}
                step={5}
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
