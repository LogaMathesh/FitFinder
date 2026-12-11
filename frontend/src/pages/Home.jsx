import React, { useState } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import './Home.css';
import { Helmet } from 'react-helmet-async';
import Chatbot from '../components/Chatbot';
import Dialog, { DialogClose } from '../components/Dialog';
import { Bot, Palette, Search, Shirt, Sparkles, UploadCloud } from 'lucide-react';


export default function Home({ user, quizSkipped }) {
  const [showChatbot, setShowChatbot] = useState(false);
  const navigate = useNavigate();
  const handleGetStarted = () => {
    navigate(user ? '/upload' : '/signup');
  };

  return (
    <div className="home-content">
      <Helmet>
        <title>FitFinder - AI Outfit Recommendation Platform</title>

        <meta
          name="description"
          content="Upload dresses, classify styles, and get AI-powered outfit recommendations."
        />

        <meta
          property="og:title"
          content="FitFinder - AI Outfit Recommendation Platform"
        />

        <meta
          property="og:description"
          content="Discover outfit ideas, classify clothing, and get AI-powered fashion recommendations."
        />

        <meta
          property="og:image"
          content="https://dresswebapp.vercel.app/fitfinder-logo.png"
        />

        <meta
          property="og:url"
          content="https://dresswebapp.vercel.app"
        />

        <meta property="og:type" content="website" />
      </Helmet>

      {user && quizSkipped && (
        <div className="quiz-reminder" role="status">
          <span className="quiz-reminder-emoji" aria-hidden="true">🧬</span>
          <div>
            <strong>Finish your Style DNA</strong>
            <p>A few more quick questions and your suggestions will feel made for you.</p>
          </div>
          <Link to="/onboarding" className="quiz-reminder-btn">Resume quiz</Link>
        </div>
      )}

      <div className="hero-section">
        <span className="hero-kicker">AI wardrobe studio</span>
        <h2>FitFinder</h2>
        <p>Upload your outfit and get intelligent style suggestions powered by AI</p>
        <p>Discover perfect combinations for any occasion, season, or mood</p>
        <div className="hero-actions">
          <button className="cta-button primary" onClick={handleGetStarted}>
            <UploadCloud size={18} />
            {user ? 'Upload Outfit' : 'Get Started'}
          </button>
          <button className="cta-button secondary" onClick={() => navigate(user ? '/history' : '/about')}>
            <Search size={18} />
            {user ? 'View Wardrobe' : 'Learn More'}
          </button>
        </div>
      </div>

      <div className="features-grid">
        <div className="feature-card">
          <span className="feature-icon"><Palette size={30} /></span>
          <h3>Smart Color Analysis</h3>
          <p>Our AI analyzes dominant colors and suggests perfect color combinations for your outfit</p>
        </div>
        
        <div className="feature-card">
          <span className="feature-icon"><Shirt size={30} /></span>
          <h3>Style Recommendations</h3>
          <p>Get personalized fashion suggestions based on your style preferences and the occasion</p>
        </div>
        
        <div className="feature-card">
          <span className="feature-icon"><Sparkles size={30} /></span>
          <h3>AI-Powered Insights</h3>
          <p>Advanced machine learning algorithms provide intelligent outfit recommendations</p>
        </div>
        
        <div className="feature-card">
          <span className="feature-icon"><UploadCloud size={30} /></span>
          <h3>Easy Upload</h3>
          <p>Simply upload a photo of your outfit and get instant fashion advice and suggestions</p>
        </div>
      </div>

      <div className="cta-section">
        <h3>Ready to Transform Your Style?</h3>
        <p>Join style-minded users who trust FitFinder's AI-powered recommendations</p>
        <div className="cta-buttons">
          <button className="cta-button primary" onClick={handleGetStarted}>{user ? 'Upload Your Next Look' : 'Get Started Now'}</button>
          <button className="cta-button secondary" onClick={() => navigate('/about')}>Learn More</button>
        </div>
      </div>

      {/* Chatbot Icon - Only show if user is logged in */}
      {user && (
        <div className="chatbot-icon-container">
          <button
            type="button"
            className="chatbot-icon-button"
            onClick={() => setShowChatbot(true)}
            title="Ask our AI Fashion Assistant"
            aria-label="Open the AI fashion assistant"
          >
            <Bot size={24} aria-hidden="true" />
          </button>
        </div>
      )}

      {/* Chatbot Modal */}
      {showChatbot && user && (
        <Dialog
          label="AI Fashion Assistant"
          onClose={() => setShowChatbot(false)}
          overlayClassName="chatbot-modal-overlay"
          className="chatbot-modal"
        >
          <div className="chatbot-modal-header">
            <h3><Bot size={20} aria-hidden="true" /> AI Fashion Assistant</h3>
            <DialogClose className="chatbot-close-button" onClose={() => setShowChatbot(false)} label="Close chatbot" />
          </div>
          <div className="chatbot-modal-content">
            <Chatbot currentUser={{ id: user }} />
          </div>
        </Dialog>
      )}
    </div>
  );
}
