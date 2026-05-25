"""Ex5 tools. Four tools the agent uses to research an Edinburgh booking.

Each tool:
  1. Reads its fixture from sample_data/ (DO NOT modify the fixtures).
  2. Logs its arguments and output into _TOOL_CALL_LOG (see integrity.py).
  3. Returns a ToolResult with success=True/False, output=dict, summary=str.

The grader checks for:
  * Correct parallel_safe flags (reads True, generate_flyer False).
  * Every tool's results appear in _TOOL_CALL_LOG.
  * Tools fail gracefully on missing fixtures or bad inputs (ToolError,
    not RuntimeError).
"""

from __future__ import annotations

import json
from pathlib import Path

from sovereign_agent.session.directory import Session
from sovereign_agent.tools.registry import ToolError, ToolRegistry, ToolResult, _RegisteredTool

from starter.edinburgh_research.integrity import record_tool_call

_SAMPLE_DATA = Path(__file__).parent / "sample_data"


# ---------------------------------------------------------------------------
# TODO 1 — venue_search
# ---------------------------------------------------------------------------
def venue_search(near: str, party_size: int, budget_max_gbp: int = 1000) -> ToolResult:
    """Search for Edinburgh venues near <near> that can seat the party.

    Reads sample_data/venues.json. Filters by:
      * open_now == True
      * area contains <near> (case-insensitive substring match)
      * seats_available_evening >= party_size
      * hire_fee_gbp + min_spend_gbp <= budget_max_gbp

    Returns a ToolResult with:
      output: {"near": ..., "party_size": ..., "results": [<venue dicts>], "count": int}
      summary: "venue_search(<near>, party=<N>): <count> result(s)"

    MUST call record_tool_call(...) before returning so the integrity
    check can see what data was produced.
    """
    venues_file = _SAMPLE_DATA / "venues.json"
    if not venues_file.exists():
        raise ToolError("SA_TOOL_DEPENDENCY_MISSING")

    with venues_file.open("r", encoding="utf-8") as f:
        venues = json.load(f)

    results = []
    for v in venues:
        if not v.get("open_now"):
            continue
        if near.lower() not in v.get("area", "").lower():
            continue
        if v.get("seats_available_evening", 0) < party_size:
            continue
        cost = v.get("hire_fee_gbp", 0) + v.get("min_spend_gbp", 0)
        if cost > budget_max_gbp:
            continue
        results.append(v)

    output = {"near": near, "party_size": party_size, "results": results, "count": len(results)}
    summary = f"venue_search({near}, party={party_size}): {len(results)} result(s)"
    record_tool_call(
        "venue_search",
        {"near": near, "party_size": party_size, "budget_max_gbp": budget_max_gbp},
        output,
    )
    return ToolResult(success=True, output=output, summary=summary)


# ---------------------------------------------------------------------------
# TODO 2 — get_weather
# ---------------------------------------------------------------------------
def get_weather(city: str, date: str) -> ToolResult:
    """Look up the scripted weather for <city> on <date> (YYYY-MM-DD).

    Reads sample_data/weather.json. Returns:
      output: {"city": str, "date": str, "condition": str, "temperature_c": int, ...}
      summary: "get_weather(<city>, <date>): <condition>, <temp>C"

    If the city or date is not in the fixture, return success=False with
    a clear ToolError (SA_TOOL_INVALID_INPUT). Do NOT raise.

    MUST call record_tool_call(...) before returning.
    """
    weather_file = _SAMPLE_DATA / "weather.json"
    if not weather_file.exists():
        raise ToolError("SA_TOOL_DEPENDENCY_MISSING")

    with weather_file.open("r", encoding="utf-8") as f:
        weather_data = json.load(f)

    city_data = weather_data.get(city.lower())
    if city_data is None or date not in city_data:
        record_tool_call("get_weather", {"city": city, "date": date}, {})
        return ToolResult(
            success=False,
            output={},
            summary=f"get_weather({city}, {date}): Not found",
            error=ToolError("SA_TOOL_INVALID_INPUT"),
        )

    output = weather_data[city.lower()][date].copy()
    output["city"] = city
    output["date"] = date
    condition = output.get("condition")
    temp = output.get("temperature_c")
    summary = f"get_weather({city}, {date}): {condition}, {temp}C"

    record_tool_call("get_weather", {"city": city, "date": date}, output)
    return ToolResult(success=True, output=output, summary=summary)


