-- ============================================================
-- Safarnama AI Trip Planner — Complete Database Schema
-- ============================================================
-- Run this in Supabase SQL Editor (Dashboard → SQL → New Query)
-- All statements are idempotent (safe to run multiple times)
-- ============================================================

-- ============================================================
-- SECTION 1: CORE DESTINATION & SCRAPER TABLES
-- ============================================================

-- 1.1 Destinations (master table — seeded via seed_destinations.py)
CREATE TABLE IF NOT EXISTS destinations (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    slug TEXT UNIQUE NOT NULL,
    name TEXT NOT NULL,
    state TEXT,
    region TEXT,
    lat DECIMAL(10,7),
    lon DECIMAL(10,7),
    description TEXT,
    category TEXT,                        -- heritage, beach, mountains, wildlife, city, pilgrimage
    best_months INT[],
    avg_trip_duration_days INT,
    difficulty TEXT,                      -- easy, moderate, difficult
    avg_daily_budget_inr JSONB,          -- {"budget": 1500, "mid": 3500, "premium": 8000}
    nearest_airport_code TEXT,
    nearest_railway_station TEXT,
    flight_hours_from JSONB,             -- {"delhi": 1.5, "mumbai": 2}
    is_active BOOLEAN DEFAULT true,
    scraped_at TIMESTAMPTZ,
    created_at TIMESTAMPTZ DEFAULT now()
);

CREATE INDEX IF NOT EXISTS idx_destinations_slug ON destinations(slug);
CREATE INDEX IF NOT EXISTS idx_destinations_active ON destinations(is_active);

-- 1.2 Places (scraped tourist attractions per destination)
CREATE TABLE IF NOT EXISTS places (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    destination_id UUID REFERENCES destinations(id) ON DELETE CASCADE,
    slug TEXT NOT NULL,
    name TEXT NOT NULL,
    category TEXT,                        -- landmark, cafe, market, park, museum, food
    description TEXT,
    rating DECIMAL(3,1),
    review_count INT,
    address TEXT,
    lat DECIMAL(10,7),
    lng DECIMAL(10,7),
    price_level INT,                     -- 1-4
    opening_hours JSONB,
    photo_url TEXT,
    website TEXT,
    phone TEXT,
    source TEXT,                          -- tripadvisor, google, ai
    scraped_at TIMESTAMPTZ DEFAULT now(),
    UNIQUE(destination_id, slug)
);

CREATE INDEX IF NOT EXISTS idx_places_dest ON places(destination_id);
CREATE INDEX IF NOT EXISTS idx_places_category ON places(destination_id, category);

-- 1.3 Hotels (scraped accommodations per destination)
CREATE TABLE IF NOT EXISTS hotels (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    destination_id UUID REFERENCES destinations(id) ON DELETE CASCADE,
    slug TEXT NOT NULL,
    name TEXT NOT NULL,
    hotel_type TEXT,                      -- hotel, hostel, homestay, resort
    rating DECIMAL(3,1),
    review_count INT,
    price_min_inr INT,
    price_max_inr INT,
    address TEXT,
    lat DECIMAL(10,7),
    lng DECIMAL(10,7),
    amenities TEXT[],
    photo_url TEXT,
    booking_url TEXT,
    website TEXT,
    source TEXT,                          -- hostelworld, booking, tripadvisor, ai
    scraped_at TIMESTAMPTZ DEFAULT now(),
    UNIQUE(destination_id, slug)
);

CREATE INDEX IF NOT EXISTS idx_hotels_dest ON hotels(destination_id);
CREATE INDEX IF NOT EXISTS idx_hotels_type ON hotels(destination_id, hotel_type);

-- 1.4 Flights (scraped/estimated flight data)
CREATE TABLE IF NOT EXISTS flights (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    destination_id UUID REFERENCES destinations(id) ON DELETE CASCADE,
    origin TEXT NOT NULL,
    airline TEXT,
    price_min_inr INT,
    price_max_inr INT,
    duration_minutes INT,
    frequency TEXT,
    source TEXT,
    scraped_at TIMESTAMPTZ DEFAULT now()
);

CREATE INDEX IF NOT EXISTS idx_flights_dest ON flights(destination_id);

-- 1.5 Local Events
CREATE TABLE IF NOT EXISTS local_events (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    destination_id UUID REFERENCES destinations(id) ON DELETE CASCADE,
    name TEXT NOT NULL,
    description TEXT,
    event_date DATE,
    venue TEXT,
    source TEXT,
    scraped_at TIMESTAMPTZ DEFAULT now()
);

CREATE INDEX IF NOT EXISTS idx_events_dest ON local_events(destination_id);

