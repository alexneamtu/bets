import type { KeyboardEvent } from "react";
import { useNavigate } from "react-router-dom";
import { formatDateDisplay } from "../utils/dateUtils";
import { SPORT_ICONS } from "../constants";
import type { ValueBet } from "../types";

interface ValueBetCardProps {
  bet: ValueBet;
}

function ValueBetCard({ bet }: ValueBetCardProps) {
  const navigate = useNavigate();
  const sportIcon = SPORT_ICONS[bet.sport || "football"] || "🏆";

  const getBetOutcomeClass = (bestBet: string): string => {
    switch (bestBet) {
      case "Home":
        return "bg-primary";
      case "Draw":
        return "bg-secondary";
      case "Away":
        return "bg-info";
      default:
        return "bg-dark";
    }
  };

  const handleClick = () => {
    navigate(`/match/${bet.match_id}`);
  };

  const handleKeyDown = (e: KeyboardEvent<HTMLDivElement>) => {
    if (e.key === "Enter" || e.key === " ") {
      e.preventDefault();
      handleClick();
    }
  };

  return (
    <div
      className="card mb-3 shadow-sm"
      style={{ cursor: "pointer" }}
      onClick={handleClick}
      onKeyDown={handleKeyDown}
      tabIndex={0}
      role="button"
      aria-label={`View details for ${bet.home_team} vs ${bet.away_team}, ${bet.best_bet} at ${bet.odds.toFixed(2)} odds with ${bet.edge_percent.toFixed(1)}% edge`}
    >
      <div className="card-body">
        <div className="d-flex justify-content-between align-items-start mb-2">
          <span className="badge bg-light text-dark">{sportIcon} {bet.league}</span>
          <span className="text-muted small">{formatDateDisplay(bet.kickoff)}</span>
        </div>

        <h5 className="card-title mb-2">
          {bet.home_team} vs {bet.away_team}
        </h5>

        <div className="d-flex flex-wrap gap-2 mb-3">
          <span className={`badge ${getBetOutcomeClass(bet.best_bet)} text-white`}>
            {bet.best_bet} @ {bet.odds.toFixed(2)}
          </span>
          <span className="badge bg-success">Edge: {bet.edge_percent.toFixed(1)}%</span>
        </div>

        <div className="row mb-2">
          <div className="col-6">
            <small className="text-muted d-block">Stake</small>
            <strong>{bet.stake_ron.toFixed(0)} RON</strong>
          </div>
          <div className="col-6">
            <small className="text-muted d-block">Potential Win</small>
            <strong className="text-success">{bet.potential_win_ron.toFixed(0)} RON</strong>
          </div>
        </div>

        <div className="row small text-muted mb-2">
          <div className="col-6">Model: {(bet.model_probability * 100).toFixed(1)}%</div>
          <div className="col-6">Implied: {(bet.implied_probability * 100).toFixed(1)}%</div>
        </div>

        {bet.news_summary && (
          <div className="alert alert-warning py-2 px-3 mb-0 small">
            <i className="bi bi-exclamation-triangle me-1"></i>
            {bet.news_summary}
          </div>
        )}

        {!bet.news_summary && bet.key_factors && bet.key_factors.length > 0 && (
          <div className="alert alert-info py-2 px-3 mb-0 small">
            <i className="bi bi-info-circle me-1"></i>
            {bet.key_factors[0]}
          </div>
        )}
      </div>
    </div>
  );
}

export default ValueBetCard;
