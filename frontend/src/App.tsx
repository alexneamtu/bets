import { useEffect } from "react";
import { Routes, Route } from "react-router-dom";
import {
  SignedIn,
  SignedOut,
  SignIn,
  UserButton,
  useAuth,
} from "@clerk/clerk-react";
import Dashboard from "./pages/Dashboard";
import MatchResearch from "./pages/MatchResearch";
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
        <nav className="navbar navbar-dark bg-dark px-3">
          <span className="navbar-brand">Sports Betting Optimizer</span>
          <UserButton />
        </nav>
        <Routes>
          <Route path="/" element={<Dashboard />} />
          <Route path="/match/:matchId" element={<MatchResearch />} />
        </Routes>
      </SignedIn>
    </div>
  );
}

export default App;
