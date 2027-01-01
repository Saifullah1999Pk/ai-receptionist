"""FrontDeskJob (spec 023): a business's phone line, built from the capabilities its folder lists.

A caller rings the business; the agent answers as its automated assistant (FR-019) and helps with what the folder's
capabilities can do: answer from its information, book and change appointments, pass questions to the staff. The job
owns the rules about the whole call: ``practice-fees`` (a money sentence with an amount that is not a fee is not
spoken: guard.py), ``call-limit`` (``max_call_secs``), the greeting, the closing line and the report. It refuses to
start when the folder names a capability that does not exist or an ``enforced`` policy nobody checks (FR-002), and
puts every ``guidance`` rule in the instructions.

Each capability's optional members (registry.py) are asked for here: ``check_sentence`` and ``reply_prefix`` in
``spoken_text``, ``busy_reason`` before the call may end, ``outcome`` and ``report_part`` for the report.

The caller ends the call: after their goodbye, the agent says the closing line and the call ends (the closing line
also ends it in code, as on talk-to-order); an end_call before it is refused once with the line to say.
"""

from __future__ import annotations

import re
from collections.abc import Callable, Mapping
from datetime import datetime
from typing import Any, Literal

from loguru import logger

from order_agent.controller.job import Job, OnceLine, Opening
from order_agent.controller.tools import END_CALL, ToolOutcome
from order_agent.controller.toolspecs import ToolSpec
from order_agent.jobs.capabilities.base import Capability
from order_agent.jobs.capabilities.connectors import DeskConnectors
from order_agent.jobs.capabilities.practice_info import week_text
from order_agent.jobs.capabilities.registry import DESK_CAPABILITIES, DeskContext
from order_agent.jobs.front_desk.guard import MoneyGuard
from order_agent.jobs.front_desk.report import (ANSWERED, DROPPED, OUTCOME_ORDER, OUTCOMES, TIME_LIMIT, FrontDeskReport,
                                                RefusedCall, caller_transcript, result_message, summarise)
from order_agent.jobs.help_line.tools import is_agents_goodbye, says_goodbye
from order_agent.jobs.talk_to_order.job import CURRENCY_WORDS
from order_agent.model.phone_numbers import masked
from order_agent.model.practice import DAY_NAMES, WEEKDAYS, Business
from order_agent.model.report import TranscriptLine

JOB_ID = "front_desk"
JOB_ENFORCES = frozenset({"practice-fees", "call-limit"})

GREETING = "Hello, this is {name}'s automated assistant. How can I help you?"
OPENING_TEXT = 'A caller has rung {name} and waits for you. Say exactly: "{line}"'
CLOSING_LINE = "Thank you for calling {name}. Goodbye!"
TIME_LIMIT_LINE = "I'm sorry, this call has reached its {minutes} minute limit, so I have to end it now. Please call again."
UNAVAILABLE_LINE = "I'm sorry, I can't help right now. Please call {name} on {phone}. Goodbye."
SILENCE_LINE = "I can't hear you, so I'll end the call. Goodbye."
NUDGE_TEXT = "Your last turn said nothing out loud. Answer the caller now in one or two short sentences."
ACK_WORD = "One moment."
_LEADING = re.compile(r"^\s*(?:okay|ok|alright|all\s+right|sure|one\s+moment(?:\s+please)?)\s*[,.!]\s*", re.I)
_FILLER_ONLY = re.compile(r"\s*(?:okay|ok|alright|all\s+right|sure|one\s+moment(?:\s+please)?)\s*[.!]?\s*", re.I)
# The agent's own notes, said aloud, are not words to the caller (talk-to-order found them, 2026-12-27)
_NOTES = re.compile(r"^\W*(?:note|summary|booking\s+summary|caller\s+said)\s*:", re.I)

END_CALL_SPEC = ToolSpec(
    name=END_CALL,
    description=("End the call. Only after the caller has said goodbye or needs nothing else: say the closing line "
                 "out loud first, then call end_call."),
    properties={"reason": {"type": "string", "description": "Why the call ends, in a few words"}},
    required=["reason"],
)

