-- Run this in the Supabase SQL Editor

-- 1. Users Table
CREATE TABLE IF NOT EXISTS users (
    id SERIAL PRIMARY KEY,
    username VARCHAR(255) UNIQUE NOT NULL,
    password_hash VARCHAR(255),
    email VARCHAR(255),
    google_sub TEXT,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);
ALTER TABLE users ALTER COLUMN password_hash DROP NOT NULL;
ALTER TABLE users ADD COLUMN IF NOT EXISTS email VARCHAR(255);
ALTER TABLE users ADD COLUMN IF NOT EXISTS google_sub TEXT;
CREATE UNIQUE INDEX IF NOT EXISTS users_google_sub_unique
    ON users (google_sub) WHERE google_sub IS NOT NULL;
CREATE UNIQUE INDEX IF NOT EXISTS users_email_unique
    ON users (LOWER(email)) WHERE email IS NOT NULL;

CREATE TABLE IF NOT EXISTS oauth_login_codes (
    code_hash CHAR(64) PRIMARY KEY,
    user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    expires_at TIMESTAMPTZ NOT NULL,
    onboarding_required BOOLEAN NOT NULL DEFAULT FALSE
);
ALTER TABLE oauth_login_codes
    ADD COLUMN IF NOT EXISTS onboarding_required BOOLEAN NOT NULL DEFAULT FALSE;
CREATE INDEX IF NOT EXISTS oauth_login_codes_expiry ON oauth_login_codes (expires_at);

-- 2. User Profiles
CREATE TABLE IF NOT EXISTS user_profiles (
    id SERIAL PRIMARY KEY,
    username VARCHAR(255) UNIQUE NOT NULL REFERENCES users(username) ON DELETE CASCADE,
    gender VARCHAR(50),
    budget_level VARCHAR(100),
    sizes TEXT,
    style_preferences TEXT,
    onboarding_preferences JSONB NOT NULL DEFAULT '{}'::jsonb,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);
ALTER TABLE user_profiles
    ADD COLUMN IF NOT EXISTS onboarding_preferences JSONB NOT NULL DEFAULT '{}'::jsonb;
-- Style quiz state: finished, or put off for later ("skipped").
ALTER TABLE user_profiles ADD COLUMN IF NOT EXISTS onboarding_completed_at TIMESTAMPTZ;
ALTER TABLE user_profiles ADD COLUMN IF NOT EXISTS onboarding_dismissed_at TIMESTAMPTZ;
-- People who answered the original preference questions have done onboarding.
UPDATE user_profiles
   SET onboarding_completed_at = COALESCE(updated_at, now())
 WHERE onboarding_completed_at IS NULL
   AND onboarding_preferences <> '{}'::jsonb;

-- 3. Uploads
CREATE TABLE IF NOT EXISTS uploads (
    id SERIAL PRIMARY KEY,
    username VARCHAR(255) NOT NULL REFERENCES users(username) ON DELETE CASCADE,
    image_path TEXT NOT NULL, -- This will store the Cloudinary URL
    position VARCHAR(100),
    style VARCHAR(100),
    color VARCHAR(100),
    md5_hash VARCHAR(32), -- Used to hash the Cloudinary URL to prevent duplicates
    uploaded_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    favorite BOOLEAN DEFAULT FALSE,
    gemini_metadata JSONB
);

-- 4. Search Logs (History)
CREATE TABLE IF NOT EXISTS search_logs (
    id SERIAL PRIMARY KEY,
    username VARCHAR(255) REFERENCES users(username) ON DELETE CASCADE,
    raw_prompt TEXT NOT NULL,
    generated_query TEXT NOT NULL,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);
-- Product families (normalized titles) shown for this search, so later
-- searches can rank them lower instead of repeating them.
ALTER TABLE search_logs ADD COLUMN IF NOT EXISTS shown_items JSONB;

