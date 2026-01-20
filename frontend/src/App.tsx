import { useEffect, useCallback, useState } from "react";
import { Routes, Route, Link, useLocation } from "react-router-dom";
import {
  SignedIn,
  SignedOut,
  SignIn,
  UserButton,
  useAuth,
} from "@clerk/clerk-react";
import HomePage from "./pages/HomePage";
import TrackRecordPage from "./pages/TrackRecordPage";
import MatchExplorer from "./pages/MatchExplorer";
import MatchResearch from "./pages/MatchResearch";
import ValueBets from "./pages/ValueBets";
import { setTokenGetter } from "./services/api";
import { ScraperProvider, useScraper } from "./contexts/ScraperContext";
import "./App.css";

// Navbar component with scraper indicator
function Navbar() {
  const { scraperState } = useScraper();
  const location = useLocation();

  const isActive = (path: string) => location.pathname === path;

  return (
    <nav className="navbar navbar-expand navbar-dark bg-dark px-3">
      <Link to="/" className="navbar-brand">Betting Optimizer</Link>
      <ul className="navbar-nav me-auto">
        <li className="nav-item">
          <Link
            to="/"
            className={`nav-link ${isActive("/") ? "active" : ""}`}
          >
            Today&apos;s Picks
          </Link>
        </li>
        <li className="nav-item">
          <Link
            to="/track-record"
            className={`nav-link ${isActive("/track-record") ? "active" : ""}`}
          >
            Track Record
          </Link>
        </li>
        <li className="nav-item">
          <Link
            to="/matches"
            className={`nav-link ${isActive("/matches") ? "active" : ""}`}
          >
            Matches
          </Link>
        </li>
        <li className="nav-item">
          <Link
            to="/value-bets"
            className={`nav-link ${isActive("/value-bets") ? "active" : ""}`}
          >
            Value Bets
          </Link>
        </li>
      </ul>
      {/* Global scraper indicator */}
      {scraperState.isRunning && (
        <div className="d-flex align-items-center me-3">
          <span className="spinner-border spinner-border-sm text-light me-2" role="status" />
          <span className="text-light small">
            Scraping... {scraperState.progress}%
          </span>
        </div>
      )}
      <UserButton />
    </nav>
  );
}

// Main app content wrapped with scraper provider
function AppContent() {
  const [refreshKey, setRefreshKey] = useState(0);

  const handleScraperComplete = useCallback(() => {
    // Trigger refresh of data when scraper completes
    setRefreshKey((k) => k + 1);
  }, []);

  return (
    <ScraperProvider onScraperComplete={handleScraperComplete}>
      <Navbar />
      <Routes>
        <Route path="/" element={<HomePage key={refreshKey} />} />
        <Route path="/track-record" element={<TrackRecordPage />} />
        <Route path="/matches" element={<MatchExplorer />} />
        <Route path="/value-bets" element={<ValueBets key={refreshKey} />} />
        <Route path="/match/:matchId" element={<MatchResearch />} />
      </Routes>
    </ScraperProvider>
  );
}

function App() {
  const { getToken } = useAuth();

  useEffect(() => {
    setTokenGetter(getToken);
  }, [getToken]);

  return (
    <div className="App">
      <SignedOut>
        <div className="d-flex justify-content-center align-items-center min-vh-100">
          <SignIn />
        </div>
      </SignedOut>
      <SignedIn>
        <AppContent />
      </SignedIn>
    </div>
  );
}

export default App;
