import { NextResponse } from 'next/server'
import { callAI, parseAIJson } from '@/lib/ai'
import { rateLimit } from '@/lib/rate-limit'
import { buildCacheKey, getCachedAIResponse, setCachedAIResponse } from '@/lib/ai-cache'

export async function POST(request: Request) {
  // Rate limit: 8 stay-generation calls per IP per 2 minutes
  const { ok, retryAfter } = rateLimit(request, { limit: 8, windowMs: 2 * 60 * 1000 })
  if (!ok) {
    return NextResponse.json(
      { error: 'Too many requests. Please try again later.' },
      { status: 429, headers: { 'Retry-After': String(retryAfter) } }
    )
  }

  try {
    const tripData = await request.json()
    const { destination, budget_range, remaining_budget_inr, preference } = tripData
    const budgetInr = remaining_budget_inr || budget_range

    const BACKEND = process.env.PYTHON_BACKEND_URL ?? "http://127.0.0.1:8000";
    const citySlug = destination.toLowerCase().trim().replace(/[^a-z0-9]+/g, '-').replace(/(^-|-$)/g, '');

    let fetchedStays: any[] = [];
    let source = 'ai';

    // Step 1: Try fetching authentic scraped hotel data from our FastAPI backend
    try {
      const backendRes = await fetch(`${BACKEND}/api/destinations/${citySlug}`, { cache: 'no-store' });
      if (backendRes.ok) {
        const destData = await backendRes.json();
        const rawHotels = destData.hotels || [];

        if (rawHotels.length > 0) {
          // Filter hotels based on user preference if specified
          // Options: "Hotel", "Hostel 🎒", "Homestay 🏡", "No Preference"
          let filteredHotels = rawHotels;
          const pref = (preference || "No Preference").toLowerCase();

          if (pref.includes("hostel")) {
            filteredHotels = rawHotels.filter((h: any) => 
              (h.property_type || "").toLowerCase().includes("hostel") ||
              (h.name || "").toLowerCase().includes("hostel") ||
              (h.name || "").toLowerCase().includes("zostel")
            );
          } else if (pref.includes("homestay")) {
            filteredHotels = rawHotels.filter((h: any) => 
              (h.property_type || "").toLowerCase().includes("homestay") ||
              (h.property_type || "").toLowerCase().includes("guest house") ||
              (h.property_type || "").toLowerCase().includes("villa")
            );
          } else if (pref.includes("hotel")) {
            filteredHotels = rawHotels.filter((h: any) => 
              (h.property_type || "").toLowerCase().includes("hotel") ||
              (h.property_type || "").toLowerCase().includes("resort")
            );
          }

          // Fall back to all hotels if filtering returned too few results
          if (filteredHotels.length < 3) {
            filteredHotels = rawHotels;
          }

          // Map to the frontend stays schema
          fetchedStays = filteredHotels.slice(0, 8).map((h: any) => {
            // Standard ratings are usually out of 10 in scrapers, but frontend uses out of 5 stars.
            // Map 0-10 rating to 0-5. If it's already <= 5, keep it.
            let rating = h.rating || 4.5;
            if (rating > 5) {
              rating = Math.round((rating / 2) * 10) / 10;
            }

            const priceMin = h.price_min_inr || 1500;
            const priceMax = h.price_max_inr || 3500;
            
            return {
              id: h.id || `scraped-${Math.random().toString(36).substr(2, 9)}`,
              name: h.name,
              type: h.property_type || "Hotel",
              rating: rating,
              price: priceMin === priceMax ? `₹${priceMin}/night` : `₹${priceMin}-₹${priceMax}/night`,
              whyStay: h.whyStay || `Highly rated ${h.property_type || 'stay'} with great amenities like ${h.amenities?.slice(0, 3).join(', ') || 'free Wi-Fi'}.`,
              lat: h.lat || h.latitude || 28.6139,
              lng: h.lng || h.longitude || h.lon || 77.2090,
              address: h.locality || destination
            };
          });

          if (fetchedStays.length >= 3) {
            source = 'scraped-db';
          } else {
            fetchedStays = []; // clear to force AI fallback if too few results
          }
        }
      }
    } catch (err) {
      console.warn("FastAPI hotels fetch failed, falling back to AI:", err);
    }

    // Step 2: Fallback — check AI cache, then call AI if no backend data
    if (fetchedStays.length === 0) {
      // Step 2a: Check AI cache first
      const cacheKey = buildCacheKey('stays', destination, budgetInr || 'any', preference || 'no-preference')
      const cached = await getCachedAIResponse(cacheKey)
      if (cached) {
        return NextResponse.json({ ...cached, source: 'ai-cache' })
      }
      console.log(`[AI-Cache] MISS: ${cacheKey} — calling AI providers...`)
      const prompt = `You are a travel accommodation expert for India.
A traveler is planning a trip to ${destination}, India.
Their available budget for accommodation and activities is approximately ₹${budgetInr} INR.

Return EXACTLY 9 real, well-known, highly-rated stays in ${destination}, consisting of exactly 3 'Hotel' options, exactly 3 'Hostel' options, and exactly 3 'Homestay' options.

CRITICAL RULES:
1. Every hotel/hostel/homestay MUST be a real, existing establishment in ${destination}.
2. Include accurate latitude and longitude coordinates for EVERY stay.
3. Include an estimated price per night in INR.
4. Categorize each stay's type field EXACTLY as one of these values: "Hotel", "Hostel", or "Homestay".

Return ONLY a valid JSON object with this exact structure:
{
  "stays": [
    {
      "id": "unique-string-id",
      "name": "REAL hotel/hostel/homestay name",
      "type": "Hotel, Hostel, or Homestay",
      "rating": 4.5,
      "price": "₹XXXX/night",
      "whyStay": "One compelling reason to stay here",
      "lat": 15.4909,
      "lng": 73.8278,
      "address": "Short area or neighborhood name"
    }
  ]
}`

      const { content, provider } = await callAI({
        prompt,
        systemPrompt: 'You are an expert Indian travel planner. You respond ONLY with valid JSON.',
        temperature: 0.7,
        maxTokens: 3000,
      })

      if (provider === 'none' || !content) {
        return NextResponse.json({
          error: "All AI providers are currently unavailable. Please try again in a few minutes.",
          stays: []
        }, { status: 503 })
      }

      const parsed = parseAIJson(content)
      if (!parsed) {
        return NextResponse.json({ error: "Failed to parse stays data" }, { status: 500 })
      }

      // Step 2c: Save successful AI response to cache (fire-and-forget)
      setCachedAIResponse(cacheKey, 'generate-stays', destination, parsed, provider, 7)

      return NextResponse.json({ ...parsed, source })
    }

    return NextResponse.json({ stays: fetchedStays, source })
  } catch (error: any) {
    console.error("Generate Stays API Error:", error)
    return NextResponse.json({ error: error.message }, { status: 500 })
  }
}
