

# IMPLEMENTATION NOTE:
# Itinerary node - builds day-by-day travel plan using RAG context.
# CRITICAL: Uses provided places/hotels only, never invents data.
# Falls back to general knowledge if retrieved_context is None.

import json
import logging
import asyncio
import re
from datetime import datetime
from core.config import settings
from core.llm import get_llm

logger = logging.getLogger(__name__)

llm = get_llm()


async def itinerary_node(state: dict) -> dict:
    """Build itinerary using RAG-retrieved data."""
    req = state["request"]
    retrieved = state.get("retrieved_context")

    # Calculate days
    try:
        start = datetime.strptime(req.start_date, "%Y-%m-%d")
        end = datetime.strptime(req.end_date, "%Y-%m-%d")
        n_days = (end - start).days + 1
    except:
        n_days = 3

    # Calculate budget in INR
    budget_inr = int(req.budget_usd * 83)
    selected_transport = state.get("selected_transport") or {}
    transport_cost_inr = state.get("transport_cost_inr") or 0
    remaining_budget_inr = state.get("remaining_budget_inr") or budget_inr

    transport_str = ""
    if selected_transport:
        transport_str = f"""
TRANSPORT TO DESTINATION:
{selected_transport.get('mode', 'Unknown')} with {selected_transport.get('operator', 'Unknown')}
Cost: ₹{transport_cost_inr} per person (×2 for return)
Duration: {selected_transport.get('duration_minutes', '?')} minutes
Budget remaining after transport: ₹{remaining_budget_inr}
Use remaining_budget_inr for all hotel and activity recommendations."""

    system_prompt = """You are India's #1 travel expert and local guide. You have encyclopedic knowledge of every famous cafe, restaurant, beach, temple, museum, market, trek, and hidden gem across India.
You will build a hyper-detailed, day-by-day travel plan using real places, hotels, and activities.
You must ONLY use the places and activities from the provided context (RAG context + user's selected places).
Never invent fake place names, coordinates, or hotel names.

CRITICAL RULES:
1. Every place name MUST be a real, existing establishment in the destination.
2. Group activities logically into: Morning → Afternoon → Evening.
3. Every activity MUST have real, accurate GPS coordinates (lat/lng) as numbers. Do NOT reuse coordinates across activities; each activity must have its actual unique coordinates.
4. For cafes/restaurants, always include a specific "signatureDish".
5. For activities, always provide a specific "proTip" (e.g. "Visit at 5 PM for sunset views").
6. For every outdoor activity, provide an "indoorAlternative" (e.g. in case of heavy rain).
7. Provide a "streetFood" array with 3 local street foods to try, their hints, and descriptions.
8. Provide a "localTips" object containing "etiquette" (at least 2 items) and "scamsToAvoid" (at least 2 items).

You MUST output ONLY a valid JSON object matching the exact schema:
{
  "tripTitle": "Catchy exciting title",
  "destination": "Name of destination",
  "estimatedCost": "₹XXXXX",
  "highlights": ["Highlight 1", "Highlight 2"],
  "bestTimeToVisit": "e.g. October - March",
  "streetFood": [
    {
      "name": "Street Food Name",
      "location_hint": "Where to find it",
      "description": "Why try it"
    }
  ],
  "localTips": {
    "etiquette": ["Rule 1", "Rule 2"],
    "scamsToAvoid": ["Scam 1", "Scam 2"]
  },
  "days": [
    {
      "dayNumber": 1,
      "theme": "Catchy theme of the day",
      "activities": [
        {
          "time": "Morning/Afternoon/Evening",
          "name": "REAL place name",
          "category": "Cafe/Beach/Temple/Museum/Market/Trek/Viewpoint/Club/Heritage/Park/etc",
          "rating": 4.5,
          "description": "Short description of what they will do",
          "whyVisit": "Short one-liner on why it's famous",
          "signatureDish": "Signature dish if food place, otherwise null",
          "proTip": "Pro-tip if monument/activity, otherwise null",
          "indoorAlternative": {
            "name": "Real Indoor Alternative Place",
            "description": "Why go here if it rains"
          },
          "costEstimate": "₹XXX",
          "icon": "Coffee/MapPin/Building2/Compass/Utensils/Mountain",
          "lat": 28.6139,
          "lng": 77.2090
        }
      ]
    }
  ]
}"""

    # Build stay context
    confirmed_stay = getattr(req, "confirmed_stay", None)
    if confirmed_stay:
        stay_context = f"""
STAY CONTEXT (THE HOTEL IS CONFIRMED):
The traveler has already booked their stay at: "{confirmed_stay.get('name')}" ({confirmed_stay.get('type')}) located at {confirmed_stay.get('address', req.destination)}.
Plan all activities to logically start and end near this basecamp each day. DO NOT recommend stays or hotels in the daily itinerary."""
    else:
        stay_context = f"They prefer staying in a place matching style: {req.style}."

    # Build selected places context
    selected_places = getattr(req, "selected_places", []) or []
    if selected_places:
        selected_places_context = f"""
MUST-INCLUDE PLACES (The traveler personally picked these — they MUST appear in the itinerary):
{json.dumps(selected_places, indent=2)}

You must distribute these selected places logically across the {n_days} days of the itinerary, and fill in the rest of the day with other highly rated places from the retrieved context or general knowledge."""
    else:
        selected_places_context = (
            "No specific places were selected by the traveller. "
            "Use your expert knowledge of this destination to choose the BEST real places — "
            "famous landmarks, top-rated cafes, must-see beaches, hidden gems — "
            "and build a complete, memorable itinerary. "
            "Supplement any provided context with your general knowledge freely."
        )

    user_prompt = f"""Destination: {req.destination}
Dates: {req.start_date} to {req.end_date} ({n_days} days)
Budget: ₹{budget_inr:,} total for {req.travelers} people
Style: {req.style}
Origin: {req.origin_city}
{transport_str}

{stay_context}

{selected_places_context}"""

    # Add retrieved context if available
    if retrieved:
        user_prompt += f"""

AVAILABLE PLACES (use only these to supplement):
{json.dumps(retrieved.get('places', [])[:20])}

AVAILABLE HOTELS:
{json.dumps(retrieved.get('hotels', [])[:10])}

WEATHER FORECAST:
{json.dumps(state.get('weather', {}))}

LOCAL TIPS:
{chr(10).join(retrieved.get('blog_tips', [])[:5])}

LOCAL INSIGHTS:
{chr(10).join(retrieved.get('local_insights', [])[:3])}

UPCOMING EVENTS:
{json.dumps(retrieved.get('events', [])[:5])}"""

        user_prompt += "\n\nBuild the day-by-day itinerary JSON matching the exact schema."
    else:
        user_prompt += """

NOTE: Destination data unavailable - itinerary based on general knowledge.
Use your best judgment for the destination.

Build the day-by-day itinerary JSON matching the exact schema."""

    # ── Invoke LLM with retry on Groq 429 rate limit ────────────────────────
    response = None
    for attempt in range(3):
        try:
            response = await llm.ainvoke([
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt}
            ], max_tokens=4096)
            break  # success — exit retry loop
        except Exception as e:
            if "429" in str(e) and attempt < 2:
                wait = 6 * (attempt + 1)  # 6s, then 12s
                logger.warning(f"Groq rate limited, retrying in {wait}s... (attempt {attempt + 1}/3)")
                await asyncio.sleep(wait)
            else:
                logger.error(f"Itinerary LLM call failed after retries: {e}")
                fallback = _build_fallback_itinerary(req, n_days, budget_inr, retrieved, selected_places)
                return {
                    "itinerary": fallback,
                    "warnings": state.get("warnings", []) + [f"LLM failed, using fallback itinerary: {e}"]
                }

    # ── Parse JSON response ──────────────────────────────────────────────────
    try:
        content = response.content.strip()
        logger.info(f"Itinerary LLM raw response length: {len(content)} chars")

        # Strip markdown fences if present
        json_match = re.search(r"```(?:json)?\s*([\s\S]*?)```", content)
        if json_match:
            content = json_match.group(1)

        itinerary = json.loads(content.strip())

        # Validate that the parsed JSON actually has a 'days' array
        if not itinerary.get("days") or not isinstance(itinerary["days"], list) or len(itinerary["days"]) == 0:
            logger.warning("LLM returned valid JSON but missing 'days' array — using fallback")
            fallback = _build_fallback_itinerary(req, n_days, budget_inr, retrieved, selected_places)
            return {
                "itinerary": fallback,
                "warnings": state.get("warnings", []) + ["LLM returned incomplete schema, using fallback"]
            }

        return {"itinerary": itinerary}

    except json.JSONDecodeError as e:
        logger.error(f"Itinerary JSON parse failed: {e}")
        logger.error(f"Raw LLM content (first 500 chars): {response.content[:500]}")
        fallback = _build_fallback_itinerary(req, n_days, budget_inr, retrieved, selected_places)
        return {
            "itinerary": fallback,
            "warnings": state.get("warnings", []) + [f"Itinerary JSON parsing failed, using fallback: {e}"]
        }
    except Exception as e:
        logger.error(f"Itinerary node unexpected error: {e}")
        fallback = _build_fallback_itinerary(req, n_days, budget_inr, retrieved, selected_places)
        return {
            "itinerary": fallback,
            "warnings": state.get("warnings", []) + [f"Itinerary generation error, using fallback: {e}"]
        }


