import { useState } from 'react';
import PropTypes from 'prop-types';
import ValueBadge from './ValueBadge';
import { analyzeMatch } from '../services/api';

function MatchCard({ match }) {
  const [analysis, setAnalysis] = useState(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState(null);
  const [showAnalysis, setShowAnalysis] = useState(false);

  const handleAnalyze = async () => {
    setLoading(true);
    setError(null);
    try {
      const result = await analyzeMatch(match.id);
      setAnalysis(result);
      setShowAnalysis(true);
    } catch (err) {
      setError('Failed to analyze match. Please try again.');
      console.error(err);
    } finally {
      setLoading(false);
    }
  };

  const formatKickoff = (kickoffStr) => {
    try {
      const date = new Date(kickoffStr);
      return date.toLocaleString('en-US', {
        month: 'short',
        day: 'numeric',
        hour: '2-digit',
        minute: '2-digit',
      });
    } catch {
      return kickoffStr;
    }
  };

  const getRecommendationClass = (advice) => {
    switch (advice) {
      case 'BET':
        return 'text-success fw-bold';
      case 'CONSIDER':
        return 'text-warning fw-bold';
      case 'SKIP':
        return 'text-danger';
      default:
        return '';
    }
  };

  return (
    <div className="card mb-3 shadow-sm">
      <div className="card-body">
        <div className="row align-items-center">
          <div className="col-md-5">
            <h5 className="card-title mb-1">{match.home_team}</h5>
            <small className="text-muted">vs</small>
            <h5 className="card-title mt-1">{match.away_team}</h5>
            <small className="text-muted">
              {formatKickoff(match.kickoff)} • {match.league}
            </small>
          </div>

          <div className="col-md-4">
            <div className="d-flex justify-content-around align-items-center">
              <div className="text-center">
                <small className="text-muted d-block">1</small>
                <strong>{match.odds['1'].toFixed(2)}</strong>
              </div>
              <div className="text-center">
                <small className="text-muted d-block">X</small>
                <strong>{match.odds.X.toFixed(2)}</strong>
              </div>
              <div className="text-center">
                <small className="text-muted d-block">2</small>
                <strong>{match.odds['2'].toFixed(2)}</strong>
              </div>
            </div>
          </div>

          <div className="col-md-3 text-end">
            <button
              className="btn btn-primary btn-sm"
              onClick={handleAnalyze}
              disabled={loading}
            >
              {loading ? (
                <>
                  <span className="spinner-border spinner-border-sm me-2" />
                  Analyzing...
                </>
              ) : (
                'Analyze'
              )}
            </button>
          </div>
        </div>

        {error && (
          <div className="alert alert-danger mt-3 mb-0" role="alert">
            {error}
          </div>
        )}

        {showAnalysis && analysis && (
          <div className="mt-3 pt-3 border-top">
            <div className="row">
              <div className="col-md-6">
                <h6 className="mb-2">
                  Expected Score
                  <ValueBadge
                    ev={analysis.recommendation.ev}
                    edgePercentage={analysis.recommendation.edge_percentage}
                  />
                </h6>
                <p className="mb-2">
                  <strong>{analysis.prediction.expected_score}</strong>
                </p>
                <small className="text-muted">
                  Probabilities: {(analysis.prediction.probabilities.home_win * 100).toFixed(1)}% /{' '}
                  {(analysis.prediction.probabilities.draw * 100).toFixed(1)}% /{' '}
                  {(analysis.prediction.probabilities.away_win * 100).toFixed(1)}%
                </small>
              </div>

              <div className="col-md-6">
                <h6 className="mb-2">Recommendation</h6>
                <p className={`mb-2 ${getRecommendationClass(analysis.recommendation.advice)}`}>
                  {analysis.recommendation.advice} {analysis.recommendation.outcome}
                </p>
                {analysis.recommendation.ev > 0 && (
                  <div>
                    <small className="text-muted d-block">
                      Edge: {analysis.recommendation.edge_percentage.toFixed(2)}%
                    </small>
                    <small className="text-muted d-block">
                      Suggested bet: ${analysis.recommendation.recommended_bet.toFixed(2)}
                    </small>
                    <small className="text-muted d-block">
                      Confidence: {analysis.recommendation.confidence}
                    </small>
                  </div>
                )}
              </div>
            </div>

            {analysis.sentiment && (
              <div className="mt-2">
                <small className="text-muted">
                  Sentiment: {analysis.sentiment.interpretation} ({analysis.sentiment.score.toFixed(2)})
                </small>
              </div>
            )}
          </div>
        )}
      </div>
    </div>
  );
}

MatchCard.propTypes = {
  match: PropTypes.shape({
    id: PropTypes.number.isRequired,
    home_team: PropTypes.string.isRequired,
    away_team: PropTypes.string.isRequired,
    odds: PropTypes.shape({
      '1': PropTypes.number.isRequired,
      X: PropTypes.number.isRequired,
      '2': PropTypes.number.isRequired,
    }).isRequired,
    kickoff: PropTypes.string.isRequired,
    league: PropTypes.string,
  }).isRequired,
};

export default MatchCard;
