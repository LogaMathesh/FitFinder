import React, { Suspense, lazy, useCallback, useEffect, useState } from 'react';
import './App.css';
import { Routes, Route, Navigate, useLocation, useNavigate } from 'react-router-dom';
import {
  UNAUTHORIZED_EVENT,
  apiFetch,
  clearSession,
  getDisplayName,
  getOnboardingStatus,
  hasValidSession,
  markSessionExpired,
  onboardingStatusFrom,
  saveSession,
  sessionTimeLeft,
  setOnboardingStatus,
} from './lib/api';

import Header from './components/Header';
import Footer from './components/Footer';
import ErrorBoundary from './components/ErrorBoundary';
import UsageProvider from './components/UsageProvider';
import ProgressProvider from './components/ProgressProvider';
import { ToastProvider } from './components/Toast';

// Pages are loaded on demand, so a visitor only downloads what they open.
const Home = lazy(() => import('./pages/Home'));
const Lookbook = lazy(() => import('./pages/Lookbook'));
const Dashboard = lazy(() => import('./pages/Dashboard'));
const About = lazy(() => import('./pages/About'));
const Login = lazy(() => import('./pages/Login'));
const Signup = lazy(() => import('./pages/Signup'));
const Upload = lazy(() => import('./pages/Upload'));
const History = lazy(() => import('./pages/History'));
const Profile = lazy(() => import('./pages/Profile'));
const IdeaSearch = lazy(() => import('./pages/IdeaSearch'));
const StyleQuiz = lazy(() => import('./pages/StyleQuiz/StyleQuiz'));
const Chatbot = lazy(() => import('./components/Chatbot'));
const NotFound = lazy(() => import('./pages/NotFound'));

function PageLoading() {
  return (
    <div className="page-loading" role="status">
      <div className="page-loading-dots" aria-hidden="true"><span /><span /><span /></div>
      <span className="visually-hidden">Loading…</span>
    </div>
  );
}

// Sends signed-out visitors to /login and remembers where they were going.
function RequireAuth({ user, children }) {
  const location = useLocation();
  if (!user) {
    return <Navigate to="/login" replace state={{ from: location }} />;
  }
  return children;
}

// Where to go once signed in: the quiz first, then wherever the visitor was headed.
function AfterAuth({ needsOnboarding }) {
  const location = useLocation();
  const from = location.state?.from;
  const target = needsOnboarding
    ? '/onboarding'
    : from && from.pathname !== '/login' && from.pathname !== '/signup'
      ? `${from.pathname}${from.search || ''}`
      : '/';
  return <Navigate to={target} replace />;
}

function App() {
  // `user` is the display name of the signed-in user. It is only set while a
  // non-expired token is stored; the server identifies the user by the token.
  const [user, setUser] = useState(() => (hasValidSession() ? getDisplayName() : null));
  const [onboardingStatus, setOnboardingState] = useState(getOnboardingStatus);
  const navigate = useNavigate();
  const location = useLocation();

  const endSession = useCallback((expired) => {
    clearSession();
    if (expired) markSessionExpired();
    setUser(null);
  }, []);

  useEffect(() => {
    if (!hasValidSession()) {
      clearSession();
    }

    const handleUnauthorized = () => {
      setUser(null);
      navigate('/login', { replace: true });
    };
    // Signing out in another tab signs this tab out too.
    const handleStorage = (event) => {
      if (event.key === 'token' && !event.newValue) setUser(null);
    };

    window.addEventListener(UNAUTHORIZED_EVENT, handleUnauthorized);
    window.addEventListener('storage', handleStorage);
    return () => {
      window.removeEventListener(UNAUTHORIZED_EVENT, handleUnauthorized);
      window.removeEventListener('storage', handleStorage);
    };
  }, [navigate]);

  const updateOnboardingStatus = useCallback((status) => {
    setOnboardingStatus(status);
    setOnboardingState(status);
  }, []);

  // The server's word on the quiz state wins over the copy stored at sign-in.
  useEffect(() => {
    if (!user) return undefined;
    let cancelled = false;
    apiFetch('/profile')
      .then((res) => (res.ok ? res.json() : null))
      .then((data) => {
        if (!cancelled && data?.onboarding_status) updateOnboardingStatus(data.onboarding_status);
      })
      .catch(() => {});
    return () => { cancelled = true; };
  }, [user, updateOnboardingStatus]);

  // End the session when the token expires, instead of on the next failed request.
  useEffect(() => {
    if (!user) return undefined;
    const timer = window.setTimeout(() => {
      endSession(true);
      navigate('/login', { replace: true });
    }, Math.min(sessionTimeLeft(), 2_147_000_000));
    return () => window.clearTimeout(timer);
  }, [user, endSession, navigate]);

  const handleAuth = useCallback((data) => {
    saveSession({ token: data.token, user: data.user });
    updateOnboardingStatus(onboardingStatusFrom(data));
    // The /login and /signup routes now render <AfterAuth>, which navigates.
    setUser(data.user);
  }, [updateOnboardingStatus]);

  const handleLogout = useCallback(() => {
    endSession(false);
  }, [endSession]);

  const needsOnboarding = Boolean(user) && onboardingStatus === 'pending';
  const quizSkipped = Boolean(user) && onboardingStatus === 'skipped';
  const guard = (element) => <RequireAuth user={user}>{element}</RequireAuth>;

  return (
    <ToastProvider>
      <ProgressProvider key={user || 'signed-out'} user={user}>
        <div className="app">
          <Header user={user} handleLogout={handleLogout} />

          <main id="main-content">
            <ErrorBoundary resetKey={location.pathname}>
              <UsageProvider key={user || 'signed-out'} user={user}>
                <Suspense fallback={<PageLoading />}>
                  <Routes>
                    <Route
                      path="/"
                      element={user ? <Dashboard user={user} quizSkipped={quizSkipped} /> : <Home user={user} />}
                    />
                    <Route path="/about" element={<About />} />

                    <Route
                      path="/login"
                      element={user ? <AfterAuth needsOnboarding={needsOnboarding} /> : <Login onLogin={handleAuth} />}
                    />
                    <Route
                      path="/signup"
                      element={user ? <AfterAuth needsOnboarding={needsOnboarding} /> : <Signup onSignup={handleAuth} />}
                    />

                    <Route path="/upload" element={guard(<Upload />)} />
                    <Route path="/history" element={guard(<History username={user} />)} />
                    <Route path="/lookbook" element={guard(<Lookbook />)} />
                    <Route path="/profile" element={guard(<Profile username={user} quizSkipped={quizSkipped} />)} />
                    <Route
                      path="/onboarding"
                      element={guard(
                        <StyleQuiz
                          username={user}
                          onboardingStatus={onboardingStatus}
                          onStatusChange={updateOnboardingStatus}
                        />,
                      )}
                    />
                    <Route path="/chatbot" element={guard(<Chatbot currentUser={{ id: user }} />)} />
                    <Route path="/idea-search" element={guard(<IdeaSearch />)} />
                    <Route path="/idea-search/recreate" element={guard(<IdeaSearch />)} />
                    <Route path="*" element={<NotFound />} />
                  </Routes>
                </Suspense>
              </UsageProvider>
            </ErrorBoundary>
          </main>

          <Footer />
        </div>
      </ProgressProvider>
    </ToastProvider>
  );
}

export default App;
