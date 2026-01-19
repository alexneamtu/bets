import { useEffect } from "react";
import { Routes, Route, Link } from "react-router-dom";
import {
  SignedIn,
  SignedOut,
  SignIn,
  UserButton,
  useAuth,
} from "@clerk/clerk-react";
import Dashboard from "./pages/Dashboard";
import MatchResearch from "./pages/MatchResearch";
import ValueBets from "./pages/ValueBets";
import { setTokenGetter } from "./services/api";
import "./App.css";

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
        <nav className="navbar navbar-expand navbar-dark bg-dark px-3">
          <Link to="/" className="navbar-brand">Sports Betting Optimizer</Link>
          <ul className="navbar-nav me-auto">
            <li className="nav-item">
              <Link to="/" className="nav-link">Dashboard</Link>
            </li>
            <li className="nav-item">
              <Link to="/value-bets" className="nav-link">Value Bets</Link>
            </li>
          </ul>
          <UserButton />
        </nav>
        <Routes>
          <Route path="/" element={<Dashboard />} />
          <Route path="/value-bets" element={<ValueBets />} />
          <Route path="/match/:matchId" element={<MatchResearch />} />
        </Routes>
      </SignedIn>
    </div>
  );
}

export default App;
