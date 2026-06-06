"""
Phase 1 Verification Test
Tests that the itinerary pipeline produces activities for destinations
whether or not they're in the DB.
"""

import asyncio
import json
import httpx

BASE_URL = "http://localhost:8000"

TEST_CASES = [
    {
        "name": "Goa - Adventure (likely partially in DB)",
        "payload": {
            "destination": "Goa",
            "origin_city": "Mumbai",
            "start_date": "2025-12-20",
            "end_date": "2025-12-23",
            "budget_usd": 500,
            "travelers": 2,
            "style": "adventure",
            "selected_places": [],
            "confirmed_stay": None,
            "selected_transport": None,
            "transport_cost_inr": 0
        }
    },
    {
        "name": "Jaipur - Cultural (likely partially in DB)",
        "payload": {
            "destination": "Jaipur",
            "origin_city": "Delhi",
            "start_date": "2025-12-20",
            "end_date": "2025-12-22",
            "budget_usd": 300,
            "travelers": 2,
            "style": "cultural",
            "selected_places": [],
            "confirmed_stay": None,
            "selected_transport": None,
            "transport_cost_inr": 0
        }
    },
    {
        "name": "Coorg - Relaxation (likely NOT in DB)",
        "payload": {
            "destination": "Coorg",
            "origin_city": "Bangalore",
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
    },
]


async def test_itinerary(case: dict):
    name = case["name"]
    payload = case["payload"]
    print(f"\n{'='*60}")
    print(f"🧪 Testing: {name}")
    print(f"{'='*60}")

    results = {
        "days_received": 0,
        "total_activities": 0,
        "validator_note": "",
        "is_fallback": False,
        "error": None,
    }

    try:
        async with httpx.AsyncClient(timeout=120.0) as client:
            async with client.stream(
                "POST",
                f"{BASE_URL}/api/plan",
                json=payload,
                headers={"Content-Type": "application/json"},
            ) as response:
                if response.status_code != 200:
                    print(f"  ❌ HTTP {response.status_code}")
                    results["error"] = f"HTTP {response.status_code}"
                    return results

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

                        # SSE status events
                        if "agent" in data:
                            note = data.get("message", "")
                            print(f"  ⚙️  [{data.get('agent')}] {note}")

                        # Final result (has 'days' key)
                        if "days" in data:
                            final_plan = data

                if not final_plan:
                    print("  ❌ No final plan received")
                    results["error"] = "No plan in response"
                    return results

                days = final_plan.get("days", [])
                results["days_received"] = len(days)
                results["is_fallback"] = final_plan.get("_fallback", False)

                total_activities = sum(len(d.get("activities", [])) for d in days)
                results["total_activities"] = total_activities

                # Print summary
                print(f"\n  📋 Result Summary:")
                print(f"     Trip Title : {final_plan.get('tripTitle', 'N/A')}")
                print(f"     Days       : {len(days)}")
                print(f"     Activities : {total_activities}")
                print(f"     Fallback?  : {'⚠️ YES' if results['is_fallback'] else '✅ NO (AI-generated)'}")

                if total_activities == 0:
                    print(f"  ❌ FAIL — 0 activities! Validator likely stripped everything.")
                elif total_activities < len(days):
                    print(f"  ⚠️  WARNING — fewer activities than days ({total_activities} < {len(days)})")
                else:
                    print(f"  ✅ PASS — {total_activities} activities across {len(days)} days")

                # Show day breakdown
                for day in days:
                    acts = day.get("activities", [])
                    act_names = [a.get("name", "?") for a in acts]
                    print(f"     Day {day.get('dayNumber')}: {len(acts)} activities → {', '.join(act_names[:3])}{'...' if len(act_names) > 3 else ''}")

    except httpx.ConnectError:
        print(f"  ❌ Cannot connect to backend at {BASE_URL}")
        print(f"     Make sure uvicorn is running: uvicorn main:app --reload")
        results["error"] = "Connection refused"
    except Exception as e:
        print(f"  ❌ Exception: {e}")
        results["error"] = str(e)

    return results


async def run_all_tests():
    print("\n🚀 Safarnama Phase 1 Verification Tests")
    print("   Testing: Validator fix + AI fallback prompt")
    print(f"   Backend: {BASE_URL}")

    all_results = []
    for case in TEST_CASES:
        result = await test_itinerary(case)
        all_results.append((case["name"], result))

    # Final summary
    print(f"\n{'='*60}")
    print("📊 FINAL SUMMARY")
    print(f"{'='*60}")
    passed = 0
    for name, result in all_results:
        if result.get("error"):
            status = "❌ ERROR"
        elif result["total_activities"] == 0:
            status = "❌ FAIL (0 activities)"
        elif result["total_activities"] < result["days_received"]:
            status = f"⚠️  PARTIAL ({result['total_activities']} activities)"
        else:
            status = f"✅ PASS ({result['total_activities']} activities)"
            passed += 1
        print(f"  {status} — {name}")

    print(f"\n  {passed}/{len(TEST_CASES)} tests passed")
    if passed == len(TEST_CASES):
        print("  🎉 Phase 1 is fully working!")
    else:
        print("  ⚠️  Some issues remain — check the output above.")


if __name__ == "__main__":
    asyncio.run(run_all_tests())
