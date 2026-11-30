import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import { BrowserRouter, Link, Route, Routes } from "react-router-dom";
import { Home } from "./pages/Home";
import { TrackPage } from "./pages/TrackPage";
import "./styles.css";
import "./dashboard.css";

function App() {
  return (
    <>
      <nav className="nav">
        <Link to="/" className="brand">
          <span className="brand-mark" />
          The Perfect Lap
        </Link>
        <a className="muted small" href="https://github.com/Joshua-Lynch/ThePerfectLap-SeniorProject">
          GitHub
        </a>
      </nav>
      <main>
        <Routes>
          <Route path="/" element={<Home />} />
          <Route path="/:year/:slug" element={<TrackPage />} />
        </Routes>
      </main>
      <footer className="footer muted small">
        Data from Formula 1 live timing via FastF1. Not affiliated with Formula 1.
      </footer>
    </>
  );
}

createRoot(document.getElementById("root")!).render(
  <StrictMode>
    <BrowserRouter basename={import.meta.env.BASE_URL}>
      <App />
    </BrowserRouter>
  </StrictMode>,
);
