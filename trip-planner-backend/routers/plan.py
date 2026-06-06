from fastapi import APIRouter, Header, HTTPException, Request
from fastapi.responses import StreamingResponse
from sse_starlette.sse import EventSourceResponse
from core.models import TripRequest
from graph.orchestrator import trip_graph
from graph.state import TripState
from vector_store.faiss_store import trip_store
import json, asyncio, os

router = APIRouter()

# Human-readable status messages
NODE_STATUS_MESSAGES = {
    "retriever": "Loading destination data...",
    "weather": "Fetching weather forecast...",
    "flights": "Checking flight options...",
    "currency": "Getting currency rates...",
    "web_search": "Researching destination...",
    "itinerary": "Building your itinerary...",
    "budget": "Calculating budget breakdown...",
    "validator": "Validating itinerary...",
    "assemble": "Finalizing your trip...",
}

# ── Duplicate request guard ──────────────────────────────────────────────────
# Prevents the same trip request from running the full LLM pipeline twice
# simultaneously (e.g. React StrictMode double-invoke or frontend retry).
_in_flight: set[str] = set()

from core.rate_limit import limiter

@router.post("/plan")
@limiter.limit("5/minute")
async def plan_trip(
    request: Request,
    req: TripRequest,
    x_internal_token: str | None = Header(None, alias="X-Internal-Token"),
):
    # Validate internal token when configured
    expected_token = os.environ.get("INTERNAL_API_TOKEN", "")
    if expected_token and x_internal_token != expected_token:
        raise HTTPException(status_code=403, detail="Forbidden")

    # ── Check vector store cache first ──────────────────────────────────────
    days = (
        (lambda a, b: abs((
            __import__("datetime").date.fromisoformat(b) -
            __import__("datetime").date.fromisoformat(a)
        ).days))(req.start_date, req.end_date)
    )
    cached = trip_store.search(req.destination, req.style, days)
    if cached and isinstance(cached, dict) and cached.get("days"):
        async def cached_stream():
            yield {"event": "status", "data": json.dumps({"agent": "cache", "status": "hit", "message": "Loaded from cache"})}
            yield {"event": "result", "data": json.dumps(cached)}
        return EventSourceResponse(cached_stream())

    # ── Duplicate in-flight request guard ───────────────────────────────────
    request_key = f"{req.destination}:{req.start_date}:{req.end_date}:{req.travelers}"
    if request_key in _in_flight:
        raise HTTPException(status_code=429, detail="A duplicate request is already in progress. Please wait.")
    _in_flight.add(request_key)

    async def event_stream():
        try:
            budget_inr = int(req.budget_usd * 83)
            transport_cost = req.transport_cost_inr or 0
            remaining_budget = budget_inr - (transport_cost * 2)
            req.remaining_budget_inr = remaining_budget

            initial_state: TripState = {
                "request": req,
                "origin_city": req.origin_city,
                "selected_transport": req.selected_transport,
                "transport_cost_inr": transport_cost,
                "remaining_budget_inr": remaining_budget,
                "weather": None, "flights": None,
                "places": None, "currency": None,
                "web_search": None, "hotels": None,
                "itinerary": None, "errors": [], "final_plan": None,
                # RAG pipeline fields
                "retrieved_context": None,
                "budget_breakdown": None,
                "warnings": [],
                "validation_report": None,
                "data_freshness": None,
            }

            yield {"event": "status", "data": json.dumps({"agent": "orchestrator", "status": "started", "message": "Starting trip planning..."})}

            # Accumulate state from stream chunks instead of re-running the graph
            accumulated_state = dict(initial_state)
            async for chunk in trip_graph.astream(initial_state):
                node_name = list(chunk.keys())[0]
                # Merge each node's output into the accumulated state
                accumulated_state.update(chunk[node_name])
                message = NODE_STATUS_MESSAGES.get(node_name, f"Running {node_name}...")
                yield {"event": "status", "data": json.dumps({"agent": node_name, "status": "done", "message": message})}
                await asyncio.sleep(0)

            # Extract final_plan from the accumulated state (no second graph run!)
            plan = accumulated_state.get("final_plan", {})

            # Add data_freshness from accumulated state
            data_freshness = accumulated_state.get("data_freshness")
            if data_freshness:
                plan["data_freshness"] = data_freshness

            # Save to vector store for future cache hits (only if plan has valid days)
            if isinstance(plan, dict) and plan.get("days"):
                trip_store.add_trip(req.destination, req.style, days, plan)

            yield {"event": "result", "data": json.dumps(plan)}

        finally:
            # Always release the in-flight lock, even if an exception occurs
            _in_flight.discard(request_key)

    return EventSourceResponse(event_stream())