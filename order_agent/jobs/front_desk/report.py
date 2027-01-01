"""The front desk report (spec 023 FR-020): what the call achieved, each capability's part (lookups, appointments,
messages, staff requests, emergency lines), the refused tool calls and the sentences not spoken; its text summary
and the page's result card."""

from __future__ import annotations

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel

from order_agent.model.report import TranscriptLine

ANSWERED = "answered"  # questions answered, nothing changed
BOOKED = "booked"
CHANGED = "changed"  # a booking moved, cancelled or confirmed
PASSED_ON = "passed_on"  # a question sent to the staff
UNCONFIRMED = "unconfirmed"  # the calendar did not answer a save: the staff were told
TIME_LIMIT = "time_limit"
DROPPED = "call_dropped"
OUTCOMES = (ANSWERED, BOOKED, CHANGED, PASSED_ON, UNCONFIRMED, TIME_LIMIT, DROPPED)
# What a call achieved, when capabilities say several things: the one that matters most first
OUTCOME_ORDER = (UNCONFIRMED, BOOKED, CHANGED, PASSED_ON)
TITLES = {ANSWERED: "Questions answered", BOOKED: "Appointment booked", CHANGED: "Appointment changed",
          PASSED_ON: "Passed to the staff", UNCONFIRMED: "Not confirmed: the staff will follow up",
          TIME_LIMIT: "The call reached its time limit", DROPPED: "The call ended early"}

Outcome = Literal["answered", "booked", "changed", "passed_on", "unconfirmed", "time_limit", "call_dropped"]


class RefusedCall(BaseModel):
    tool: str
    arguments: dict
    message: str


class CallerLine(BaseModel):
    role: Literal["agent", "caller"]
    text: str
    at: datetime


class FrontDeskReport(BaseModel):
    outcome: Outcome
    reason: str
    business_id: str
    parts: dict[str, Any]  # each capability's own part, by its name
    refused: list[RefusedCall]
    blocked_sentences: list[str]
    transcript: list[CallerLine]
    started_at: datetime
    ended_at: datetime


def caller_transcript(transcript: list[TranscriptLine]) -> list[CallerLine]:
    """The session's other side ("restaurant") is the caller on this call."""
    return [CallerLine(role="caller" if line.role == "restaurant" else "agent", text=line.text, at=line.at)
            for line in transcript]


def summarise(report: FrontDeskReport, name: str, lines: list[str]) -> str:
    text = f"The front desk call for {name} ended ({report.outcome})."
    if lines:
        text += " " + " ".join(line.rstrip(".") + "." for line in lines)
    text += f" {len(report.refused)} tool call(s) refused"
    if report.blocked_sentences:
        text += f", {len(report.blocked_sentences)} sentence(s) not spoken"
    return f"{text}. Reason: {report.reason}"


def result_message(report: FrontDeskReport, job_id: str, lines: list[str]) -> dict:
    """The LiveKit page's generic card (contracts/page-agent-messages.md)."""
    return {
        "type": "call_result",
        "job_id": job_id,
        "outcome": report.outcome,
        "title": TITLES[report.outcome],
        "reason": report.reason,
        "lines": [{"text": line} for line in lines],
        "summary": [],
    }
