-- PostgreSQL schema for Sports Betting Optimizer

-- Leagues table
CREATE TABLE leagues (
    id SERIAL PRIMARY KEY,
    name VARCHAR(100) NOT NULL UNIQUE,
    country VARCHAR(50) NOT NULL,
    avg_goals_per_match DECIMAL(3,2) DEFAULT 2.7,
    home_advantage DECIMAL(3,2) DEFAULT 1.3,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- Teams table
CREATE TABLE teams (
    id SERIAL PRIMARY KEY,
    name VARCHAR(100) NOT NULL,
    league_id INTEGER REFERENCES leagues(id),
    attack_rating DECIMAL(4,3) DEFAULT 1.0,
    defense_rating DECIMAL(4,3) DEFAULT 1.0,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    UNIQUE(name, league_id)
);

-- Matches table
CREATE TABLE matches (
    id SERIAL PRIMARY KEY,
    league_id INTEGER REFERENCES leagues(id),
    home_team_id INTEGER REFERENCES teams(id),
    away_team_id INTEGER REFERENCES teams(id),
    kickoff TIMESTAMP NOT NULL,
    home_goals INTEGER,  -- NULL before match completion
    away_goals INTEGER,  -- NULL before match completion
    status VARCHAR(20) DEFAULT 'scheduled',  -- scheduled, live, completed, cancelled
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT different_teams CHECK (home_team_id != away_team_id)
);

-- Index for fast match lookups
CREATE INDEX idx_matches_kickoff ON matches(kickoff);
CREATE INDEX idx_matches_status ON matches(status);

-- Odds table (historical odds tracking)
CREATE TABLE odds (
    id SERIAL PRIMARY KEY,
    match_id INTEGER REFERENCES matches(id) ON DELETE CASCADE,
    bookmaker VARCHAR(50) NOT NULL,
    home_win_odds DECIMAL(5,2) NOT NULL CHECK (home_win_odds > 1.0),
    draw_odds DECIMAL(5,2) NOT NULL CHECK (draw_odds > 1.0),
    away_win_odds DECIMAL(5,2) NOT NULL CHECK (away_win_odds > 1.0),
    scraped_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    UNIQUE(match_id, bookmaker, scraped_at)
);

-- Index for odds lookups
CREATE INDEX idx_odds_match ON odds(match_id);

-- Predictions table (track model predictions)
CREATE TABLE predictions (
    id SERIAL PRIMARY KEY,
    match_id INTEGER REFERENCES matches(id) ON DELETE CASCADE,
    model_version VARCHAR(50) NOT NULL,
    home_win_prob DECIMAL(5,4) NOT NULL CHECK (home_win_prob BETWEEN 0 AND 1),
    draw_prob DECIMAL(5,4) NOT NULL CHECK (draw_prob BETWEEN 0 AND 1),
    away_win_prob DECIMAL(5,4) NOT NULL CHECK (away_win_prob BETWEEN 0 AND 1),
    expected_home_goals DECIMAL(4,2) NOT NULL,
    expected_away_goals DECIMAL(4,2) NOT NULL,
    predicted_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT valid_probabilities CHECK (
        ABS(home_win_prob + draw_prob + away_win_prob - 1.0) < 0.01
    )
);

-- Index for predictions
CREATE INDEX idx_predictions_match ON predictions(match_id);

-- Bets table (optional: for tracking user bets)
CREATE TABLE bets (
    id SERIAL PRIMARY KEY,
    match_id INTEGER REFERENCES matches(id) ON DELETE CASCADE,
    outcome VARCHAR(20) NOT NULL,  -- home_win, draw, away_win
    stake DECIMAL(10,2) NOT NULL CHECK (stake > 0),
    odds DECIMAL(5,2) NOT NULL CHECK (odds > 1.0),
    expected_value DECIMAL(10,2),
    kelly_fraction DECIMAL(5,4),
    recommendation VARCHAR(20),  -- BET, CONSIDER, SKIP
    placed_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    result VARCHAR(20),  -- win, loss, push, pending
    profit_loss DECIMAL(10,2)
);

-- Index for bet tracking
CREATE INDEX idx_bets_placed_at ON bets(placed_at);
CREATE INDEX idx_bets_match ON bets(match_id);

-- Team form tracking (last 5 matches)
CREATE TABLE team_form (
    id SERIAL PRIMARY KEY,
    team_id INTEGER REFERENCES teams(id) ON DELETE CASCADE,
    match_id INTEGER REFERENCES matches(id) ON DELETE CASCADE,
    points INTEGER CHECK (points IN (0, 1, 3)),  -- 0=loss, 1=draw, 3=win
    goals_for INTEGER NOT NULL,
    goals_against INTEGER NOT NULL,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- Index for form calculation
CREATE INDEX idx_team_form_team ON team_form(team_id, created_at DESC);

-- Update triggers for timestamps
CREATE OR REPLACE FUNCTION update_updated_at_column()
RETURNS TRIGGER AS $$
BEGIN
    NEW.updated_at = CURRENT_TIMESTAMP;
    RETURN NEW;
END;
$$ language 'plpgsql';

CREATE TRIGGER update_leagues_updated_at BEFORE UPDATE ON leagues
    FOR EACH ROW EXECUTE FUNCTION update_updated_at_column();

CREATE TRIGGER update_teams_updated_at BEFORE UPDATE ON teams
    FOR EACH ROW EXECUTE FUNCTION update_updated_at_column();

CREATE TRIGGER update_matches_updated_at BEFORE UPDATE ON matches
    FOR EACH ROW EXECUTE FUNCTION update_updated_at_column();
