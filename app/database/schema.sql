CREATE TABLE IF NOT EXISTS crawled_data (
    id SERIAL PRIMARY KEY,
    url TEXT NOT NULL UNIQUE,
    title TEXT,
    emails JSONB,
    tech_stack JSONB,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);
