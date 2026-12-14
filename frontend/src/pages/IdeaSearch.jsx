import React, { useState } from 'react';
import { NavLink, useLocation } from 'react-router-dom';
import './IdeaSearch.css';
import { apiFetch } from '../lib/api';
import { describeFailure, readJson, shortWait, usageLevel, useUsage } from '../lib/usage';
import { Helmet } from "react-helmet-async";
import { Shirt, Sparkles } from 'lucide-react';
import IdeaResultCard from './IdeaResultCard';
import RecreateLook from './RecreateLook';

const MAX_IDEA_LENGTH = 500;
const RECREATE_PATH = '/idea-search/recreate';

// Dress Ideas: two ways to find something to buy, as tabs with their own URLs.
export default function IdeaSearch() {
  const { pathname } = useLocation();
  const recreate = pathname.startsWith(RECREATE_PATH);

  return (
    <div className="idea-search-container">
      <Helmet>
        <title>AI Outfit Ideas & Fashion Recommendations | FitFinder</title>
        <meta
          name="description"
          content="Get AI-generated outfit ideas for any occasion, or recreate the look of your favourite character or celebrity."
        />
        <meta
          name="keywords"
          content="outfit ideas, fashion recommendations, recreate a look, character outfits, celebrity style, party outfits"
        />
      </Helmet>

      <nav className="idea-tabs" aria-label="Ways to find a look">
        <NavLink to="/idea-search" end className={({ isActive }) => `idea-tab${isActive ? ' active' : ''}`}>
          <Sparkles size={17} aria-hidden="true" /> Describe an occasion
        </NavLink>
        <NavLink to={RECREATE_PATH} className={({ isActive }) => `idea-tab${isActive ? ' active' : ''}`}>
          <Shirt size={17} aria-hidden="true" /> Recreate a look <span className="idea-tab-new">New</span>
        </NavLink>
      </nav>

      {recreate ? <RecreateLook /> : <OccasionSearch />}
    </div>
  );
}

function OccasionSearch() {
  const [idea, setIdea] = useState('');
  const [loading, setLoading] = useState(false);
  const [results, setResults] = useState([]);
  const [searchId, setSearchId] = useState(0);
  const [queryUsed, setQueryUsed] = useState('');
  // { kind: 'error' | 'limit' | 'empty', text }
  const [notice, setNotice] = useState(null);
  const { usage, secondsToReset, outOfCredits, checking, applyUsage } = useUsage('idea_search');

  const handleSearch = async (e) => {
    e.preventDefault();
    if (!idea.trim() || loading || outOfCredits) return;

    setLoading(true);
    setResults([]);
    setNotice(null);
    setQueryUsed('');

    try {
      const response = await apiFetch('/search-ideas', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ idea })
      });

      const data = await readJson(response);
      applyUsage(data.usage);

      if (response.ok) {
        const found = data.results || [];
        setResults(found);
        setSearchId((id) => id + 1);
        setQueryUsed(data.query_used || '');
        if (found.length === 0) {
          setNotice({ kind: 'empty', text: 'No matches found, try describing it differently.' });
        }
      } else {
        setNotice({
          kind: response.status === 429 ? 'limit' : 'error',
          text: describeFailure(response, data),
        });
      }
    } catch {
      setNotice({ kind: 'error', text: describeFailure(null) });
    } finally {
      setLoading(false);
    }
  };

  return (
    <>
      <h2>✨ Magic Dress Idea Search</h2>
      <p className="idea-subtitle">Describe your dream outfit in plain words, and our AI will track it down online.</p>

      <form onSubmit={handleSearch} className="idea-form">
        <label htmlFor="idea-text" className="idea-label">What are you looking for?</label>
        <textarea
          id="idea-text"
          value={idea}
          onChange={(e) => setIdea(e.target.value)}
          placeholder="e.g., A flowy emerald green dress for a winter formal gala"
          rows={3}
          maxLength={MAX_IDEA_LENGTH}
          aria-describedby="idea-count"
        />
        <span id="idea-count" className="idea-count">{idea.length}/{MAX_IDEA_LENGTH}</span>
        <button type="submit" disabled={loading || outOfCredits || !idea.trim()} className="search-btn">
          {loading
            ? 'Searching the web...'
            : outOfCredits
              ? `Try again in ${shortWait(secondsToReset)}`
              : 'Find Matches'}
        </button>
      </form>

      {usage && (
        <p className={`usage-line ${usageLevel(usage)}`}>
          {usage.remaining} of {usage.limit} searches left
          {secondsToReset !== null && usage.remaining < usage.limit && (
            <> · next in {shortWait(secondsToReset)}</>
          )}
        </p>
      )}
      {checking && <p className="usage-line checking">Checking credits…</p>}

      {notice && <div className={`notice-box ${notice.kind}`}>{notice.text}</div>}

      {queryUsed && (
        <div className="query-box">
          <strong>AI actively searched for: </strong> "{queryUsed}"
        </div>
      )}

      {loading && <div className="spinner idea-spinner" />}

      {results.length > 0 && (
        <div className="idea-results">
          {results.map((item, idx) => (
            <IdeaResultCard key={`${searchId}-${idx}`} item={item} />
          ))}
        </div>
      )}
    </>
  );
}
