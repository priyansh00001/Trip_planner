"""
Edge Cases and Verification Test Suite for Safarnama Backend
Tests:
1. Flow A: Itinerary with selected places (verifies selected places are whitelisted and included).
2. Flow B: Skip & Let AI Decide (destination in DB, validator validates and filters).
3. Flow C: Destination not in DB (validator skips validation, trust AI entirely).
"""

import asyncio
import json
import httpx

BASE_URL = "http://localhost:8000"

EDGE_CASES = [
    {
        "name": "Flow A: Itinerary with Selected Places (Goa)",
        "payload": {
            "destination": "Goa",
            "origin_city": "Mumbai",
            "start_date": "2025-12-20",
            "end_date": "2025-12-22",
            "budget_usd": 500,
            "travelers": 2,
            "style": "adventure",
            "selected_places": [
                {
                    "name": "Baga Beach",
                    "category": "Beach",
                    "description": "Famous beach with watersports.",
                    "lat": 15.5522,
                    "lng": 73.7516
                },
                {
                    "name": "Calangute Beach",
                    "category": "Beach",
                    "description": "Busiest beach in North Goa.",
                    "lat": 15.5422,
                    "lng": 73.7554
                }
            ],
            "confirmed_stay": None,
            "selected_transport": None,
            "transport_cost_inr": 0
        }
    },
    {
        "name": "Flow B: Skip & Let AI Decide (Goa - In DB)",
        "payload": {
            "destination": "Goa",
            "origin_city": "Mumbai",
            "start_date": "2025-12-20",
            "end_date": "2025-12-22",
            "budget_usd": 500,
            "travelers": 2,
            "style": "balanced",
            "selected_places": [],
            "confirmed_stay": None,
            "selected_transport": None,
            "transport_cost_inr": 0
        }
    },
    {
        "name": "Flow C: Destination not in DB (Shimla)",
        "payload": {
            "destination": "Shimla",
            "origin_city": "Delhi",
            "start_date": "2025-12-20",
            "end_date": "2025-12-22",
            "budget_usd": 400,
            "travelers": 2,
            "style": "relaxation",
            "selected_places": [],
            "confirmed_stay": None,
            "selected_transport": None,
            "transport_cost_inr": 0
        }
    }
]

async def run_test_case(case: dict):
    name = case["name"]
    payload = case["payload"]
    print(f"\n{'='*70}")
    print(f"🚀 Running: {name}")
    print(f"{'='*70}")

    try:
        async with httpx.AsyncClient(timeout=150.0) as client:
            async with client.stream(
                "POST",
                f"{BASE_URL}/api/plan",
                json=payload,
                headers={"Content-Type": "application/json"},
            ) as response:
                if response.status_code != 200:
                    print(f"  ❌ HTTP Error: {response.status_code}")
                    return False

                final_plan = None
                async for line in response.aiter_lines():
                    if not line.strip():
                        continue
                    if line.startswith("data:"):
                        data_str = line[5:].strip()
                        try:
                            data = json.loads(data_str)
                        except json.JSONDecodeError:
                            continue

                        if "agent" in data:
                            print(f"  ⚙️  [{data.get('agent')}] {data.get('message', '')}")
                        if "days" in data:
                            final_plan = data

                if not final_plan:
                    print("  ❌ Fail: No final itinerary found in response streams.")
                    return False

                days = final_plan.get("days", [])
                total_activities = sum(len(d.get("activities", [])) for d in days)
                
                print(f"\n  📝 Results Summary:")
                print(f"     Destination : {final_plan.get('destination', 'N/A')}")
                print(f"     Days        : {len(days)}")
                print(f"     Activities  : {total_activities}")
                
                # Verify Flow-specific constraints
                if "Selected Places" in name:
                    # Verify selected places are included in the itinerary
                    selected_names = [p["name"].lower().strip() for p in payload["selected_places"]]
                    itinerary_activity_names = []
                    for d in days:
                        for a in d.get("activities", []):
                            itinerary_activity_names.append(a.get("name", "").lower().strip())
                    
                    missing_places = [name for name in selected_names if not any(name in it_name for it_name in itinerary_activity_names)]
                    if missing_places:
                        print(f"  ❌ Fail: Some user-selected places were missing: {missing_places}")
                        return False
                    else:
                        print("  ✅ Pass: All user-selected places successfully included in the itinerary!")
                
                elif "Skip & Let AI Decide" in name:
                    # Should produce a rich itinerary verified by validator
                    if total_activities >= len(days):
                        print(f"  ✅ Pass: AI generated a complete itinerary with {total_activities} validated activities.")
                    else:
                        print(f"  ❌ Fail: Too few activities returned ({total_activities})")
                        return False
                
                elif "not in DB" in name:
                    # Should skip validator or not fail due to missing database data
                    if total_activities >= len(days):
                        print(f"  ✅ Pass: Pure AI generated itinerary correctly with {total_activities} activities.")
                    else:
                        print(f"  ❌ Fail: Too few activities returned ({total_activities})")
                        return False
                
                return True

    except Exception as e:
        print(f"  ❌ Error encountered: {e}")
        return False

async def main():
    print("==========================================================")
    print("Safarnama Edge Case & Full Application Test Suite")
    print("==========================================================")
    
    success_count = 0
    for case in EDGE_CASES:
        success = await run_test_case(case)
        if success:
            success_count += 1
            
    print(f"\n{'='*70}")
    print(f"🏆 Final Results: {success_count}/{len(EDGE_CASES)} Edge Cases Passed")
    print(f"{'='*70}")

if __name__ == "__main__":
    asyncio.run(main())
