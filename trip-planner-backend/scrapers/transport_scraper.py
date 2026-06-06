import asyncio
import logging
import math
import re
import random
import statistics
from datetime import datetime, date, timedelta, timezone
from typing import Optional, List, Dict, Tuple

import httpx

from scrapers.base import BaseScraper

logger = logging.getLogger(__name__)

def slugify(text: str) -> str:
    return text.lower().replace(" ", "-")


# ---------------------------------------------------------------------------
# Known hill stations — used for cab surcharge
# ---------------------------------------------------------------------------
HILL_STATIONS = {
    "mussoorie", "shimla", "manali", "nainital", "ooty",
    "munnar", "darjeeling", "gangtok", "mcleodganj", "dharamshala",
    "kodaikanal", "coorg", "mount abu", "leh", "ladakh",
    "gulmarg", "pahalgam", "srinagar", "lonavala", "mahabaleshwar",
    "kasol", "rishikesh", "auli", "lansdowne", "ranikhet",
    "almora", "binsar", "kausani", "chopta", "dalhousie",
    "khajjiar", "bir billing", "tirthan valley", "shillong",
    "cherrapunji", "tawang", "pelling", "ravangla", "wayanad",
    "coonoor", "valparai", "yelagiri", "yercaud", "araku valley",
    "matheran", "panchgani", "igatpuri", "amboli", "chikhaldara",
}

# User agents for stealth
_USER_AGENTS = [
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36",
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36",
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64; rv:125.0) Gecko/20100101 Firefox/125.0",
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/17.4 Safari/605.1.15",
]

# Price pattern: ₹1,234 or Rs. 1234 or Rs 5,678 or INR 1234
_PRICE_PATTERN = re.compile(
    r'(?:₹|Rs\.?\s*|INR\s*)\s*(\d{1,3}(?:,\d{3})*(?:\.\d{1,2})?)',
    re.IGNORECASE
)

# Duration pattern: 05h 30m or 5h 30m or 5 hrs 30 mins or 12h or 6 hrs
_DURATION_PATTERN = re.compile(
    r'\b(?:0?[1-9]|[1-2]\d)\s*h(?:rs?|ours?)?\s*(?:[0-5]?\d)\s*m(?:ins?)?\b|\b(?:0?[1-9]|[1-2]\d)\s*h(?:rs?|ours?)?\b',
    re.IGNORECASE
)

# ---------------------------------------------------------------------------
# Airline and operator keyword sets for regex extraction
# ---------------------------------------------------------------------------
FLIGHT_OPERATORS = [
    "IndiGo", "Air India", "SpiceJet", "Vistara", "Akasa Air",
    "GoFirst", "Go First", "Air India Express", "AirAsia India",
    "Alliance Air", "Star Air",
]

TRAIN_KEYWORDS = [
    "Shatabdi", "Rajdhani", "Duronto", "Vande Bharat", "Tejas",
    "Humsafar", "Garib Rath", "Jan Shatabdi", "Superfast", "Express",
    "Mail", "Sampark Kranti",
]

BUS_OPERATORS = [
    "Volvo", "UPSRTC", "UTC", "HRTC", "RSRTC", "KSRTC", "GSRTC",
    "MSRTC", "TSRTC", "APSRTC", "OSRTC", "WBTC", "PEPSU",
    "Sleeper", "Semi-Sleeper", "Seater", "AC", "Non-AC",
    "VRL", "SRS", "Orange", "Neeta", "Paulo",
]


