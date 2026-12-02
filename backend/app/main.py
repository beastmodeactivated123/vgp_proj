"""FastAPI app for the specialist interface (modules 7 and 9 UI, module 6
on-demand narration). Serves the static frontend and a small JSON API.
"""
from __future__ import annotations

import json
from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from . import state
from .coordinator import run_coordinator

app = FastAPI(title="Value Generation Project")

FRONTEND_DIR = Path(__file__).resolve().parent.parent.parent / "frontend"


class ReviewRequest(BaseModel):
    approved: bool
    override_perk: str | None = None


class StaffConfirmRequest(BaseModel):
    confirmed: bool


@app.get("/api/hotels")
def get_hotels():
    return state.list_hotels()


@app.get("/api/hotels/{hotel_id}/plan")
def get_plan(hotel_id: str):
    try:
        return state.get_or_run_plan(hotel_id)
    except FileNotFoundError:
        raise HTTPException(status_code=404, detail=f"Unknown hotel: {hotel_id}")


@app.post("/api/hotels/{hotel_id}/run")
def run_plan(hotel_id: str):
    try:
        return state.run_weekly_plan(hotel_id)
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
    try:
        return state.accept_booking(hotel_id, booking_id)
    except KeyError:
        raise HTTPException(status_code=404, detail=f"Unknown booking: {booking_id}")


@app.post("/api/hotels/{hotel_id}/bookings/{booking_id}/staff-confirm")
def staff_confirm(hotel_id: str, booking_id: str, body: StaffConfirmRequest):
    try:
        return state.resolve_staff_task(hotel_id, booking_id, body.confirmed)
    except KeyError:
        raise HTTPException(status_code=404, detail=f"Unknown booking: {booking_id}")
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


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
    plan = state.get_or_run_plan(hotel_id)
    row = plan["rows"].get(booking_id)
    if row is None:
        raise HTTPException(status_code=404, detail=f"Unknown booking: {booking_id}")

    hotel_dir = state.HOTELS_DIR / hotel_id
    config = json.loads((hotel_dir / "config.json").read_text())
    result = run_coordinator(row["raw_booking"], config, plan["availability"])
    return {"narration": result["narration"], "decision": result["decision"]}


app.mount("/", StaticFiles(directory=FRONTEND_DIR, html=True), name="frontend")
