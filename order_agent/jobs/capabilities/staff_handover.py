"""The staff_handover capability (spec 023 FR-018): a question the agent may not or cannot answer goes to the
business's staff as a WhatsApp message, with the caller's name, number and question.

One tool, ``pass_to_staff``. The caller is told someone will call back only once the message was sent
(``staff-truth``: a sentence saying so before is not spoken); if it could not be sent, or nobody can be messaged, the
agent gives the business's phone number instead.
"""

from __future__ import annotations

import asyncio
import re
from collections.abc import Mapping
from dataclasses import dataclass

from order_agent.controller.tools import ToolOutcome
from order_agent.controller.toolspecs import ToolSpec
from order_agent.jobs.capabilities.claims import promises, states
from order_agent.jobs.capabilities.connectors import Answer, DeskConnectors
from order_agent.model.phone_numbers import local_form, masked, whatsapp_number
from order_agent.model.practice import Practice

PASS_TO_STAFF = "pass_to_staff"
ENFORCES = frozenset({"staff-truth"})
MAX_NAME, MAX_QUESTION = 80, 500

SPEC = ToolSpec(
    name=PASS_TO_STAFF,
    description="Send the caller's question to the staff, who call back. Only after the caller agrees.",
    properties={"name": {"type": "string", "description": "The caller's name"},
                "phone": {"type": "string", "description": "The caller's WhatsApp number, as they said it"},
                "question": {"type": "string", "description": "The caller's question, in a sentence or two"}},
    required=["name", "phone", "question"],
)

INSTRUCTIONS = """Passing a question to the staff:
- A medical question, an urgent one that is not an emergency, or one you cannot answer: offer to pass it to the \
staff. If the caller agrees, ask for their name and WhatsApp number and call pass_to_staff.
- Say someone will call back only after pass_to_staff says it was sent. If it was not, give {name}'s phone number: \
{phone}."""

# claims.py judges each clause (the review of 2027-01-02)
_CALL_BACK = re.compile(r"\b(?:call|ring|phone)\s+you\s+back\b|\bget\s+back\s+to\s+you\b", re.I)
_PASSED = re.compile(r"\b(?:passed|sent|forwarded|given)\b", re.I)
_STAFF = re.compile(r"\b(?:staff|team|question|reception|colleagues?)\b", re.I)


@dataclass
class Request:
    name: str
    phone: str
    question: str
    answer: Answer


class StaffHandoverCapability:
    name = "staff_handover"
    enforces = ENFORCES
    slow_tools = frozenset({PASS_TO_STAFF})

    def __init__(self, practice: Practice, connectors: DeskConnectors, answer_seconds: float) -> None:
        self.practice = practice
        self.messenger = connectors.messenger
        self.staff_number = connectors.staff_number
        self.answer_seconds = answer_seconds
        self.requests: list[Request] = []

    def instructions(self) -> str:
        return INSTRUCTIONS.format(name=self.practice.name, phone=self.practice.phone)

    def tool_specs(self) -> tuple[ToolSpec, ...]:
        return (SPEC,)

    def heard(self, text: str) -> None:
        pass

    def said(self, text: str) -> None:
        pass

    async def dispatch(self, tool: str, arguments: Mapping | None) -> ToolOutcome:
        if tool != PASS_TO_STAFF:
            return ToolOutcome(False, f"{tool} is not a {self.name} tool.")
        arguments = arguments or {}
        name, question = arguments.get("name"), arguments.get("question")
        if not isinstance(name, str) or not name.strip() or len(name.strip()) > MAX_NAME:
            return ToolOutcome(False, "pass_to_staff needs the caller's name; ask for it.")
        if not isinstance(question, str) or not question.strip():
            return ToolOutcome(False, "pass_to_staff needs the caller's question, in a sentence or two.")
        phone = whatsapp_number(str(arguments.get("phone") or ""))
        if phone is None:
            return ToolOutcome(False, f"{arguments.get('phone')!r} is not a Pakistani mobile number. Read back what you "
                                      "heard digit by digit and ask again.")
        question = question.strip()[:MAX_QUESTION]
        answer = await self._send(name.strip(), phone, question)
        self.requests.append(Request(name.strip(), phone, question, answer))
        if answer.status == "done":
            return ToolOutcome(True, "The question was sent to the staff; someone will call the caller back. Tell them.")
        return ToolOutcome(False, f"The question could not be sent ({answer.reason}). Say sorry, and give "
                                  f"{self.practice.name}'s phone number: {self.practice.phone}.")

    async def _send(self, name: str, phone: str, question: str) -> Answer:
        if not self.staff_number:
            return Answer.failed("nobody can be messaged at the staff's end")
        text = (f"{self.practice.name}: a caller asks to be called back. Name: {name}. Number: {local_form(phone)}. "
                f"Question: {question}")
        try:
            return await asyncio.wait_for(self.messenger.send(self.staff_number, text), self.answer_seconds)
        except (asyncio.TimeoutError, TimeoutError):
            return Answer.unknown(f"no answer in {self.answer_seconds:g} seconds")
        except Exception as exc:
            return Answer.unknown(f"the connection broke ({type(exc).__name__})")

    # --- the job's questions (registry.py)

    def _sent(self) -> bool:
        """The latest request was sent (a later failed one is not covered by an earlier one)."""
        return bool(self.requests) and self.requests[-1].answer.status == "done"

    def check_sentence(self, sentence: str) -> str | None:
        if self._sent():
            return None
        if promises(sentence, _CALL_BACK) or states(sentence, _PASSED, near=_STAFF):
            return "says the question was passed on before the staff's message was sent"
        return None

    def outcome(self) -> str | None:
        return "passed_on" if any(r.answer.status == "done" for r in self.requests) else None

    def report_part(self) -> dict:
        return {"requests": [{"question": r.question, "phone": masked(r.phone),
                              "answer": {"status": r.answer.status, "reason": r.answer.reason}} for r in self.requests]}

    def result_lines(self) -> list[str]:
        return [f"Passed to the staff: {r.question}" if r.answer.status == "done" else f"Not passed on: {r.question}"
                for r in self.requests]