-- 1.6 News Alerts
CREATE TABLE IF NOT EXISTS news_alerts (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    destination_id UUID REFERENCES destinations(id) ON DELETE CASCADE,
    title TEXT NOT NULL,
    summary TEXT,
    url TEXT,
    severity TEXT,                        -- info, warning, critical
    published_at TIMESTAMPTZ,
    source TEXT,
    scraped_at TIMESTAMPTZ DEFAULT now()
);

CREATE INDEX IF NOT EXISTS idx_news_dest ON news_alerts(destination_id);

-- 1.7 Blogs & Guides
CREATE TABLE IF NOT EXISTS blogs_and_guides (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    destination_id UUID REFERENCES destinations(id) ON DELETE CASCADE,
    title TEXT NOT NULL,
    content TEXT,
    url TEXT,
    author TEXT,
    source TEXT,
    scraped_at TIMESTAMPTZ DEFAULT now()
);

CREATE INDEX IF NOT EXISTS idx_blogs_dest ON blogs_and_guides(destination_id);

-- ============================================================
-- SECTION 2: TRANSPORT TABLES
-- ============================================================

-- 2.1 City Pairs Index (tracks which routes have been scraped)
CREATE TABLE IF NOT EXISTS city_pairs_index (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    origin TEXT NOT NULL,
    destination TEXT NOT NULL,
    last_scraped_at TIMESTAMPTZ,
    scraping_in_progress BOOLEAN DEFAULT false,
    created_at TIMESTAMPTZ DEFAULT now(),
    UNIQUE(origin, destination)
);

CREATE INDEX IF NOT EXISTS idx_city_pairs ON city_pairs_index(origin, destination);

-- 2.2 Transport Options (flights, trains, buses, cabs between city pairs)
CREATE TABLE IF NOT EXISTS transport_options (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    origin TEXT NOT NULL,
    destination TEXT NOT NULL,
    mode TEXT NOT NULL,                   -- flight, train, bus, cab
    operator TEXT,
    price_min_inr INT,
    price_max_inr INT,
    duration_minutes INT,
    departure_times TEXT[],
    frequency TEXT,
    booking_url TEXT,
    source TEXT,                          -- estimated, live, typical
    data_source TEXT,
    scraped_at TIMESTAMPTZ DEFAULT now()
);

CREATE INDEX IF NOT EXISTS idx_transport_route ON transport_options(origin, destination);
CREATE INDEX IF NOT EXISTS idx_transport_mode ON transport_options(origin, destination, mode);

-- ============================================================
-- SECTION 3: CACHE TABLES
-- ============================================================

-- 3.1 Weather Cache (per destination)
CREATE TABLE IF NOT EXISTS weather_cache (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    destination_id UUID REFERENCES destinations(id) ON DELETE CASCADE,
    forecast JSONB NOT NULL,
    fetched_at TIMESTAMPTZ DEFAULT now(),
    expires_at TIMESTAMPTZ
);

CREATE INDEX IF NOT EXISTS idx_weather_dest ON weather_cache(destination_id);

-- 3.2 Places Cache (Google Places API results)
CREATE TABLE IF NOT EXISTS places_cache (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    city TEXT NOT NULL,
    category TEXT NOT NULL,
    place_id TEXT UNIQUE,
    name TEXT NOT NULL,
    rating DECIMAL(3,1),
    user_ratings_total INT,
    address TEXT,
    lat DECIMAL(10,7),
    lng DECIMAL(10,7),
    price_level INT,
    types TEXT[],
    photo_refs TEXT[],
    opening_hours JSONB,
    editorial_summary TEXT,
    website TEXT,
    phone TEXT,
    cached_at TIMESTAMPTZ DEFAULT now()
);

CREATE INDEX IF NOT EXISTS idx_places_cache_city ON places_cache(city, category);

-- 3.3 Photo Cache (proxied photo URLs)
CREATE TABLE IF NOT EXISTS photo_cache (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    photo_ref TEXT UNIQUE NOT NULL,
    photo_url TEXT NOT NULL,
    width INT,
    cached_at TIMESTAMPTZ DEFAULT now()
);

-- 3.4 Stays Cache (hotel search results)
CREATE TABLE IF NOT EXISTS stays_cache (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    city TEXT NOT NULL,
    place_id TEXT UNIQUE,
    name TEXT NOT NULL,
    rating DECIMAL(3,1),
    user_ratings_total INT,
    address TEXT,
    lat DECIMAL(10,7),
    lng DECIMAL(10,7),
    price_level INT,
    photo_refs TEXT[],
    website TEXT,
    cached_at TIMESTAMPTZ DEFAULT now()
);

CREATE INDEX IF NOT EXISTS idx_stays_cache_city ON stays_cache(city);

