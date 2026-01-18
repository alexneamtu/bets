import { useEffect } from "react";
import {
  SignedIn,
  SignedOut,
  SignIn,
  UserButton,
  useAuth,
} from "@clerk/clerk-react";
import Dashboard from "./pages/Dashboard";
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
        <Dashboard />
      </SignedIn>
    </div>
  );
}

export default App;
