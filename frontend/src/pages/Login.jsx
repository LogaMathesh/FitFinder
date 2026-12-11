import React, { useState } from 'react';
import { Link } from 'react-router-dom';
import { Helmet } from 'react-helmet-async';
import { LogIn } from 'lucide-react';
import './Auth.css';
import { apiUrl, consumeSessionExpired } from '../lib/api';
import { startGoogleSignIn, useOAuthReturn } from '../lib/oauth';
import GoogleMark from '../components/GoogleMark';

export default function Login({ onLogin }) {
  const [username, setUsername] = useState('');
  const [password, setPassword] = useState('');
  const [message, setMessage] = useState(null); // { kind: 'error' | 'info', text }
  const [isLoading, setIsLoading] = useState(false);
  const [expired] = useState(consumeSessionExpired);
  const oauth = useOAuthReturn(onLogin);
  const busy = isLoading || oauth.pending;

  const handleLogin = async (e) => {
    e.preventDefault();
    if (busy) return;
    setIsLoading(true);
    setMessage(null);

    try {
      const res = await fetch(apiUrl('/login'), {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ username: username.trim(), password }),
      });
      const data = await res.json().catch(() => ({}));
      if (res.ok) {
        // Stay disabled: the app navigates away as soon as the session is saved.
        onLogin(data);
        return;
      }
      setMessage({ kind: 'error', text: data.error || 'Login failed. Please try again.' });
    } catch {
      setMessage({ kind: 'error', text: "Can't reach the server. Check your connection and try again." });
    }
    setIsLoading(false);
  };

  const handleGoogleLogin = () => {
    setIsLoading(true);
    setMessage(null);
    startGoogleSignIn('login');
  };

  const shown = message
    || (oauth.error && { kind: 'error', text: oauth.error })
    || (expired && { kind: 'info', text: 'Your session expired. Please sign in again.' });

  return (
    <form onSubmit={handleLogin} className="auth-card" noValidate={false}>
      <Helmet>
        <title>Login | FitFinder</title>
        <meta
          name="description"
          content="Login to FitFinder to access your AI-powered wardrobe, outfit history, and personalized fashion recommendations."
        />
      </Helmet>
      <span className="auth-card-kicker">FitFinder</span>
      <h1>Welcome back</h1>
      <p className="auth-card-lead">Sign in to pick up your style streak.</p>

      <div className="auth-field">
        <label htmlFor="login-username">Username</label>
        <input
          id="login-username"
          type="text"
          autoComplete="username"
          value={username}
          onChange={(e) => setUsername(e.target.value)}
          required
          disabled={busy}
        />
      </div>

      <div className="auth-field">
        <label htmlFor="login-password">Password</label>
        <input
          id="login-password"
          type="password"
          autoComplete="current-password"
          value={password}
          onChange={(e) => setPassword(e.target.value)}
          required
          disabled={busy}
        />
      </div>

      <button type="submit" className="auth-submit" disabled={busy}>
        <LogIn size={18} aria-hidden="true" />
        {busy ? 'Signing in…' : 'Sign in'}
      </button>

      <div className="auth-divider" aria-hidden="true"><span>or</span></div>

      <button type="button" className="auth-google" onClick={handleGoogleLogin} disabled={busy}>
        <GoogleMark />
        Continue with Google
      </button>

      {shown && (
        <p className={`auth-message ${shown.kind}`} role={shown.kind === 'error' ? 'alert' : 'status'}>
          {shown.text}
        </p>
      )}

      <p className="auth-switch">
        New to FitFinder? <Link to="/signup">Create an account</Link>
      </p>
    </form>
  );
}