class TransportScraper(BaseScraper):
    source_name = "transport"
    scrape_interval_hours = 12

    MAJOR_CITIES = [
        "Delhi", "Mumbai", "Bangalore", "Chennai", "Kolkata",
        "Hyderabad", "Ahmedabad", "Pune", "Jaipur", "Lucknow",
        "Chandigarh", "Bhopal", "Kochi", "Guwahati", "Patna"
    ]

    async def scrape(self, destination: dict) -> list[dict]:
        """Scrape all transport options from all MAJOR_CITIES to destination."""
        results = []
        tasks = [
            self._scrape_pair(city, destination["name"])
            for city in self.MAJOR_CITIES
            if city.lower() != destination["name"].lower()
        ]
        batches = await asyncio.gather(*tasks, return_exceptions=True)
        for batch in batches:
            if isinstance(batch, list):
                results.extend(batch)
        return results

    # ======================================================================
    # CORE: _scrape_pair — the hybrid merge flow
    # ======================================================================

    async def _scrape_pair(self, origin: str, destination: str) -> list[dict]:
        """
        Hybrid flow:
        1. Generate instant estimates (OSRM + fare tables)
        2. Attempt headful scraping for flights/trains/buses
        3. Merge: scraped data replaces estimates for that mode
        """
        # Step 1: Generate estimates for all modes (instant, always works)
        estimates = await self._estimate_all_modes(origin, destination)

        # Step 2: Attempt headful scraping (may fail, that's OK)
        flight_live, train_live, bus_live = [], [], []
        try:
            est_flight = next((e for e in estimates if e["mode"] == "flight"), None)
            est_train = next((e for e in estimates if e["mode"] == "train"), None)
            est_bus = next((e for e in estimates if e["mode"] == "bus"), None)

            flight_task = self._scrape_ixigo_flights_headful(origin, destination, est_flight)
            train_task = self._scrape_ixigo_trains_headful(origin, destination, est_train)
            bus_task = self._scrape_redbus_headful(origin, destination, est_bus)

            flight_live, train_live, bus_live = await asyncio.gather(
                flight_task, train_task, bus_task, return_exceptions=True
            )
            # Sanitise: if any task raised, treat as empty
            if isinstance(flight_live, Exception):
                logger.warning(f"Flight scrape failed: {flight_live}")
                flight_live = []
            if isinstance(train_live, Exception):
                logger.warning(f"Train scrape failed: {train_live}")
                train_live = []
            if isinstance(bus_live, Exception):
                logger.warning(f"Bus scrape failed: {bus_live}")
                bus_live = []
        except Exception as e:
            logger.warning(f"Headful scraping aborted: {e}")

        # Step 3: Merge — live data replaces estimates for that mode
        results = []
        results.extend(flight_live if flight_live else [e for e in estimates if e["mode"] == "flight"])
        results.extend(train_live if train_live else [e for e in estimates if e["mode"] == "train"])
        results.extend(bus_live if bus_live else [e for e in estimates if e["mode"] == "bus"])
        results.extend([e for e in estimates if e["mode"] == "cab"])  # Cab is always estimated via OSRM

        return results

    # ======================================================================
    # LAYER 1: Coordinate & Distance utilities
    # ======================================================================

    async def _get_coordinates(self, city: str) -> Optional[Tuple[float, float]]:
        """Get (lat, lon) for a city using Nominatim geocoding."""
        url = f"https://nominatim.openstreetmap.org/search?q={city},India&format=json&limit=1"
        try:
            async with httpx.AsyncClient() as client:
                resp = await client.get(
                    url,
                    headers={"User-Agent": "TripPlannerApp/1.0"},
                    timeout=8.0
                )
            if resp.status_code == 200:
                data = resp.json()
                if data:
                    return float(data[0]["lat"]), float(data[0]["lon"])
        except Exception as e:
            logger.warning(f"Nominatim geocoding failed for {city}: {e}")
        return None

    async def _haversine_distance(self, origin: str, dest: str) -> Optional[float]:
        """Straight-line distance in km (fallback only)."""
        orig = await self._get_coordinates(origin)
        dest_coords = await self._get_coordinates(dest)
        if not orig or not dest_coords:
            return None
        lat1, lon1 = orig
        lat2, lon2 = dest_coords
        R = 6371
        dLat = math.radians(lat2 - lat1)
        dLon = math.radians(lon2 - lon1)
        a = (math.sin(dLat / 2) ** 2 +
             math.cos(math.radians(lat1)) * math.cos(math.radians(lat2)) *
             math.sin(dLon / 2) ** 2)
        return R * 2 * math.atan2(math.sqrt(a), math.sqrt(1 - a))

    async def _get_road_distance(self, origin: str, dest: str) -> Optional[Dict]:
        """
        Get actual road driving distance and duration from OSRM.
        Returns {"distance_km": float, "duration_min": float} or None.
        Falls back to Haversine × 1.3 if OSRM is unavailable.
        """
        orig_coords = await self._get_coordinates(origin)
        dest_coords = await self._get_coordinates(dest)

        if not orig_coords or not dest_coords:
            return None

        lat1, lon1 = orig_coords
        lat2, lon2 = dest_coords

        # OSRM expects lon,lat format
        url = (
            f"https://router.project-osrm.org/route/v1/driving/"
            f"{lon1},{lat1};{lon2},{lat2}?overview=false"
        )

        try:
            async with httpx.AsyncClient() as client:
                resp = await client.get(url, timeout=10.0)
            if resp.status_code == 200:
                data = resp.json()
                if data.get("code") == "Ok" and data.get("routes"):
                    route = data["routes"][0]
                    return {
                        "distance_km": round(route["distance"] / 1000, 1),
                        "duration_min": round(route["duration"] / 60, 0),
                    }
        except Exception as e:
            logger.warning(f"OSRM routing failed for {origin}->{dest}: {e}")

        # Fallback: Haversine × 1.3 (roads are ~30% longer than straight line)
        haversine = await self._haversine_distance(origin, dest)
        if haversine:
            road_km = round(haversine * 1.3, 1)
            return {
                "distance_km": road_km,
                "duration_min": round((road_km / 50) * 60, 0),  # avg 50 km/h
            }
        return None

    # ======================================================================
    # LAYER 1: Rule-based estimates (Indian fare tables + OSRM)
    # ======================================================================

    async def _estimate_all_modes(self, origin: str, dest: str) -> list[dict]:
        """
        Generate rule-based estimates for all transport modes.
        Uses OSRM road distance + published Indian fare structures.
        """
        road = await self._get_road_distance(origin, dest)
        if not road:
            logger.warning(f"Cannot estimate: no distance data for {origin}->{dest}")
            return []

        dist_km = road["distance_km"]
        drive_min = road["duration_min"]
        now_iso = datetime.now(timezone.utc).isoformat()
        origin_slug = slugify(origin)
        dest_slug = slugify(dest)

        estimates = []

        # --- FLIGHT (only if > 350 km) ---
        if dist_km > 350:
            estimates.append({
                "origin_city": origin,
                "destination_city": dest,
                "origin_slug": origin_slug,
                "destination_slug": dest_slug,
                "mode": "flight",
                "operator": "IndiGo / Air India",
                "price_min_inr": int(3000 + dist_km * 2),
                "price_max_inr": int(5000 + dist_km * 3),
                "duration_minutes": int((dist_km / 650) * 60 + 60),
                "departure_times": ["06:00", "10:00", "14:00", "18:00", "21:00"],
                "frequency": "Multiple daily",
                "booking_url": "https://www.ixigo.com",
                "source": "estimated",
                "scraped_at": now_iso,
            })

        # --- TRAIN (always available for Indian routes) ---
        # Indian Railways published fare rates (approx per km):
        #   Sleeper: ₹0.45/km base + reservation
        #   3AC: ₹1.10/km base + reservation
        #   2AC: ₹1.60/km base + reservation
        train_speed_kmph = 55
        estimates.append({
            "origin_city": origin,
            "destination_city": dest,
            "origin_slug": origin_slug,
            "destination_slug": dest_slug,
            "mode": "train",
            "operator": "Indian Railways (Shatabdi / Express)",
            "price_min_inr": int(150 + dist_km * 0.5),   # Sleeper class
            "price_max_inr": int(500 + dist_km * 1.5),   # 3AC / Chair Car
            "duration_minutes": int((dist_km / train_speed_kmph) * 60 + 30),
            "departure_times": ["06:15", "12:30", "17:00", "22:30"],
            "frequency": "Daily / Bi-weekly",
            "booking_url": "https://www.irctc.co.in",
            "source": "estimated",
            "scraped_at": now_iso,
        })

        # --- BUS (only if < 800 km) ---
        if dist_km < 800:
            bus_speed_kmph = 45
            estimates.append({
                "origin_city": origin,
                "destination_city": dest,
                "origin_slug": origin_slug,
                "destination_slug": dest_slug,
                "mode": "bus",
                "operator": "State Transport / Private Volvo AC",
                "price_min_inr": int(200 + dist_km * 1.2),   # State transport
                "price_max_inr": int(400 + dist_km * 2.5),   # Private Volvo AC
                "duration_minutes": int((dist_km / bus_speed_kmph) * 60 + 45),
                "departure_times": ["06:00", "14:00", "21:00", "22:30"],
                "frequency": "Multiple daily",
                "booking_url": "https://www.redbus.in",
                "source": "estimated",
                "scraped_at": now_iso,
            })

        # --- CAB (only if < 800 km) ---
        if dist_km < 800:
            cab = self._calculate_cab_fare(
                origin, dest, origin_slug, dest_slug, dist_km, drive_min, now_iso
            )
            if cab:
                estimates.append(cab)

        return estimates

    def _calculate_cab_fare(
        self, origin: str, dest: str,
        origin_slug: str, dest_slug: str,
        road_km: float, drive_min: float,
        now_iso: str
    ) -> dict:
        """
        Calculate realistic cab fare using OSRM road distance
        and Indian intercity cab pricing structure.
        """
        # Base rate per km
        rate_min = 12   # Economy hatchback
        rate_max = 16   # Sedan / SUV

        # Driver allowance + toll estimate (flat)
        driver_toll_allowance = 400

        # Hill station surcharge (extra fuel + permits)
        hill_surcharge = 0
        if dest.lower() in HILL_STATIONS or origin.lower() in HILL_STATIONS:
            hill_surcharge = 600

        price_min = int(road_km * rate_min + driver_toll_allowance + hill_surcharge)
        price_max = int(road_km * rate_max + driver_toll_allowance + hill_surcharge)

        return {
            "origin_city": origin,
            "destination_city": dest,
            "origin_slug": origin_slug,
            "destination_slug": dest_slug,
            "mode": "cab",
            "operator": "Intercity Cab (Sedan / SUV)",
            "price_min_inr": price_min,
            "price_max_inr": price_max,
            "duration_minutes": int(drive_min),
            "departure_times": [],
            "frequency": "On demand",
            "booking_url": "",
            "source": "estimated",
            "scraped_at": now_iso,
        }

    # ======================================================================
    # LAYER 2: Headful Playwright scrapers (no LLM, regex only)
    # ======================================================================

    async def _launch_headful_and_extract(self, url: str, wait_seconds: int = 8) -> str:
        """
        Launch a headful Chromium browser in a separate thread to avoid
        Windows asyncio subprocess limitation with Python 3.13 + uvicorn.
        """
        import threading

        async def _playwright_work():
            try:
                from playwright.async_api import async_playwright
            except ImportError:
                logger.warning("Playwright not installed — skipping live scrape.")
                return ""

            try:
                async with async_playwright() as p:
                    browser = await p.chromium.launch(
                        headless=False,
                        args=[
                            "--disable-blink-features=AutomationControlled",
                            "--no-first-run",
                            "--no-default-browser-check",
                        ]
                    )
                    context = await browser.new_context(
                        user_agent=random.choice(_USER_AGENTS),
                        viewport={"width": 1280, "height": 900},
                    )
                    page = await context.new_page()
                    await page.goto(url, wait_until="domcontentloaded", timeout=30000)

                    for _ in range(wait_seconds * 2):
                        await asyncio.sleep(0.5)
                        try:
                            text = await page.inner_text("body")
                            if len(text) > 1000:
                                break
                        except Exception:
                            pass

                    for _ in range(3):
                        await page.evaluate("window.scrollBy(0, window.innerHeight)")
                        await asyncio.sleep(0.5)

                    raw_text = await page.inner_text("body")
                    await browser.close()
                    return raw_text

            except Exception as e:
                logger.warning(f"Headful browser failed for {url}: {e}")
                return ""

        def _run_in_thread():
            loop = asyncio.new_event_loop()
            asyncio.set_event_loop(loop)
            try:
                return loop.run_until_complete(_playwright_work())
            finally:
                loop.close()

        try:
            loop = asyncio.get_event_loop()
            result = await loop.run_in_executor(None, _run_in_thread)
            return result or ""
        except Exception as e:
            logger.warning(f"Headful browser failed for {url}: {e}")
            return ""

    def _extract_prices_from_text(self, text: str) -> List[int]:
        """Extract all prices (₹/Rs/INR patterns) from raw text."""
        matches = _PRICE_PATTERN.findall(text)
        prices = []
        for m in matches:
            try:
                val = int(m.replace(",", "").split(".")[0])
                if 100 < val < 100000:  # Filter unreasonable values
                    prices.append(val)
            except ValueError:
                continue
        return sorted(prices)

    def _extract_durations_from_text(self, text: str) -> List[int]:
        """Extract all travel durations in minutes from raw text."""
        matches = _DURATION_PATTERN.findall(text)
        durations = []
        for m in matches:
            val = m.lower().strip()
            h, mins = 0, 0
            try:
                if "h" in val:
                    parts = val.split("h")
                    h_str = parts[0].strip()
                    h_str = "".join(c for c in h_str if c.isdigit())
                    if h_str:
                        h = int(h_str)
                    
                    if len(parts) > 1 and "m" in parts[1]:
                        m_str = parts[1].split("m")[0].strip()
                        m_str = "".join(c for c in m_str if c.isdigit())
                        if m_str:
                            mins = int(m_str)
                else:
                    continue
                
                total_mins = h * 60 + mins
                if 15 < total_mins < 3000:
                    durations.append(total_mins)
            except ValueError:
                continue
        return durations

    def _find_operators_in_text(self, text: str, keywords: List[str]) -> List[str]:
        """Find which operators/keywords appear in the text."""
        found = []
        for kw in keywords:
            if kw.lower() in text.lower():
                found.append(kw)
        return found

    async def _scrape_ixigo_flights_headful(self, origin: str, dest: str, est_flight: Optional[dict] = None) -> list[dict]:
        """Scrape Ixigo flights page using headful browser + regex."""
        travel_date = (date.today() + timedelta(days=30)).strftime("%Y%m%d")
        url = (
            f"https://www.ixigo.com/search/result/flight"
            f"/{origin}/{dest}/{travel_date}/1/0/0/E/OW"
        )

        raw_text = await self._launch_headful_and_extract(url, wait_seconds=10)
        if not raw_text or len(raw_text) < 500:
            return []

        prices = self._extract_prices_from_text(raw_text)
        operators = self._find_operators_in_text(raw_text, FLIGHT_OPERATORS)

        if not prices:
            return []

        # Filter flight-range prices (₹1,500 - ₹30,000 or based on estimates)
        min_limit = 1500
        max_limit = 30000
        if est_flight:
            min_limit = max(1500, int(est_flight["price_min_inr"] * 0.65))
            max_limit = max(8000, int(est_flight["price_max_inr"] * 2.0))

        flight_prices = [p for p in prices if min_limit <= p <= max_limit]
        if not flight_prices:
            return []

        # Process duration
        durations = self._extract_durations_from_text(raw_text)
        final_duration = None
        if est_flight:
            est_dur = est_flight["duration_minutes"]
            valid_durations = [d for d in durations if int(est_dur * 0.4) <= d <= int(est_dur * 2.5)]
            if valid_durations:
                final_duration = int(statistics.median(valid_durations))
            else:
                final_duration = est_dur
        else:
            if durations:
                final_duration = int(statistics.median(durations))

        origin_slug = slugify(origin)
        dest_slug = slugify(dest)
        now_iso = datetime.now(timezone.utc).isoformat()

        records = []
        operator_str = " / ".join(operators[:3]) if operators else "Multiple Airlines"

        records.append({
            "origin_city": origin,
            "destination_city": dest,
            "origin_slug": origin_slug,
            "destination_slug": dest_slug,
            "mode": "flight",
            "operator": operator_str,
            "price_min_inr": min(flight_prices),
            "price_max_inr": max(flight_prices),
            "duration_minutes": final_duration,
            "departure_times": [],
            "frequency": "Multiple daily",
            "booking_url": url,
            "source": "ixigo",
            "scraped_at": now_iso,
        })

        return records

    async def _scrape_ixigo_trains_headful(self, origin: str, dest: str, est_train: Optional[dict] = None) -> list[dict]:
        """Scrape Ixigo trains page using headful browser + regex."""
        url = f"https://www.ixigo.com/train/search/result?from={origin}&to={dest}"

        raw_text = await self._launch_headful_and_extract(url, wait_seconds=10)
        if not raw_text or len(raw_text) < 500:
            return []

        prices = self._extract_prices_from_text(raw_text)
        operators = self._find_operators_in_text(raw_text, TRAIN_KEYWORDS)

        if not prices:
            return []

        # Filter train-range prices (₹100 - ₹8,000 or based on estimates)
        min_limit = 100
        max_limit = 8000
        if est_train:
            min_limit = max(100, int(est_train["price_min_inr"] * 0.5))
            max_limit = max(1000, int(est_train["price_max_inr"] * 2.0))

        train_prices = [p for p in prices if min_limit <= p <= max_limit]
        if not train_prices:
            return []

        # Process duration
        durations = self._extract_durations_from_text(raw_text)
        final_duration = None
        if est_train:
            est_dur = est_train["duration_minutes"]
            valid_durations = [d for d in durations if int(est_dur * 0.4) <= d <= int(est_dur * 2.5)]
            if valid_durations:
                final_duration = int(statistics.median(valid_durations))
            else:
                final_duration = est_dur
        else:
            if durations:
                final_duration = int(statistics.median(durations))

        origin_slug = slugify(origin)
        dest_slug = slugify(dest)
        now_iso = datetime.now(timezone.utc).isoformat()

        operator_str = " / ".join(operators[:3]) if operators else "Indian Railways"

        return [{
            "origin_city": origin,
            "destination_city": dest,
            "origin_slug": origin_slug,
            "destination_slug": dest_slug,
            "mode": "train",
            "operator": operator_str,
            "price_min_inr": min(train_prices),
            "price_max_inr": max(train_prices),
            "duration_minutes": final_duration,
            "departure_times": [],
            "frequency": "Daily / Bi-weekly",
            "booking_url": url,
            "source": "ixigo",
            "scraped_at": now_iso,
        }]

    async def _scrape_redbus_headful(self, origin: str, dest: str, est_bus: Optional[dict] = None) -> list[dict]:
        """Scrape RedBus page using headful browser + regex."""
        travel_date = (date.today() + timedelta(days=30)).strftime("%d-%b-%Y")
        url = (
            f"https://www.redbus.in/bus-tickets"
            f"/{origin.lower()}-to-{dest.lower()}"
            f"?fromCityName={origin}&toCityName={dest}"
            f"&doj={travel_date}"
        )

        raw_text = await self._launch_headful_and_extract(url, wait_seconds=10)
        if not raw_text or len(raw_text) < 500:
            return []

        prices = self._extract_prices_from_text(raw_text)
        operators = self._find_operators_in_text(raw_text, BUS_OPERATORS)

        if not prices:
            return []

        # Filter bus-range prices (₹100 - ₹5,000 or based on estimates)
        min_limit = 100
        max_limit = 5000
        if est_bus:
            min_limit = max(250, int(est_bus["price_min_inr"] * 0.65))
            max_limit = max(1000, int(est_bus["price_max_inr"] * 2.0))

        bus_prices = [p for p in prices if min_limit <= p <= max_limit]
        if not bus_prices:
            return []

        # Process duration
        durations = self._extract_durations_from_text(raw_text)
        final_duration = None
        if est_bus:
            est_dur = est_bus["duration_minutes"]
            valid_durations = [d for d in durations if int(est_dur * 0.4) <= d <= int(est_dur * 2.5)]
            if valid_durations:
                final_duration = int(statistics.median(valid_durations))
            else:
                final_duration = est_dur
        else:
            if durations:
                final_duration = int(statistics.median(durations))

        origin_slug = slugify(origin)
        dest_slug = slugify(dest)
        now_iso = datetime.now(timezone.utc).isoformat()

        operator_str = " / ".join(operators[:3]) if operators else "Multiple Bus Operators"

        return [{
            "origin_city": origin,
            "destination_city": dest,
            "origin_slug": origin_slug,
            "destination_slug": dest_slug,
            "mode": "bus",
            "operator": operator_str,
            "price_min_inr": min(bus_prices),
            "price_max_inr": max(bus_prices),
            "duration_minutes": final_duration,
            "departure_times": [],
            "frequency": "Multiple daily",
            "booking_url": url,
            "source": "redbus",
            "scraped_at": now_iso,
        }]

    # ======================================================================
    # Database persistence
    # ======================================================================

    async def save_to_db(self, records: list[dict], destination_slug: str):
        if not records:
            return
        await self.upsert(
            "transport_options", records,
            ["origin_slug", "destination_slug", "mode", "operator"]
        )
        from core.supabase_client import db
        pairs = set((r["origin_slug"], r["destination_slug"]) for r in records)
        for origin_slug, dest_slug in pairs:
            db.table("city_pairs_index").upsert({
                "origin_slug": origin_slug,
                "destination_slug": dest_slug,
                "last_scraped": datetime.now(timezone.utc).isoformat(),
                "scrape_status": "done"
            }, on_conflict="origin_slug,destination_slug").execute()