-- 3.5 AI Response Cache (eliminates repeat AI calls — 7-day TTL)
CREATE TABLE IF NOT EXISTS ai_cache (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    cache_key TEXT UNIQUE NOT NULL,       -- e.g., "stays::jaipur::15000::hotel"
    route TEXT NOT NULL,                  -- e.g., "generate-stays", "places-search"
    destination TEXT NOT NULL,
    response JSONB NOT NULL,
    provider TEXT,                        -- e.g., "groq-70b", "gemini"
    created_at TIMESTAMPTZ DEFAULT now(),
    expires_at TIMESTAMPTZ               -- checked at read time
);

CREATE INDEX IF NOT EXISTS idx_ai_cache_key ON ai_cache(cache_key);
CREATE INDEX IF NOT EXISTS idx_ai_cache_route ON ai_cache(route, destination);

-- 3.6 Search Cache (web search results — reserved for future use)
CREATE TABLE IF NOT EXISTS search_cache (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    query TEXT UNIQUE NOT NULL,
    results JSONB NOT NULL,
    cached_at TIMESTAMPTZ DEFAULT now(),
    expires_at TIMESTAMPTZ
);

CREATE INDEX IF NOT EXISTS idx_search_cache_query ON search_cache(query);

-- ============================================================
-- SECTION 4: USER & TRIPS TABLES
-- ============================================================

-- 4.1 Trips (user trip plans)
CREATE TABLE IF NOT EXISTS trips (
    id UUID DEFAULT gen_random_uuid() PRIMARY KEY,
    created_at TIMESTAMPTZ DEFAULT timezone('utc'::text, now()) NOT NULL,
    user_id UUID REFERENCES auth.users(id) ON DELETE CASCADE NOT NULL,
    destination TEXT NOT NULL,
    origin_city TEXT,
    duration_days INTEGER NOT NULL,
    budget_range TEXT NOT NULL,
    preference TEXT,                      -- Hotel, Hostel, Homestay, No Preference
    status TEXT DEFAULT 'generating_stays' CHECK (status IN (
        'generating',
        'selecting_transport',
        'generating_stays',
        'selecting_stay',
        'selecting_places',
        'generating_itinerary',
        'completed',
        'completed_and_reviewed',
        'failed'
    )),
    start_date DATE DEFAULT CURRENT_DATE,
    plan_data JSONB,                     -- full itinerary JSON from AI pipeline
    review_rating INT,                   -- 1-5 stars (post-trip debrief)
    review_text TEXT,
    is_public BOOLEAN DEFAULT false
);

CREATE INDEX IF NOT EXISTS idx_trips_user ON trips(user_id);
CREATE INDEX IF NOT EXISTS idx_trips_status ON trips(status);

-- 4.2 User Preferences
CREATE TABLE IF NOT EXISTS user_preferences (
    id UUID DEFAULT gen_random_uuid() PRIMARY KEY,
    created_at TIMESTAMPTZ DEFAULT timezone('utc'::text, now()) NOT NULL,
    user_id UUID REFERENCES auth.users(id) ON DELETE CASCADE NOT NULL,
    travel_style TEXT,                   -- adventure, cultural, relaxation, foodie
    pace TEXT,                           -- packed, moderate, leisurely
    food_pref TEXT,                      -- vegetarian, non-vegetarian, vegan
    budget_tier TEXT,                    -- budget, mid-range, premium
    UNIQUE(user_id)
);

-- ============================================================
-- SECTION 5: ROW LEVEL SECURITY (RLS)
-- ============================================================

-- Enable RLS on all tables
ALTER TABLE destinations ENABLE ROW LEVEL SECURITY;
ALTER TABLE places ENABLE ROW LEVEL SECURITY;
ALTER TABLE hotels ENABLE ROW LEVEL SECURITY;
ALTER TABLE flights ENABLE ROW LEVEL SECURITY;
ALTER TABLE local_events ENABLE ROW LEVEL SECURITY;
ALTER TABLE news_alerts ENABLE ROW LEVEL SECURITY;
ALTER TABLE blogs_and_guides ENABLE ROW LEVEL SECURITY;
ALTER TABLE city_pairs_index ENABLE ROW LEVEL SECURITY;
ALTER TABLE transport_options ENABLE ROW LEVEL SECURITY;
ALTER TABLE weather_cache ENABLE ROW LEVEL SECURITY;
ALTER TABLE places_cache ENABLE ROW LEVEL SECURITY;
ALTER TABLE photo_cache ENABLE ROW LEVEL SECURITY;
ALTER TABLE stays_cache ENABLE ROW LEVEL SECURITY;
ALTER TABLE ai_cache ENABLE ROW LEVEL SECURITY;
ALTER TABLE search_cache ENABLE ROW LEVEL SECURITY;
ALTER TABLE trips ENABLE ROW LEVEL SECURITY;
ALTER TABLE user_preferences ENABLE ROW LEVEL SECURITY;

