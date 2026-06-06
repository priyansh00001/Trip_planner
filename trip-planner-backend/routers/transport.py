import asyncio
import logging
from datetime import datetime, timezone, timedelta
from typing import Optional, Dict, List

from fastapi import APIRouter, BackgroundTasks, Header, HTTPException, Query
from pydantic import BaseModel

from core.models import TransportOption, TransportSearchResponse
from core.supabase_client import db
from scrapers.transport_scraper import TransportScraper, slugify

logger = logging.getLogger(__name__)
router = APIRouter()

class TriggerRequest(BaseModel):
    origin: str
    destination: str


async def bg_scrape_task(origin: str, destination: str):
    """Background task: scrape live transport data and save to DB."""
    origin_slug = slugify(origin)
    destination_slug = slugify(destination)
    try:
        # Mark index as scraping
        db.table("city_pairs_index").upsert({
            "origin_slug": origin_slug,
            "destination_slug": destination_slug,
            "scrape_status": "scraping",
            "last_scraped": datetime.now(timezone.utc).isoformat()
        }, on_conflict="origin_slug,destination_slug").execute()

        scraper = TransportScraper()
        records = await scraper._scrape_pair(origin, destination)

        # Save to DB
        await scraper.save_to_db(records, destination_slug)
        logger.info(f"Background scrape for {origin} -> {destination} finished. Saved {len(records)} records.")
    except Exception as e:
        logger.error(f"Background scrape failed for {origin} -> {destination}: {e}")
        db.table("city_pairs_index").upsert({
            "origin_slug": origin_slug,
            "destination_slug": destination_slug,
            "scrape_status": "failed",
            "last_scraped": datetime.now(timezone.utc).isoformat()
        }, on_conflict="origin_slug,destination_slug").execute()


@router.get("/transport", response_model=TransportSearchResponse)
async def get_transport(
    origin: str = Query(..., min_length=2),
    destination: str = Query(..., min_length=2),
    travel_date: Optional[str] = None,
    background_tasks: BackgroundTasks = None
):
    origin_slug = slugify(origin)
    destination_slug = slugify(destination)

    # 1. Check city pair index for scraping status and last_scraped
    index_res = db.table("city_pairs_index")\
                  .select("*")\
                  .eq("origin_slug", origin_slug)\
                  .eq("destination_slug", destination_slug)\
                  .execute()

    index_entry = index_res.data[0] if index_res.data else None

    is_stale = True
    scraping_in_progress = False
    data_freshness = None

    if index_entry:
        last_scraped_str = index_entry.get("last_scraped")
        status = index_entry.get("scrape_status", "pending")
        if last_scraped_str:
            last_scraped = datetime.fromisoformat(last_scraped_str.replace("Z", "+00:00"))
            data_freshness = last_scraped_str
            # Fresh if scraped within last 12 hours
            if datetime.now(timezone.utc) - last_scraped < timedelta(hours=12) and status == "done":
                is_stale = False

        if status == "scraping":
            scraping_in_progress = True
            is_stale = False  # Don't fire another if already scraping

    # 2. Fetch existing transport options from DB
    options_res = db.table("transport_options")\
                    .select("*")\
                    .eq("origin_slug", origin_slug)\
                    .eq("destination_slug", destination_slug)\
                    .order("price_min_inr", desc=False)\
                    .execute()

    records = options_res.data or []

    # 3. Determine data_source based on DB records
    has_live_data = any(r.get("source") not in ("estimated", None, "") for r in records)
    has_any_data = len(records) > 0

    # 4. If DB is empty or stale, generate instant estimates + trigger background scrape
    if not has_any_data or is_stale:
        if not has_any_data:
            # No data at all: generate estimates synchronously for instant response
            scraper = TransportScraper()
            estimates = await scraper._estimate_all_modes(origin, destination)
            records = estimates
            logger.info(f"Generated {len(estimates)} instant estimates for {origin}->{destination}")

        # Trigger background scrape (if not already scraping)
        if not scraping_in_progress:
            scraping_in_progress = True
            if background_tasks:
                background_tasks.add_task(bg_scrape_task, origin, destination)
            else:
                asyncio.create_task(bg_scrape_task(origin, destination))

    # 5. Group records by mode and determine overall data_source
    grouped_options: Dict[str, List[TransportOption]] = {
        "flight": [],
        "train": [],
        "bus": [],
        "cab": []
    }

    for r in records:
        mode = r.get("mode")
        if mode in grouped_options:
            source = r.get("source", "estimated")
            # Determine per-option data_source
            if source in ("ixigo", "redbus"):
                opt_data_source = "live"
            elif source == "estimated":
                opt_data_source = "estimated"
            else:
                opt_data_source = "typical"

            grouped_options[mode].append(TransportOption(
                mode=mode,
                operator=r.get("operator") or "",
                price_min_inr=r.get("price_min_inr") or 0,
                price_max_inr=r.get("price_max_inr") or 0,
                duration_minutes=r.get("duration_minutes"),
                departure_times=r.get("departure_times") or [],
                frequency=r.get("frequency") or "",
                booking_url=r.get("booking_url") or "",
                source=source,
                data_freshness=r.get("scraped_at") or "",
                data_source=opt_data_source,
            ))

    # 6. Determine overall response data_source
    if has_live_data:
        overall_data_source = "live"
    elif has_any_data and not is_stale:
        overall_data_source = "typical"
    else:
        overall_data_source = "estimated"

    # 7. Build message
    message = ""
    if scraping_in_progress and overall_data_source == "estimated":
        message = "⚡ Fetching live prices... Estimates shown below."
    elif scraping_in_progress:
        message = "Refreshing transport data in background..."
    elif overall_data_source == "estimated":
        message = "📊 Showing typical fare ranges. Check booking sites for exact prices."

    return TransportSearchResponse(
        origin=origin,
        destination=destination,
        options=grouped_options,
        scraping_in_progress=scraping_in_progress,
        data_freshness=data_freshness,
        message=message,
        data_source=overall_data_source,
    )


@router.post("/transport/trigger", status_code=202)
async def trigger_transport(
    body: TriggerRequest,
    background_tasks: BackgroundTasks,
    x_admin_secret: str = Header(..., alias="X-Admin-Secret")
):
    import os
    expected_secret = os.environ.get("ADMIN_SECRET", "")
    if not expected_secret or x_admin_secret != expected_secret:
        raise HTTPException(status_code=401, detail="Unauthorized")

    background_tasks.add_task(bg_scrape_task, body.origin, body.destination)
    return {"message": "Scraping triggered successfully"}
