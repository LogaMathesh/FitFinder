import React, { useCallback, useState, useEffect } from 'react';
import './Profile.css';
import { apiFetch } from '../lib/api';
import { BadgeIndianRupee, Ruler, Save, Shirt, Sparkles, User } from 'lucide-react';
import { Helmet } from "react-helmet-async";
import { EMPTY_PREFERENCES, MAX_SELECTIONS, PREFERENCE_QUESTIONS } from '../lib/preferences';

export default function Profile({ username }) {
  const [profile, setProfile] = useState({
    gender: '',
    budget_level: '',
    sizes: '',
    style_preferences: '',
    preferences: EMPTY_PREFERENCES,
  });
  const [loading, setLoading] = useState(false);
  const [loadState, setLoadState] = useState('loading'); // loading | ready | error
  const [message, setMessage] = useState(null); // { kind, text }

  const fetchProfile = useCallback(async () => {
    setLoadState('loading');
    try {
      const response = await apiFetch('/profile');
      if (!response.ok) throw new Error('profile');
      const data = await response.json();
      setProfile((current) => ({
        ...current,
        ...data,
        preferences: { ...EMPTY_PREFERENCES, ...(data.preferences || {}) },
      }));
      setLoadState('ready');
    } catch {
      setLoadState('error');
    }
  }, []);

  useEffect(() => {
    if (username) fetchProfile();
  }, [username, fetchProfile]);

  const handleChange = (e) => {
    setProfile({
      ...profile,
      [e.target.name]: e.target.value
    });
  };

  const handlePreferenceToggle = (field, option) => {
    setProfile((current) => {
      const selected = current.preferences?.[field] || [];
      const next = selected.includes(option)
        ? selected.filter((item) => item !== option)
        : selected.length < MAX_SELECTIONS ? [...selected, option] : selected;
      return {
        ...current,
        preferences: { ...current.preferences, [field]: next },
      };
    });
  };

  const handleSave = async (e) => {
    e.preventDefault();
    // Never save before the stored profile has loaded: that would overwrite it with blanks.
    if (loadState !== 'ready') return;
    setLoading(true);
    setMessage(null);

    try {
      const response = await apiFetch('/profile', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          gender: profile.gender,
          budget_level: profile.budget_level,
          sizes: profile.sizes,
          style_preferences: profile.style_preferences,
          preferences: profile.preferences,
        }),
      });
      const data = await response.json().catch(() => ({}));
      if (response.ok) {
        setMessage({ kind: 'success', text: 'Profile saved.' });
      } else {
        setMessage({ kind: 'error', text: data.error || "Couldn't save your profile. Please try again." });
      }
    } catch {
      setMessage({ kind: 'error', text: "Can't reach the server. Check your connection and try again." });
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="profile-container">
      <Helmet>
  <title>User Profile | FitFinder</title>
  <meta
    name="description"
    content="Manage your fashion preferences, sizes, style choices, and personalized outfit recommendations."
  />
</Helmet>
      <section className="profile-card">
        <aside className="profile-summary">
          <div className="profile-avatar">
            <User size={30} />
          </div>
          <span className="profile-kicker">Shopping profile</span>
          <h2>{username}</h2>
          <p>Keep your style, fit, and budget updated so recommendations feel more personal.</p>

          <div className="profile-meta">
            <div>
              <Shirt size={17} />
              <span>{profile.gender || 'Gender not set'}</span>
            </div>
            <div>
              <BadgeIndianRupee size={17} />
              <span>{profile.budget_level || 'Budget not set'}</span>
            </div>
            <div>
              <Ruler size={17} />
              <span>{profile.sizes || 'Sizes not set'}</span>
            </div>
            <div>
              <Sparkles size={17} />
              <span>{profile.style_preferences || 'Style not set'}</span>
            </div>
          </div>
        </aside>

        <form onSubmit={handleSave} className="profile-form">
          <div className="profile-form-header">
            <div>
              <span className="profile-kicker">Preferences</span>
              <h3>Style settings</h3>
            </div>
            {message && (
              <div className={`profile-message ${message.kind}`} role={message.kind === 'error' ? 'alert' : 'status'}>
                {message.text}
              </div>
            )}
          </div>

          {loadState === 'error' && (
            <div className="profile-message error" role="alert">
              We couldn't load your profile.{' '}
              <button type="button" className="profile-retry" onClick={fetchProfile}>Try again</button>
            </div>
          )}

          <fieldset className="form-grid" disabled={loadState !== 'ready'}>
            <div className="form-group">
              <label htmlFor="profile-gender">Gender</label>
              <select id="profile-gender" name="gender" value={profile.gender} onChange={handleChange}>
                <option value="">Select gender</option>
                <option value="Female">Female</option>
                <option value="Male">Male</option>
                <option value="Unisex">Unisex</option>
              </select>
            </div>

            <div className="form-group">
              <label htmlFor="profile-budget">Budget Level</label>
              <select id="profile-budget" name="budget_level" value={profile.budget_level} onChange={handleChange}>
                <option value="">Select budget</option>
                <option value="Budget-friendly (Under ₹1500)">Budget-friendly (Under ₹1500)</option>
                <option value="Mid-range (₹1500 - ₹4000)">Mid-range (₹1500 - ₹4000)</option>
                <option value="Premium (₹4000 - ₹10000)">Premium (₹4000 - ₹10000)</option>
                <option value="Luxury (Above ₹10000)">Luxury (Above ₹10000)</option>
              </select>
            </div>

            <div className="form-group">
              <label htmlFor="profile-sizes">Sizes</label>
              <input
                id="profile-sizes"
                maxLength={500}
                type="text"
                name="sizes"
                value={profile.sizes}
                onChange={handleChange}
                placeholder="M, 32, US 8"
              />
            </div>

            <div className="form-group">
              <label htmlFor="profile-style">Style Preferences</label>
              <input
                id="profile-style"
                maxLength={500}
                type="text"
                name="style_preferences"
                value={profile.style_preferences}
                onChange={handleChange}
                placeholder="Minimal, formal, streetwear"
              />
            </div>
          </fieldset>

          <div className="profile-preference-groups">
            <div className="profile-preference-intro">
              <span className="profile-kicker">Personal style</span>
              <p>Update your fashion preferences and outfit goals anytime.</p>
            </div>
            {PREFERENCE_QUESTIONS.map((question) => {
              const selected = profile.preferences?.[question.field] || [];
              return (
                <fieldset className="profile-preference-group" key={question.field}>
                  <legend>{question.title}</legend>
                  <p>{question.description}</p>
                  <div className="profile-preference-options">
                    {question.options.map((option) => {
                      const isSelected = selected.includes(option);
                      const isAtLimit = selected.length >= MAX_SELECTIONS && !isSelected;
                      return (
                        <button
                          key={option}
                          type="button"
                          className={`profile-preference-option${isSelected ? ' selected' : ''}`}
                          onClick={() => handlePreferenceToggle(question.field, option)}
                          aria-pressed={isSelected}
                          disabled={isAtLimit}
                        >
                          {option}
                        </button>
                      );
                    })}
                  </div>
                </fieldset>
              );
            })}
          </div>

          <button type="submit" disabled={loading || loadState !== 'ready'} className="profile-btn">
            <Save size={18} />
            {loading ? 'Saving...' : 'Save Profile'}
          </button>
        </form>
      </section>
    </div>
  );
}
