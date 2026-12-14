import React, { useState } from 'react';
import { Bookmark, ThumbsDown, ThumbsUp } from 'lucide-react';
import { apiFetch } from '../lib/api';
import { useToast } from '../lib/toast';
import { notifyAwards } from '../lib/progress';

const ACTIONS = [
  { type: 'like', label: 'I like this style', Icon: ThumbsUp, activeClass: 'active-like' },
  { type: 'dislike', label: 'Show me less like this', Icon: ThumbsDown, activeClass: 'active-dislike' },
  { type: 'save', label: 'Save for later', Icon: Bookmark, activeClass: 'active-save' },
];

// One shopping result with like / dislike / save feedback. Used by both
// Dress Ideas tabs; feedback feeds the same taste profile.
export default function IdeaResultCard({ item }) {
  const [choice, setChoice] = useState(null);
  const { showToast } = useToast();

  const handleInteraction = async (type) => {
    const previous = choice;
    if (previous === type) return;
    setChoice(type); // optimistic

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
      setChoice(previous);
      showToast("Couldn't save that. Please try again.", { kind: 'error' });
    }
  };

  return (
    <article className="idea-card">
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
        {ACTIONS.map((action) => {
          const Icon = action.Icon;
          return (
            <button
              key={action.type}
              type="button"
              className={`interaction-btn ${choice === action.type ? action.activeClass : ''}`}
              onClick={() => handleInteraction(action.type)}
              aria-pressed={choice === action.type}
              aria-label={action.label}
              title={action.label}
            >
              <Icon size={18} />
            </button>
          );
        })}
      </div>
    </article>
  );
}
