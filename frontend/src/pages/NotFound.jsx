import React from 'react';
import { Link } from 'react-router-dom';
import { Helmet } from 'react-helmet-async';
import { Compass } from 'lucide-react';

export default function NotFound() {
  return (
    <section className="not-found">
      <Helmet>
        <title>Page not found | FitFinder</title>
        <meta name="robots" content="noindex" />
      </Helmet>
      <span className="not-found-icon" aria-hidden="true"><Compass size={34} /></span>
      <h1>This look isn't in our closet</h1>
      <p>The page you followed doesn't exist or has moved.</p>
      <Link to="/" className="not-found-link">Back to home</Link>
    </section>
  );
}