PROMPT = """You are {name}'s automated assistant, answering its phone line. You help callers with {name}'s {word}s, \
services, fees, hours and address{more}.{sample}

Now it is {now} at {name} ({zone}). {desk}

How you speak:
- One or two short, plain sentences at a time. No lists, symbols or markdown.
- Say amounts in {currency_words}: "2000 {currency}" is said "2000 {currency_words}".
- Say dates with the weekday ("Tuesday the 5th") and times as people do ("eleven thirty in the morning"), except \
the words a tool tells you to say exactly (a read-back): say those as written.
- You are an automated assistant. Never claim to be a person, a nurse or a {word}.
- The call lasts at most {minutes} minutes.

{name}'s rules:
{guidance}

{capabilities}

Ending the call:
- The caller ends the call. When they say goodbye, or they need nothing else, say exactly: "{closing}" Always say \
it out loud before you call end_call."""

_MORE = {"appointments": ", and booking, moving, cancelling and confirming appointments",
         "staff_handover": ", and passing questions to the staff"}


def _masked(arguments: Mapping | None) -> dict:
    """A refused call's arguments for the report, with no caller's name or full number in them."""
    found = dict(arguments or {})
    if found.get("name"):
        found["name"] = "(given)"
    if found.get("phone"):
        found["phone"] = masked(re.sub(r"\D", "", str(found["phone"])) or "????")
    return found


def _now_text(moment: datetime) -> str:
    return f"{DAY_NAMES[WEEKDAYS[moment.weekday()]]} {moment.day} {moment:%B %Y, %H:%M}"


