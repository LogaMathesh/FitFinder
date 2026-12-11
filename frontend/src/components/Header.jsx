import React, { useEffect, useState } from 'react';
import {
  History,
  LayoutGrid,
  LogIn,
  LogOut,
  Menu,
  MessageCircle,
  Sparkles,
  UploadCloud,
  User,
  UserPlus,
  X,
} from 'lucide-react';

import { Link, NavLink, useLocation, useNavigate } from 'react-router-dom';
import { useProgress } from '../lib/progress';

import './Header.css';

function StreakChip() {
  const { progress } = useProgress();
  if (!progress) return null;
  const { streak, today_done: todayDone, level } = progress;
  const label = streak > 0
    ? `${streak}-day streak${todayDone ? '' : ', do something stylish today to keep it'}. Level ${level}.`
    : `No streak yet. Level ${level}.`;
  return (
    <Link
      to="/profile#progress"
      className={`streak-chip${todayDone ? ' lit' : ''}`}
      aria-label={label}
      title={label}
    >
      <span aria-hidden="true">🔥</span>
      <span aria-hidden="true">{streak}</span>
    </Link>
  );
}

export default function Header({ user, handleLogout }) {
  const [menuOpen, setMenuOpen] = useState(false);

  const navigate = useNavigate();
  const location = useLocation();

  // Close the mobile menu after any navigation.
  useEffect(() => {
    setMenuOpen(false);
  }, [location.pathname]);

  const logout = () => {
    handleLogout();
    navigate('/');
    setMenuOpen(false);
  };

  const navItems = user
    ? [
        { path: '/profile', label: 'Profile', icon: User },
        { path: '/upload', label: 'Upload', icon: UploadCloud },
        { path: '/history', label: 'History', icon: History },
        { path: '/lookbook', label: 'Lookbook', icon: LayoutGrid },
        { path: '/chatbot', label: 'Chatbot', icon: MessageCircle },
        { path: '/idea-search', label: 'Dress Ideas', icon: Sparkles },
      ]
    : [
        { path: '/login', label: 'Login', icon: LogIn, variant: 'outline' },
        { path: '/signup', label: 'Signup', icon: UserPlus, variant: 'primary' },
      ];

  return (
    <header className="header">
      <Link className="brand-button" to="/" aria-label="FitFinder home">
        <span className="brand-mark">
          <img src="/fitfinder-logo.svg" alt="" aria-hidden="true" />
        </span>

        <span className="brand-text">
          <span className="app-title">FitFinder</span>
          <span className="app-subtitle">AI wardrobe studio</span>
        </span>
      </Link>

      {user && <StreakChip />}

      <button
        type="button"
        className="menu-toggle"
        onClick={() => setMenuOpen((open) => !open)}
        aria-label={menuOpen ? 'Close navigation menu' : 'Open navigation menu'}
        aria-expanded={menuOpen}
        aria-controls="main-nav"
      >
        {menuOpen ? <X size={22} /> : <Menu size={22} />}
      </button>

      <nav
        id="main-nav"
        className={`nav-panel ${menuOpen ? 'open' : ''}`}
        aria-label="Main navigation"
      >
        <div className="auth-buttons">
          {navItems.map((item) => {
            const Icon = item.icon;
            return (
              <NavLink
                key={item.path}
                to={item.path}
                className={({ isActive }) => `btn ${
                  item.variant ? `btn-${item.variant}` : 'btn-gradient'
                }${isActive ? ' active' : ''}`}
              >
                <Icon size={17} aria-hidden="true" />
                <span>{item.label}</span>
              </NavLink>
            );
          })}

          {user && (
            <button type="button" className="btn btn-danger" onClick={logout}>
              <LogOut size={17} aria-hidden="true" />
              <span>Logout</span>
            </button>
          )}
        </div>
      </nav>
    </header>
  );
}