-- 5.1 Public read/write for backend-managed tables (uses anon key)
-- NOTE: Replace with service_role-only policies before production!
DROP POLICY IF EXISTS "Allow public read/write destinations" ON destinations;
DROP POLICY IF EXISTS "Allow public read/write places" ON places;
DROP POLICY IF EXISTS "Allow public read/write hotels" ON hotels;
DROP POLICY IF EXISTS "Allow public read/write flights" ON flights;
DROP POLICY IF EXISTS "Allow public read/write local_events" ON local_events;
DROP POLICY IF EXISTS "Allow public read/write news_alerts" ON news_alerts;
DROP POLICY IF EXISTS "Allow public read/write blogs_and_guides" ON blogs_and_guides;
DROP POLICY IF EXISTS "Allow public read/write city_pairs_index" ON city_pairs_index;
DROP POLICY IF EXISTS "Allow public read/write transport_options" ON transport_options;
DROP POLICY IF EXISTS "Allow public read/write weather_cache" ON weather_cache;
DROP POLICY IF EXISTS "Allow public read/write places_cache" ON places_cache;
DROP POLICY IF EXISTS "Allow public read/write photo_cache" ON photo_cache;
DROP POLICY IF EXISTS "Allow public read/write stays_cache" ON stays_cache;
DROP POLICY IF EXISTS "Allow public read/write ai_cache" ON ai_cache;
DROP POLICY IF EXISTS "Allow public read/write search_cache" ON search_cache;

CREATE POLICY "Allow public read/write destinations" ON destinations FOR ALL USING (true);
CREATE POLICY "Allow public read/write places" ON places FOR ALL USING (true);
CREATE POLICY "Allow public read/write hotels" ON hotels FOR ALL USING (true);
CREATE POLICY "Allow public read/write flights" ON flights FOR ALL USING (true);
CREATE POLICY "Allow public read/write local_events" ON local_events FOR ALL USING (true);
CREATE POLICY "Allow public read/write news_alerts" ON news_alerts FOR ALL USING (true);
CREATE POLICY "Allow public read/write blogs_and_guides" ON blogs_and_guides FOR ALL USING (true);
CREATE POLICY "Allow public read/write city_pairs_index" ON city_pairs_index FOR ALL USING (true);
CREATE POLICY "Allow public read/write transport_options" ON transport_options FOR ALL USING (true);
CREATE POLICY "Allow public read/write weather_cache" ON weather_cache FOR ALL USING (true);
CREATE POLICY "Allow public read/write places_cache" ON places_cache FOR ALL USING (true);
CREATE POLICY "Allow public read/write photo_cache" ON photo_cache FOR ALL USING (true);
CREATE POLICY "Allow public read/write stays_cache" ON stays_cache FOR ALL USING (true);
CREATE POLICY "Allow public read/write ai_cache" ON ai_cache FOR ALL USING (true);
CREATE POLICY "Allow public read/write search_cache" ON search_cache FOR ALL USING (true);

-- 5.2 User-scoped policies for trips & preferences
DROP POLICY IF EXISTS "Users can view their own trips" ON trips;
DROP POLICY IF EXISTS "Users can insert their own trips" ON trips;
DROP POLICY IF EXISTS "Users can update their own trips" ON trips;
DROP POLICY IF EXISTS "Users can delete their own trips" ON trips;

CREATE POLICY "Users can view their own trips" ON trips
    FOR SELECT USING (auth.uid() = user_id OR is_public = true);
CREATE POLICY "Users can insert their own trips" ON trips
    FOR INSERT WITH CHECK (auth.uid() = user_id);
CREATE POLICY "Users can update their own trips" ON trips
    FOR UPDATE USING (auth.uid() = user_id);
CREATE POLICY "Users can delete their own trips" ON trips
    FOR DELETE USING (auth.uid() = user_id);

DROP POLICY IF EXISTS "Users can view their own preferences" ON user_preferences;
DROP POLICY IF EXISTS "Users can insert their own preferences" ON user_preferences;
DROP POLICY IF EXISTS "Users can update their own preferences" ON user_preferences;

CREATE POLICY "Users can view their own preferences" ON user_preferences
    FOR SELECT USING (auth.uid() = user_id);
CREATE POLICY "Users can insert their own preferences" ON user_preferences
    FOR INSERT WITH CHECK (auth.uid() = user_id);
CREATE POLICY "Users can update their own preferences" ON user_preferences
    FOR UPDATE USING (auth.uid() = user_id);

-- ============================================================
-- DONE! All 17 tables created with indexes and RLS policies.
-- ============================================================
