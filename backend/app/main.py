"""FastAPI app for the specialist interface (modules 7 and 9 UI, module 6
on-demand narration). Serves the static frontend and a small JSON API.
"""
from __future__ import annotations

import json
from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.responses import HTMLResponse, Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from . import dashboard, network, state
from .coordinator import run_coordinator
from .onboarding import verify_hotel_application

app = FastAPI(title="Value Generation Project")


@app.middleware("http")
async def no_cache_frontend(request, call_next):
    # Make browsers re-check the frontend files so a stale app.js never runs
    # against a newer API.
    response = await call_next(request)
    response.headers["Cache-Control"] = "no-cache"
    return response


@app.on_event("startup")
def start_with_nothing_offered():
    # Each server start begins with no plan; the specialist runs it on demand.
    state.clear_all_state()

FRONTEND_DIR = Path(__file__).resolve().parent.parent.parent / "frontend"


class ReviewRequest(BaseModel):
    approved: bool
    override_perk: str | None = None


class StaffConfirmRequest(BaseModel):
    confirmed: bool


class RefundRequest(BaseModel):
    reason: str  # already_full | guest_changed_plans | service_problem | other
    note: str | None = None


class TimeEntryRequest(BaseModel):
    group: str          # test | comparison
    kind: str = "send"  # send | staff_confirm
    minutes: float
    bookings: int = 0
    pilot_week: int = 1


class RespondRequest(BaseModel):
    action: str  # accept | decline | simulate


class GuestRequest(BaseModel):
    # Booking details and checklist answers only. No nationality, language,
    # gender, age or accessibility fields exist here on purpose (R-ETH-04).
    first_name: str | None = None
    email: str | None = None
    arrival: str
    nights: int = 2
    adults: int = 2
    children: int = 0
    room: str = "Deluxe King"
    rate: int = 189
    rate_plan: str = "flexible"
    lead_days: int = 14
    channel: str = "direct"
    returning: bool = False
    loyalty_member: bool = False
    checklist: dict | None = None
    note_text: str | None = None


class HotelApplication(BaseModel):
    hotel_name: str
    website: str | None = None
    contact_email: str | None = None
    phone: str | None = None
    registration_id: str | None = None
    callback_confirmed: bool = False


@app.post("/api/onboarding/verify")
def verify_hotel(body: HotelApplication):
    """R-SEC-01 / RT-PHISH-01: check a new hotel's sign-up against the public
    business registry. Nothing is created; an unverified hotel can't send."""
    return verify_hotel_application(body.model_dump())


@app.get("/api/team/network")
def get_network():
    """Team-only network view (R-PRIV-04): learning curve, network vs. alone,
    live learning. Lives outside /api/hotels/... so no hotel workspace reads it."""
    return network.network_overview()


@app.post("/api/team/network/retrain")
def retrain_network():
    """Retrain now on the live answers so far (R-OPS-07). Runs already in
    progress keep the version they started with."""
    network.retrain()
    return network.network_overview()


@app.get("/api/hotels")
def get_hotels():
    return state.list_hotels()


@app.get("/api/hotels/{hotel_id}/plan")
def get_plan(hotel_id: str):
    """Returns the saved plan, or null if the weekly plan hasn't been run yet."""
    if hotel_id not in {h["hotel_id"] for h in state.list_hotels()}:
        raise HTTPException(status_code=404, detail=f"Unknown hotel: {hotel_id}")
    try:
        state.expire_overdue(hotel_id)  # R-OPS-03: unanswered requests decline at the deadline
        return state.load_state(hotel_id)
    except FileNotFoundError:
        raise HTTPException(status_code=404, detail=f"Unknown hotel: {hotel_id}")


def _require_hotel(hotel_id: str) -> None:
    if hotel_id not in {h["hotel_id"] for h in state.list_hotels()}:
        raise HTTPException(status_code=404, detail=f"Unknown hotel: {hotel_id}")


@app.get("/api/hotels/{hotel_id}/overview")
def get_overview(hotel_id: str):
    """This hotel's own dashboard numbers only (R-PRIV-02)."""
    _require_hotel(hotel_id)
    state.expire_overdue(hotel_id)
    return dashboard.hotel_overview(hotel_id, state.load_state(hotel_id))