# ---------------------------------------------------------------------------
# TODO 3 — calculate_cost
# ---------------------------------------------------------------------------
def calculate_cost(
    venue_id: str,
    party_size: int,
    duration_hours: int,
    catering_tier: str = "bar_snacks",
) -> ToolResult:
    """Compute the total cost for a booking.

    Formula:
      base_per_head = base_rates_gbp_per_head[catering_tier]
      venue_mult    = venue_modifiers[venue_id]
      subtotal      = base_per_head * venue_mult * party_size * max(1, duration_hours)
      service       = subtotal * service_charge_percent / 100
      total         = subtotal + service + <venue's hire_fee_gbp + min_spend_gbp>
      deposit_rule  = per deposit_policy thresholds

    Returns:
      output: {
        "venue_id": str,
        "party_size": int,
        "duration_hours": int,
        "catering_tier": str,
        "subtotal_gbp": int,
        "service_gbp": int,
        "total_gbp": int,
        "deposit_required_gbp": int,
      }
      summary: "calculate_cost(<venue>, <party>): total £<N>, deposit £<M>"

    MUST call record_tool_call(...) before returning.
    """
    catering_file = _SAMPLE_DATA / "catering.json"
    venues_file = _SAMPLE_DATA / "venues.json"
    if not catering_file.exists() or not venues_file.exists():
        raise ToolError("SA_TOOL_DEPENDENCY_MISSING")

    with catering_file.open("r", encoding="utf-8") as f:
        catering_data = json.load(f)

    with venues_file.open("r", encoding="utf-8") as f:
        venues_data = json.load(f)

    venue = next((v for v in venues_data if v["id"] == venue_id), None)
    if not venue:
        record_tool_call(
            "calculate_cost",
            {
                "venue_id": venue_id,
                "party_size": party_size,
                "duration_hours": duration_hours,
                "catering_tier": catering_tier,
            },
            {},
        )
        return ToolResult(
            success=False,
            output={},
            summary=f"calculate_cost({venue_id}): Not found",
            error=ToolError("SA_TOOL_INVALID_INPUT"),
        )

    base_per_head = catering_data["base_rates_gbp_per_head"].get(catering_tier, 0)
    venue_mult = catering_data["venue_modifiers"].get(venue_id, 1.0)
    subtotal = base_per_head * venue_mult * party_size * max(1, duration_hours)
    service_charge_percent = catering_data.get("service_charge_percent", 10)
    service = subtotal * service_charge_percent / 100

    hire_fee = venue.get("hire_fee_gbp", 0)
    min_spend = venue.get("min_spend_gbp", 0)

    # Minimum spend applies to the food and drink (subtotal + service).
    # The hire fee is added on top.
    base_cost = subtotal + service
    total = max(base_cost, min_spend) + hire_fee

    if total < 300:
        deposit_rule_val = 0
    elif total <= 1000:
        deposit_rule_val = total * 0.20
    else:
        deposit_rule_val = total * 0.30

    output = {
        "venue_id": venue_id,
        "party_size": party_size,
        "duration_hours": duration_hours,
        "catering_tier": catering_tier,
        "subtotal_gbp": int(subtotal),
        "service_gbp": int(service),
        "total_gbp": int(total),
        "deposit_required_gbp": int(deposit_rule_val),
    }
    summary = f"calculate_cost({venue_id}, {party_size}): total £{int(total)}, deposit £{int(deposit_rule_val)}"
    record_tool_call(
        "calculate_cost",
        {
            "venue_id": venue_id,
            "party_size": party_size,
            "duration_hours": duration_hours,
            "catering_tier": catering_tier,
        },
        output,
    )
    return ToolResult(success=True, output=output, summary=summary)


# ---------------------------------------------------------------------------
# TODO 4 — generate_flyer
# ---------------------------------------------------------------------------
def generate_flyer(session: Session, event_details: dict) -> ToolResult:
    """Produce an HTML flyer and write it to workspace/flyer.html.

    event_details is expected to contain at least:
      venue_name, venue_address, date, time, party_size, condition,
      temperature_c, total_gbp, deposit_required_gbp

    Write a self-contained HTML flyer (inline CSS, no external assets). Tag every key fact with data-testid="<n>" so the integrity check can parse it.

    Write a formatted HTML flyer with an H1 title, the event
    facts, a weather summary, and the cost breakdown.

    Returns:
      output: {"path": "workspace/flyer.html", "bytes_written": int}
      summary: "generate_flyer: wrote <path> (<N> chars)"

    MUST call record_tool_call(...) before returning — the integrity
    check compares the flyer's contents against earlier tool outputs.

    IMPORTANT: this tool MUST be registered with parallel_safe=False
    because it writes a file.
    """
    flyer_path = session.workspace_dir / "flyer.html"

    html = f"""<html>
<head>
<title>Event Flyer</title>
<style>
  body {{ font-family: sans-serif; padding: 20px; }}
  h1 {{ color: #333; }}
</style>
</head>
<body>
<h1><span data-testid="venue_name">{event_details.get("venue_name", "")}</span></h1>
<p>Address: <span data-testid="venue_address">{event_details.get("venue_address", "")}</span></p>
<p>Date: <span data-testid="date">{event_details.get("date", "")}</span></p>
<p>Time: <span data-testid="time">{event_details.get("time", "")}</span></p>
<p>Party Size: <span data-testid="party_size">{event_details.get("party_size", "")}</span></p>
<p>Weather: <span data-testid="condition">{event_details.get("condition", "")}</span>, <span data-testid="temperature_c">{event_details.get("temperature_c", "")}</span>C</p>
<p>Total: £<span data-testid="total_gbp">{event_details.get("total_gbp", "")}</span></p>
<p>Deposit: £<span data-testid="deposit_required_gbp">{event_details.get("deposit_required_gbp", "")}</span></p>
</body>
</html>"""

    bytes_written = flyer_path.write_text(html, encoding="utf-8")
    output = {"path": "workspace/flyer.html", "bytes_written": bytes_written}
    summary = f"generate_flyer: wrote workspace/flyer.html ({bytes_written} chars)"
    record_tool_call("generate_flyer", {"event_details": event_details}, output)
    return ToolResult(success=True, output=output, summary=summary)