-- 5. User Interactions
CREATE TABLE IF NOT EXISTS user_interactions (
    id SERIAL PRIMARY KEY,
    username VARCHAR(255) REFERENCES users(username) ON DELETE CASCADE,
    title TEXT,
    price VARCHAR(100),
    link TEXT,
    thumbnail TEXT,
    source VARCHAR(255),
    interaction_type VARCHAR(50),
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- 6. API Usage (rate limiting for paid endpoints: chatbot, idea search)
CREATE TABLE IF NOT EXISTS api_usage (
    id BIGSERIAL PRIMARY KEY,
    username VARCHAR(255) NOT NULL REFERENCES users(username) ON DELETE CASCADE,
    action VARCHAR(50) NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS api_usage_user_action_time ON api_usage (username, action, created_at);

-- 7. Sign-in attempt log (per-IP limits on /login, /signup, /auth/google/exchange)
CREATE TABLE IF NOT EXISTS auth_attempts (
    id BIGSERIAL PRIMARY KEY,
    key VARCHAR(255) NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS auth_attempts_key_time ON auth_attempts (key, created_at);

-- 8. Daily activity (streaks and XP). One row per user, day and kind of action;
-- count is how many times it happened that day, xp what it earned.
CREATE TABLE IF NOT EXISTS user_activity (
    id BIGSERIAL PRIMARY KEY,
    username VARCHAR(255) NOT NULL REFERENCES users(username) ON DELETE CASCADE,
    activity_date DATE NOT NULL,
    kind VARCHAR(50) NOT NULL,
    count INTEGER NOT NULL DEFAULT 1,
    xp INTEGER NOT NULL DEFAULT 0,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    UNIQUE (username, activity_date, kind)
);

-- 9. Badges earned (each at most once)
CREATE TABLE IF NOT EXISTS user_badges (
    username VARCHAR(255) NOT NULL REFERENCES users(username) ON DELETE CASCADE,
    badge VARCHAR(50) NOT NULL,
    earned_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    PRIMARY KEY (username, badge)
);

-- 10. Lookbook: saved outfits, the pieces in each slot, and the days they were worn
CREATE TABLE IF NOT EXISTS outfits (
    id SERIAL PRIMARY KEY,
    username VARCHAR(255) NOT NULL REFERENCES users(username) ON DELETE CASCADE,
    name VARCHAR(100) NOT NULL,
    occasion VARCHAR(50),
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS outfits_username_time ON outfits (username, created_at DESC);

CREATE TABLE IF NOT EXISTS outfit_items (
    outfit_id INTEGER NOT NULL REFERENCES outfits(id) ON DELETE CASCADE,
    upload_id INTEGER NOT NULL REFERENCES uploads(id) ON DELETE CASCADE,
    slot VARCHAR(20) NOT NULL,
    PRIMARY KEY (outfit_id, slot)
);
CREATE INDEX IF NOT EXISTS outfit_items_upload ON outfit_items (upload_id);

CREATE TABLE IF NOT EXISTS outfit_wears (
    outfit_id INTEGER NOT NULL REFERENCES outfits(id) ON DELETE CASCADE,
    worn_on DATE NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    PRIMARY KEY (outfit_id, worn_on)
);

-- 11. Outfit of the Day: one pick per user per day (items are [{slot, id}])
CREATE TABLE IF NOT EXISTS daily_outfits (
    username VARCHAR(255) NOT NULL REFERENCES users(username) ON DELETE CASCADE,
    day DATE NOT NULL,
    items JSONB NOT NULL,
    weather JSONB NOT NULL DEFAULT '{}'::jsonb,
    note TEXT,
    shuffles INTEGER NOT NULL DEFAULT 0,
    worn_at TIMESTAMPTZ,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    PRIMARY KEY (username, day)
);

-- Lookups by owner
CREATE INDEX IF NOT EXISTS uploads_username_time ON uploads (username, uploaded_at DESC);
CREATE INDEX IF NOT EXISTS user_interactions_username_time ON user_interactions (username, created_at DESC);
CREATE INDEX IF NOT EXISTS search_logs_username_time ON search_logs (username, created_at DESC);