@app.post("/api/hotels/{hotel_id}/run")
def run_plan(hotel_id: str, pilot: bool = False):
    try:
        return state.run_weekly_plan(hotel_id, pilot)
    except FileNotFoundError:
        raise HTTPException(status_code=404, detail=f"Unknown hotel: {hotel_id}")


@app.post("/api/hotels/{hotel_id}/bookings/{booking_id}/review")
def review_booking(hotel_id: str, booking_id: str, body: ReviewRequest):
    try:
        return state.set_review(hotel_id, booking_id, body.approved, body.override_perk)
    except KeyError:
        raise HTTPException(status_code=404, detail=f"Unknown booking: {booking_id}")


@app.post("/api/hotels/{hotel_id}/bookings/{booking_id}/accept")
def accept_booking(hotel_id: str, booking_id: str):
    return respond_booking(hotel_id, booking_id, RespondRequest(action="accept"))


@app.post("/api/hotels/{hotel_id}/bookings/{booking_id}/respond")
def respond_booking(hotel_id: str, booking_id: str, body: RespondRequest):
    """Guest response for the demo: accept, decline, or 'simulate' (seeded draw)."""
    try:
        return state.respond(hotel_id, booking_id, body.action)
    except KeyError:
        raise HTTPException(status_code=404, detail=f"Unknown booking: {booking_id}")
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@app.post("/api/hotels/{hotel_id}/run/start")
def run_start(hotel_id: str, pilot: bool = False):
    """Live demo: reset the plan and queue every guest (nothing processed yet).
    `pilot=true` splits guests into test and comparison groups (Module 2)."""
    _require_hotel(hotel_id)
    st = state.start_run(hotel_id, pilot)
    return {"total": st["run"]["total"], "cursor": 0, "summary": st["summary"], "rows": list(st["rows"].values())}


@app.post("/api/hotels/{hotel_id}/run/step")
def run_step(hotel_id: str, count: int = 1):
    """Live demo: take the next `count` guests through the whole flow."""
    _require_hotel(hotel_id)
    try:
        return state.step_run(hotel_id, max(1, min(count, 500)))
    except ValueError as exc:
        raise HTTPException(status_code=409, detail=str(exc))


@app.get("/api/hotels/{hotel_id}/guest-options")
def guest_options(hotel_id: str):
    """What the Add guest form can offer for this hotel."""
    _require_hotel(hotel_id)
    st = state.load_state(hotel_id)
    availability = st["availability"] if st else json.loads((state.HOTELS_DIR / hotel_id / "availability.json").read_text())
    return {"dates": sorted(availability)}


@app.post("/api/hotels/{hotel_id}/guests")
def add_guest(hotel_id: str, body: GuestRequest):
    """Add a guest live; the coordinator agent recommends a perk (rules decide)."""
    _require_hotel(hotel_id)
    try:
        return state.add_guest(hotel_id, body.model_dump())
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


class GuestListUpload(BaseModel):
    csv: str  # the file's text; the browser reads it, so no multipart library is needed


@app.get("/api/hotels/{hotel_id}/guest-list")
def guest_list(hotel_id: str):
    _require_hotel(hotel_id)
    return state.guest_list_info(hotel_id)


@app.get("/api/hotels/{hotel_id}/guest-list.csv")
def guest_list_csv(hotel_id: str):
    """This week's guests in the upload format: a ready-made example to edit."""
    _require_hotel(hotel_id)
    return Response(state.guest_list_csv(hotel_id), media_type="text/csv",
                    headers={"Content-Disposition": f'attachment; filename="{hotel_id}_guests.csv"'})


@app.post("/api/hotels/{hotel_id}/guest-list")
def upload_guest_list(hotel_id: str, body: GuestListUpload):
    _require_hotel(hotel_id)
    try:
        return state.upload_guest_list(hotel_id, body.csv)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@app.delete("/api/hotels/{hotel_id}/guest-list")
def reset_guest_list(hotel_id: str):
    _require_hotel(hotel_id)
    return state.reset_guest_list(hotel_id)