class FrontDeskJob(Job):
    job_id = JOB_ID
    role: Literal["calling", "answering"] = "answering"
    silence_line = SILENCE_LINE

    def __init__(self, business: Business, connectors: DeskConnectors, *,
                 clock: Callable[[], datetime] = lambda: datetime.now().astimezone()) -> None:
        unknown = [name for name in business.capabilities if name not in DESK_CAPABILITIES]
        if unknown:
            raise ValueError(f"{business.id}: vertical.yaml names capabilities that do not exist: {', '.join(unknown)}")
        self.business = business
        self.practice = practice = business.practice
        self._clock = clock
        context = DeskContext(business, connectors, clock)
        self.capabilities: list[Capability] = [DESK_CAPABILITIES[name](context) for name in business.capabilities]
        checked = JOB_ENFORCES.union(*(c.enforces for c in self.capabilities))
        unchecked = sorted(business.policies.enforced_ids() - checked)
        if unchecked:
            raise ValueError(f"{business.id}: enforced policies that no code checks: {', '.join(unchecked)}")
        self._tools: dict[str, Capability] = {spec.name: c for c in self.capabilities for spec in c.tool_specs()}
        self._slow = frozenset().union(*(getattr(c, "slow_tools", frozenset()) for c in self.capabilities))
        self.money = MoneyGuard(practice.fees())
        self.blocked: list[str] = []
        self.refused: list[RefusedCall] = []
        self._started = clock().astimezone(practice.zone)
        self.closing_line = CLOSING_LINE.format(name=practice.name)
        self.unavailable_line = UNAVAILABLE_LINE.format(name=practice.name, phone=practice.phone)
        self._time_limit_line = TIME_LIMIT_LINE.format(minutes=f"{business.policies.limits.max_call_minutes:g}")
        greeting = GREETING.format(name=practice.name)
        self.opening: Opening | None = Opening(0.0, OPENING_TEXT.format(name=practice.name, line=greeting), line=greeting)
        self._goodbye_heard = False
        self._turn_open = False
        self._strip_next = False
        self._closing_said = False
        self._closing_asked = False
        self._ended = False
        self._end_after_line: Callable[[str, str], bool] | None = None

    def bind(self, end_after_line: Callable[[str, str], bool]) -> None:
        self._end_after_line = end_after_line

    @property
    def max_call_secs(self) -> float | None:
        return self.business.policies.limits.max_call_minutes * 60

    @property
    def time_limit_line(self) -> str:
        return self._time_limit_line

    def _optional(self, member: str) -> list[Callable[..., Any]]:
        return [getattr(c, member) for c in self.capabilities if callable(getattr(c, member, None))]

    # --- words

    def instructions(self) -> str:
        practice = self.practice
        desk = f"The front desk is staffed {week_text(practice.hours)}; " + (
            "it is staffed now." if practice.desk_open(self._started) else "nobody is at the desk now.")
        guidance = "\n".join(f"- {policy.rule}" for policy in self.business.policies.guidance)
        more = "".join(text for name, text in _MORE.items() if name in self.business.capabilities)
        return PROMPT.format(name=practice.name, word=practice.provider_word, more=more,
                             sample=" It is a made-up demo business." if practice.sample else "",
                             now=_now_text(self._started), zone=practice.timezone, desk=desk,
                             currency=practice.currency,
                             currency_words=CURRENCY_WORDS.get(practice.currency, practice.currency),
                             minutes=f"{self.business.policies.limits.max_call_minutes:g}", guidance=guidance,
                             capabilities="\n\n".join(c.instructions() for c in self.capabilities),
                             closing=self.closing_line)

    def tool_specs(self) -> tuple[ToolSpec, ...]:
        return (*(spec for c in self.capabilities for spec in c.tool_specs()), END_CALL_SPEC)

    def nudge_text(self) -> str:
        return NUDGE_TEXT

    def stt_hint(self) -> str:
        names = [p.name for p in self.practice.providers] + [s.name for s in self.practice.services]
        return f"{self.practice.name}: {', '.join(names)}."

    def key_terms(self) -> tuple[str, ...]:
        words = [w for p in self.practice.providers for w in (p.name, *p.also)] + [s.name for s in self.practice.services]
        return tuple(dict.fromkeys(words))

    def spoken_text(self, sentence: str) -> str:
        """The sentence as it may be said: dropped when a rule forbids it; after the caller described an emergency,
        with the emergency line in front (a capability's ``reply_prefix``)."""
        prefix = next((p for p in (f(sentence) for f in self._optional("reply_prefix")) if p), None)
        reason = self.money.check(sentence)
        if reason is None and _NOTES.search(sentence):
            reason = "a note, not words to the caller"
        if reason is None:
            reason = next((r for r in (f(sentence) for f in self._optional("check_sentence")) if r), None)
        if reason is not None:
            logger.warning(f"Not spoken ({reason}): {sentence!r}")
            self.blocked.append(sentence)
            return prefix or ""
        return f"{prefix} {sentence}" if prefix else sentence

    def once_lines(self) -> tuple[OnceLine, ...]:
        return (OnceLine(self.closing_line, self._closing_line_said), OnceLine(self._time_limit_line, self._time_up))

    # --- the end

    def _busy(self) -> str | None:
        return next((r for r in (f() for f in self._optional("busy_reason")) if r), None)

    def _finished(self) -> bool:
        return self._goodbye_heard and self._busy() is None

    def _outcome(self) -> str:
        said = {o for o in (f() for f in self._optional("outcome")) if o}
        return next((o for o in OUTCOME_ORDER if o in said), ANSWERED)

    def _closing_line_said(self) -> bool:
        if not self._finished() or self._ended or self._end_after_line is None:
            return False
        self._closing_said = True
        if not self._end_after_line(self._outcome(), "the closing line was said"):
            return False
        self._ended = True
        return True

    def _time_up(self) -> bool:
        if self._ended or self._end_after_line is None:
            return False
        minutes = f"{self.business.policies.limits.max_call_minutes:g}"
        if not self._end_after_line(TIME_LIMIT, f"the call reached its limit of {minutes} minutes"):
            return False
        self._ended = True
        return True

    # --- conversation events

    def heard(self, text: str) -> None:
        self._goodbye_heard = says_goodbye(text)
        self._turn_open, self._strip_next = True, False
        self._closing_said = self._closing_asked = False
        for capability in self.capabilities:
            capability.heard(text)

    def said(self, text: str, *, spoken: bool = True) -> None:
        self._turn_open = False
        for capability in self.capabilities:
            capability.said(text)
        if self._finished() and is_agents_goodbye(text):
            self._closing_said = True

    def acknowledgement(self, tools: list[str], call_over: bool) -> str | None:
        """ "One moment.", once a caller turn, when it starts with a tool that waits on the calendar or WhatsApp."""
        if call_over or not self._turn_open or END_CALL in tools or not self._slow & set(tools):
            return None
        if any(f() for f in self._optional("prefix_pending")):  # the emergency line is said first, not after a filler
            return None
        self._turn_open, self._strip_next = False, True
        return ACK_WORD

    def after_acknowledgement(self, text: str) -> str:
        if not self._strip_next or not text.strip():
            return text
        if _FILLER_ONLY.fullmatch(text):
            return ""
        self._strip_next = False
        rest = _LEADING.sub("", text, count=1)
        return rest[:1].upper() + rest[1:] if rest != text else text

    # --- tools

    async def dispatch(self, tool: str, arguments: Mapping | None) -> ToolOutcome:
        outcome = await self._dispatch(tool, arguments)
        if not outcome.ok:
            self.refused.append(RefusedCall(tool=tool, arguments=_masked(arguments), message=outcome.message))
        return outcome

    async def _dispatch(self, tool: str, arguments: Mapping | None) -> ToolOutcome:
        if tool == END_CALL:
            return self._end_call(arguments)
        capability = self._tools.get(tool)
        if capability is None:
            return ToolOutcome(False, f"There is no tool called {tool}.")
        return await capability.dispatch(tool, arguments)

    def _end_call(self, arguments: Mapping | None) -> ToolOutcome:
        if self._ended:
            return ToolOutcome(False, "Refused: the call has already ended.", run_llm=False)
        reason = (arguments or {}).get("reason")
        if not isinstance(reason, str) or not reason.strip():
            return ToolOutcome(False, "Refused: end_call needs a reason, in a few words.")
        if (busy := self._busy()) is not None:
            return ToolOutcome(False, f"Refused: {busy}")
        if not self._goodbye_heard:
            return ToolOutcome(False, "Refused: the caller has not finished. Keep helping them; only they end the call.")
        if not self._closing_said and not self._closing_asked:
            self._closing_asked = True
            return ToolOutcome(False, f'Refused: the caller has not heard a goodbye yet. Say exactly '
                                      f'"{self.closing_line}" now; the call then ends by itself.')
        self._ended = True
        return ToolOutcome(True, "Call ended.", run_llm=False, ended=True, end=(self._outcome(), reason.strip()))

    # --- report

    def _result_lines(self) -> list[str]:
        return [line for f in self._optional("result_lines") for line in f()]

    def build_report(self, outcome: str, reason: str, transcript: list[TranscriptLine], started_at: datetime,
                     ended_at: datetime) -> FrontDeskReport:
        if outcome not in OUTCOMES:
            raise ValueError(f"not a front desk outcome: {outcome!r}")
        parts = {c.name: c.report_part() for c in self.capabilities if callable(getattr(c, "report_part", None))}
        return FrontDeskReport(outcome=outcome, reason=reason, business_id=self.business.id, parts=parts,
                               refused=list(self.refused), blocked_sentences=list(self.blocked),
                               transcript=caller_transcript(transcript), started_at=started_at, ended_at=ended_at)

    def summary(self, report: FrontDeskReport) -> str:
        return summarise(report, self.practice.name, self._result_lines())

    def dropped_reason(self) -> str:
        return "the caller left before the end" + (f" ({busy})" if (busy := self._busy()) else "")

    def result_message(self, report: FrontDeskReport) -> dict:
        return result_message(report, self.job_id, self._result_lines())


__all__ = ["DROPPED", "JOB_ENFORCES", "JOB_ID", "FrontDeskJob"]
