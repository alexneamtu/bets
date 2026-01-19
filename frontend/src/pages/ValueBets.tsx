import { useEffect, useState } from "react";
import { fetchValueBets, fetchMatches } from "../services/api";
import ValueBetCard from "../components/ValueBetCard";
import MatchCard from "../components/MatchCard";
import type { ValueBet, Match } from "../types";

type TabType = "value" | "all";

function ValueBets() {
  const [activeTab, setActiveTab] = useState<TabType>("value");
  const [valueBets, setValueBets] = useState<ValueBet[]>([]);
  const [allMatches, setAllMatches] = useState<Match[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [stats, setStats] = useState({ totalAnalyzed: 0, budget: 0, threshold: 0 });

  useEffect(() => {
    loadData();
  }, []);

  const loadData = async () => {
    setLoading(true);
    setError(null);
    try {
      const [valueResponse, matchesResponse] = await Promise.all([
        fetchValueBets(),
        fetchMatches(),
      ]);
      setValueBets(valueResponse.value_bets);
      setAllMatches(matchesResponse);
      setStats({
        totalAnalyzed: valueResponse.total_matches_analyzed,
        budget: valueResponse.daily_budget_ron,
        threshold: valueResponse.min_edge_threshold,
      });
    } catch (err) {
      setError("Failed to load data. Make sure the backend server is running.");
      console.error(err);
    } finally {
      setLoading(false);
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
      <header className="mb-4">
        <h1 className="display-5">Value Bets</h1>
        <p className="lead text-muted">
          Top betting opportunities with positive expected value
        </p>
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
      ) : (
        <div>
          {allMatches.map((match) => (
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

export default ValueBets;
