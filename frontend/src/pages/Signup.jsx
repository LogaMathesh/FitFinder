import React, { useState } from 'react';
import { Link } from 'react-router-dom';
import { Helmet } from 'react-helmet-async';
import { UserPlus } from 'lucide-react';
import './Auth.css';
import { apiUrl } from '../lib/api';
import { startGoogleSignIn, useOAuthReturn } from '../lib/oauth';
import GoogleMark from '../components/GoogleMark';

const MIN_PASSWORD_LENGTH = 8;

export default function Signup({ onSignup }) {
  const [username, setUsername] = useState('');
  const [password, setPassword] = useState('');
  const [message, setMessage] = useState('');
  const [isLoading, setIsLoading] = useState(false);
  const oauth = useOAuthReturn(onSignup);
  const busy = isLoading || oauth.pending;

  const handleSignup = async (e) => {
    e.preventDefault();
    if (busy) return;
    if (password.length < MIN_PASSWORD_LENGTH) {
      setMessage(`Use at least ${MIN_PASSWORD_LENGTH} characters for your password.`);
      return;
    }
    setIsLoading(true);
    setMessage('');

    try {
      const res = await fetch(apiUrl('/signup'), {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ username: username.trim(), password }),
      });
      const data = await res.json().catch(() => ({}));
      if (res.ok) {
        // Stay disabled: the app moves straight on to the style quiz.
        onSignup(data);
        return;
      }
      setMessage(data.error || 'Signup failed. Please try again.');
    } catch {
      setMessage("Can't reach the server. Check your connection and try again.");
    }
    setIsLoading(false);
  };

  const handleGoogleSignup = () => {
    setIsLoading(true);
    setMessage('');
    startGoogleSignIn('signup');
  };

  const error = message || oauth.error;

  return (
    <form onSubmit={handleSignup} className="auth-card">
      <Helmet>
        <title>Create Your FitFinder Account</title>
        <meta
          name="description"
          content="Sign up for FitFinder and start receiving personalized AI outfit recommendations and wardrobe insights."
        />
      </Helmet>
      <span className="auth-card-kicker">Join FitFinder</span>
      <h1>Create your account</h1>
      <p className="auth-card-lead">Then a 2-minute style quiz tunes everything to your taste.</p>

      <div className="auth-field">
        <label htmlFor="signup-username">Username</label>
        <input
          id="signup-username"
          type="text"
          autoComplete="username"
          value={username}
          onChange={(e) => setUsername(e.target.value)}
          required
          maxLength={255}
          disabled={busy}
        />
      </div>

      <div className="auth-field">
        <label htmlFor="signup-password">Password</label>
        <input
          id="signup-password"
          type="password"
          autoComplete="new-password"
          value={password}
          onChange={(e) => setPassword(e.target.value)}
          required
          minLength={MIN_PASSWORD_LENGTH}
          aria-describedby="signup-password-hint"
          disabled={busy}
        />
        <p id="signup-password-hint" className="auth-field-hint">At least {MIN_PASSWORD_LENGTH} characters.</p>
      </div>

      <button type="submit" className="auth-submit" disabled={busy}>
        <UserPlus size={18} aria-hidden="true" />
        {busy ? 'Creating account…' : 'Create account'}
      </button>

      <div className="auth-divider" aria-hidden="true"><span>or</span></div>

      <button type="button" className="auth-google" onClick={handleGoogleSignup} disabled={busy}>
        <GoogleMark />
        Continue with Google
      </button>

      {error && <p className="auth-message error" role="alert">{error}</p>}

      <p className="auth-switch">
        Already have an account? <Link to="/login">Sign in</Link>
      </p>
    </form>
  );
}