# ---------------------------------------------------------------------------
# Registry builder — DO NOT MODIFY the name, signature, or registration calls.
# The grader imports and calls this to pick up your tools.
# ---------------------------------------------------------------------------
def build_tool_registry(session: Session) -> ToolRegistry:
    """Build a session-scoped tool registry with all four Ex5 tools plus
    the sovereign-agent builtins (read_file, write_file, list_files,
    handoff_to_structured, complete_task).

    DO NOT change the tool names — the tests and grader call them by name.
    """
    from sovereign_agent.tools.builtin import make_builtin_registry

    reg = make_builtin_registry(session)

    # venue_search
    reg.register(
        _RegisteredTool(
            name="venue_search",
            description="Search Edinburgh venues by area, party size, and max budget.",
            fn=venue_search,
            parameters_schema={
                "type": "object",
                "properties": {
                    "near": {"type": "string"},
                    "party_size": {"type": "integer"},
                    "budget_max_gbp": {"type": "integer", "default": 1000},
                },
                "required": ["near", "party_size"],
            },
            returns_schema={"type": "object"},
            is_async=False,
            parallel_safe=True,  # read-only
            examples=[
                {
                    "input": {"near": "Haymarket", "party_size": 6, "budget_max_gbp": 800},
                    "output": {"count": 1, "results": [{"id": "haymarket_tap"}]},
                }
            ],
        )
    )

    # get_weather
    reg.register(
        _RegisteredTool(
            name="get_weather",
            description="Get scripted weather for a city on a YYYY-MM-DD date.",
            fn=get_weather,
            parameters_schema={
                "type": "object",
                "properties": {
                    "city": {"type": "string"},
                    "date": {"type": "string"},
                },
                "required": ["city", "date"],
            },
            returns_schema={"type": "object"},
            is_async=False,
            parallel_safe=True,  # read-only
            examples=[
                {
                    "input": {"city": "Edinburgh", "date": "2026-04-25"},
                    "output": {"condition": "cloudy", "temperature_c": 12},
                }
            ],
        )
    )

    # calculate_cost
    reg.register(
        _RegisteredTool(
            name="calculate_cost",
            description="Compute total cost and deposit for a booking.",
            fn=calculate_cost,
            parameters_schema={
                "type": "object",
                "properties": {
                    "venue_id": {"type": "string"},
                    "party_size": {"type": "integer"},
                    "duration_hours": {"type": "integer"},
                    "catering_tier": {
                        "type": "string",
                        "enum": ["drinks_only", "bar_snacks", "sit_down_meal", "three_course_meal"],
                        "default": "bar_snacks",
                    },
                },
                "required": ["venue_id", "party_size", "duration_hours"],
            },
            returns_schema={"type": "object"},
            is_async=False,
            parallel_safe=True,  # pure compute, no shared state
            examples=[
                {
                    "input": {
                        "venue_id": "haymarket_tap",
                        "party_size": 6,
                        "duration_hours": 3,
                    },
                    "output": {"total_gbp": 540, "deposit_required_gbp": 0},
                }
            ],
        )
    )

    # generate_flyer — parallel_safe=False because it writes a file
    def _flyer_adapter(event_details: dict) -> ToolResult:
        return generate_flyer(session, event_details)

    reg.register(
        _RegisteredTool(
            name="generate_flyer",
            description="Write an HTML flyer for the event to workspace/flyer.html.",
            fn=_flyer_adapter,
            parameters_schema={
                "type": "object",
                "properties": {"event_details": {"type": "object"}},
                "required": ["event_details"],
            },
            returns_schema={"type": "object"},
            is_async=False,
            parallel_safe=False,  # writes a file — MUST be False
            examples=[
                {
                    "input": {
                        "event_details": {
                            "venue_name": "Haymarket Tap",
                            "date": "2026-04-25",
                            "party_size": 6,
                        }
                    },
                    "output": {"path": "workspace/flyer.html"},
                }
            ],
        )
    )

    return reg


__all__ = [
    "build_tool_registry",
    "venue_search",
    "get_weather",
    "calculate_cost",
    "generate_flyer",
]
