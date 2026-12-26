import "@fontsource/poppins/400.css";
import "@fontsource/poppins/500.css";
import "@fontsource/poppins/600.css";
import "@fontsource/poppins/700.css";
import { MotionConfig } from "motion/react";
import { lazy, StrictMode, Suspense, useEffect } from "react";
import { createRoot } from "react-dom/client";
import { BrowserRouter, Navigate, Route, Routes, useLocation } from "react-router-dom";
import { ToastProvider } from "./components/ui.jsx";
import Landing from "./pages/Landing.jsx";
import "./styles.css";

const Auth = lazy(() => import("./pages/Auth.jsx"));
const Tool = lazy(() => import("./pages/Tool.jsx"));

const TITLES = { "/login": "Log in to ClickSafe", "/signup": "Create a ClickSafe account" };

function PageChange() {
  const { pathname, hash } = useLocation();
  useEffect(() => {
    document.title = TITLES[pathname] ?? (pathname.startsWith("/tool") ? "ClickSafe tool" : "ClickSafe: explainable phishing detection");
    const target = hash && document.getElementById(hash.slice(1));
    target ? target.scrollIntoView() : scrollTo(0, 0);
  }, [pathname, hash]);
  return null;
}

createRoot(document.getElementById("root")).render(
  <StrictMode>
    <MotionConfig reducedMotion="user">
      <BrowserRouter basename="/app">
        <ToastProvider>
          <PageChange />
          <Suspense fallback={<p className="boot">Loading ClickSafe</p>}>
            <Routes>
              <Route path="/" element={<Landing />} />
              <Route path="/login" element={<Auth key="login" start="login" />} />
              <Route path="/signup" element={<Auth key="signup" start="signup" />} />
              <Route path="/tool" element={<Navigate to="/tool/analyze" replace />} />
              <Route path="/tool/:view" element={<Tool />} />
              <Route path="*" element={<Navigate to="/" replace />} />
            </Routes>
          </Suspense>
        </ToastProvider>
      </BrowserRouter>
    </MotionConfig>
  </StrictMode>,
);
