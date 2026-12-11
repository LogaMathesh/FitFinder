import React, { useState } from 'react';
import './IdeaSearch.css';
import { apiFetch } from '../lib/api';
import { describeFailure, readJson, shortWait, usageLevel, useUsage } from '../lib/usage';
import { Helmet } from "react-helmet-async";
import { Bookmark, ThumbsDown, ThumbsUp } from 'lucide-react';
import { useToast } from '../lib/toast';
import { notifyAwards } from '../lib/progress';

const MAX_IDEA_LENGTH = 500;

export default function IdeaSearch() {
  const [idea, setIdea] = useState('');
  const [loading, setLoading] = useState(false);
  const [results, setResults] = useState([]);
  const [queryUsed, setQueryUsed] = useState('');
  // { kind: 'error' | 'limit' | 'empty', text }
  const [notice, setNotice] = useState(null);
  const { usage, secondsToReset, outOfCredits, checking, applyUsage } = useUsage('idea_search');

  const [interactions, setInteractions] = useState({});
  const { showToast } = useToast();

  const handleSearch = async (e) => {
    e.preventDefault();
    if (!idea.trim() || loading || outOfCredits) return;

    setLoading(true);
    setResults([]);
    setNotice(null);
    setQueryUsed('');
    setInteractions({});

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

  const handleInteraction = async (item, type, index) => {
    const previous = interactions[index];
    if (previous === type) return;
    setInteractions((prev) => ({ ...prev, [index]: type })); // optimistic

    try {
      const res = await apiFetch('/interact', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ item, type }),
      });
      if (!res.ok) throw new Error('interact');
      const data = await res.json().catch(() => ({}));
      notifyAwards(data.awards);
      if (type === 'save') showToast('Saved for later.', { kind: 'success' });
    } catch {
      setInteractions((prev) => ({ ...prev, [index]: previous }));
      showToast("Couldn't save that. Please try again.", { kind: 'error' });
    }
  };

  return (
    <div className="idea-search-container">
      <Helmet>
  <title>AI Outfit Ideas & Fashion Recommendations | FitFinder</title>
  <meta
    name="description"
    content="Get AI-generated outfit ideas for parties, weddings, office wear, travel, beach vacations, casual outings, and special occasions."
  />
  <meta
    name="keywords"
    content="outfit ideas, fashion recommendations, wedding outfit ideas, party outfits, beach outfits, travel fashion"
  />
</Helmet>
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

      {notice &&<div className={`notice-box ${notice.kind}`}>{notice.text}</div>}

      {queryUsed && (
        <div className="query-box">
          <strong>AI actively searched for: </strong> "{queryUsed}"
        </div>
      )}

      {loading && <div className="spinner idea-spinner" />}

      {results.length > 0 && (
        <div className="idea-results">
          {results.map((item, idx) => (
            <article className="idea-card" key={`${item.link}-${idx}`}>
              <a href={item.link} target="_blank" rel="noopener noreferrer" className="idea-card-link">
                <div className="card-img-container">
                  <img src={item.thumbnail} alt="" loading="lazy" />
                </div>
                <div className="card-info">
                  <h4 className="card-title">{item.title}</h4>
                  <p className="card-price">{item.price}</p>
                  <p className="card-source">{item.source}</p>
                </div>
              </a>
              <div className="card-interactions" role="group" aria-label={`Feedback on ${item.title}`}>
                <button
                  type="button"
                  className={`interaction-btn ${interactions[idx] === 'like' ? 'active-like' : ''}`}
                  onClick={() => handleInteraction(item, 'like', idx)}
                  aria-pressed={interactions[idx] === 'like'}
                  aria-label="I like this style"
                  title="I like this style"
                >
                  <ThumbsUp size={18} />
                </button>
                <button
                  type="button"
                  className={`interaction-btn ${interactions[idx] === 'dislike' ? 'active-dislike' : ''}`}
                  onClick={() => handleInteraction(item, 'dislike', idx)}
                  aria-pressed={interactions[idx] === 'dislike'}
                  aria-label="Show me less like this"
                  title="Show me less like this"
                >
                  <ThumbsDown size={18} />
                </button>
                <button
                  type="button"
                  className={`interaction-btn ${interactions[idx] === 'save' ? 'active-save' : ''}`}
                  onClick={() => handleInteraction(item, 'save', idx)}
                  aria-pressed={interactions[idx] === 'save'}
                  aria-label="Save for later"
                  title="Save for later"
                >
                  <Bookmark size={18} />
                </button>
              </div>
            </article>
          ))}
        </div>
      )}
    </div>
  );
}