@app.post("/api/hotels/{hotel_id}/bookings/{booking_id}/staff-confirm")
def staff_confirm(hotel_id: str, booking_id: str, body: StaffConfirmRequest):
    try:
        return state.resolve_staff_task(hotel_id, booking_id, body.confirmed)
    except KeyError:
        raise HTTPException(status_code=404, detail=f"Unknown booking: {booking_id}")
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@app.post("/api/hotels/{hotel_id}/bookings/{booking_id}/refund")
def refund(hotel_id: str, booking_id: str, body: RefundRequest):
    """Staff refund or swap of a confirmed perk, with a reason (Part C detection)."""
    try:
        return state.refund_booking(hotel_id, booking_id, body.reason, body.note)
    except KeyError:
        raise HTTPException(status_code=404, detail=f"Unknown booking: {booking_id}")
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@app.post("/api/hotels/{hotel_id}/requests/expire-overdue")
def expire_overdue(hotel_id: str, as_of: str | None = None):
    """Decline every staff request past its deadline (R-OPS-03). `as_of`
    (ISO time) lets the demo jump ahead instead of waiting 24 hours."""
    _require_hotel(hotel_id)
    from datetime import datetime, timezone
    try:
        now = datetime.fromisoformat(as_of) if as_of else None
    except ValueError:
        raise HTTPException(status_code=400, detail="as_of must be an ISO date-time")
    if now is not None and now.tzinfo is None:
        now = now.replace(tzinfo=timezone.utc)
    return {"expired": state.expire_overdue(hotel_id, now)}


@app.post("/api/hotels/{hotel_id}/time-entries")
def add_time_entry(hotel_id: str, body: TimeEntryRequest):
    """The specialist's weekly timing of both processes (goal 4)."""
    _require_hotel(hotel_id)
    try:
        return state.add_time_entry(hotel_id, body.model_dump())
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@app.get("/api/hotels/{hotel_id}/gm-report")
def gm_report(hotel_id: str):
    """Module 10: test vs comparison on the four goals. This hotel only (R-PRIV-02)."""
    _require_hotel(hotel_id)
    return state.gm_report(hotel_id)


@app.get("/api/hotels/{hotel_id}/pilot-log.csv")
def pilot_log(hotel_id: str):
    """Module 10: every offer, check, acceptance, refund reason and time entry."""
    _require_hotel(hotel_id)
    return Response(state.pilot_log_csv(hotel_id), media_type="text/csv",
                    headers={"Content-Disposition": f'attachment; filename="{hotel_id}_pilot_log.csv"'})


@app.get("/api/hotels/{hotel_id}/templates")
def get_templates(hotel_id: str):
    try:
        return state.get_templates_with_flags(hotel_id)
    except FileNotFoundError:
        raise HTTPException(status_code=404, detail=f"Unknown hotel: {hotel_id}")


@app.post("/api/hotels/{hotel_id}/bookings/{booking_id}/send-email")
def send_email(hotel_id: str, booking_id: str):
    try:
        return state.send_email(hotel_id, booking_id)
    except KeyError:
        raise HTTPException(status_code=404, detail=f"Unknown booking: {booking_id}")


@app.get("/api/hotels/{hotel_id}/bookings/{booking_id}/narrate")
def narrate_booking(hotel_id: str, booking_id: str):
    """On-demand Module 6 walkthrough for one booking (slow -- a live LLM
    call; see trace_log.md on why this isn't run for the whole weekly batch)."""
    plan = state.load_state(hotel_id)
    if plan is None:
        raise HTTPException(status_code=409, detail="Run the weekly plan first.")
    row = plan["rows"].get(booking_id)
    if row is None:
        raise HTTPException(status_code=404, detail=f"Unknown booking: {booking_id}")

    hotel_dir = state.HOTELS_DIR / hotel_id
    config = json.loads((hotel_dir / "config.json").read_text())
    result = run_coordinator(row["raw_booking"], config, plan["availability"], set(plan["forced_request_only"]))
    return {"narration": result["narration"], "decision": result["decision"]}


@app.get("/", response_class=HTMLResponse)
def index():
    """Serve the page with every CSS/JS URL stamped by the newest frontend file
    time, so a browser can never pair fresh HTML with a stale cached stylesheet."""
    version = str(int(max(p.stat().st_mtime for p in FRONTEND_DIR.iterdir() if p.is_file())))
    return (FRONTEND_DIR / "index.html").read_text(encoding="utf-8").replace("{{v}}", version)


app.mount("/", StaticFiles(directory=FRONTEND_DIR, html=True), name="frontend")