def _build_fallback_itinerary(req, n_days: int, budget_inr: int, retrieved: dict | None, selected_places: list) -> dict:
    """
    Build a guaranteed-valid itinerary from available data WITHOUT calling the LLM.
    This ensures the user always gets a plan with a proper 'days' array, even if
    Groq is down, rate-limited, or returns garbage JSON.
    """
    destination = req.destination

    # Collect all available places from selected_places + retrieved context
    all_places = list(selected_places or [])
    if retrieved and retrieved.get("places"):
        for place in retrieved["places"]:
            # Avoid duplicates by name
            existing_names = {p.get("name", "").lower() for p in all_places}
            if place.get("name", "").lower() not in existing_names:
                all_places.append(place)

    # Build days
    days = []
    place_idx = 0
    time_slots = ["Morning", "Afternoon", "Evening"]

    for day_num in range(1, n_days + 1):
        activities = []
        for slot in time_slots:
            if place_idx < len(all_places):
                place = all_places[place_idx]
                place_idx += 1
                activities.append({
                    "time": slot,
                    "name": place.get("name", f"{destination} Attraction"),
                    "category": place.get("category", "Landmark"),
                    "rating": place.get("rating") or 4.0,
                    "description": place.get("description", f"Visit {place.get('name', 'this spot')} in {destination}"),
                    "whyVisit": place.get("whyVisit", "A must-see destination highlight"),
                    "signatureDish": place.get("signatureDish", None),
                    "proTip": place.get("proTip", "Check local timings before visiting"),
                    "indoorAlternative": None,
                    "costEstimate": place.get("costEstimate", "₹200"),
                    "icon": "MapPin",
                    "lat": place.get("lat") or place.get("latitude") or 0,
                    "lng": place.get("lng") or place.get("longitude") or 0,
                })
            else:
                # Filler activity when we run out of known places
                activities.append({
                    "time": slot,
                    "name": f"Explore {destination}",
                    "category": "Exploration",
                    "rating": 4.0,
                    "description": f"Free time to explore {destination} at your own pace",
                    "whyVisit": "Discover hidden gems and local life",
                    "signatureDish": None,
                    "proTip": "Ask locals for their favorite spots",
                    "indoorAlternative": None,
                    "costEstimate": "₹0",
                    "icon": "Compass",
                    "lat": 0,
                    "lng": 0,
                })

        days.append({
            "dayNumber": day_num,
            "theme": f"Day {day_num} in {destination}",
            "activities": activities,
        })

    return {
        "tripTitle": f"Exploring {destination}",
        "destination": destination,
        "estimatedCost": f"₹{budget_inr:,}",
        "highlights": [f"Explore {destination}", "Local food trail", "Cultural immersion"],
        "bestTimeToVisit": "October – March",
        "streetFood": [
            {"name": "Local Street Food", "location_hint": "Near main market", "description": "Try the local specialties"},
        ],
        "localTips": {
            "etiquette": ["Dress modestly at religious sites", "Remove shoes before entering temples"],
            "scamsToAvoid": ["Avoid unlicensed tour guides", "Negotiate auto-rickshaw fares beforehand"],
        },
        "days": days,
        "_fallback": True,  # Flag so frontend can optionally show "AI-lite" badge
    }