"""The front desk's capabilities by name (spec 023 FR-003): a business folder picks them in ``vertical.yaml``, and
each is built here from the business, its connectors and the clock. A new kind of business that needs only these
is a new folder and no code.

Besides the ``Capability`` interface (base.py), a front-desk capability may have, found with ``getattr``:
``check_sentence(sentence) -> str | None`` (why a sentence must not be spoken), ``reply_prefix(sentence) -> str |
None`` (a line the next reply must start with), ``outcome() -> str | None`` (what the call achieved, for the report),
``prefix_pending() -> bool`` (a reply prefix is waiting: nothing may be said before it), ``busy_reason() -> str |
None`` (why the call may not end yet), ``report_part() -> dict``, ``result_lines() ->
list[str]`` (the page's card) and ``slow_tools`` (tools worth a "One moment." while they run).
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime

from order_agent.jobs.capabilities.appointments import AppointmentsCapability
from order_agent.jobs.capabilities.base import Capability
from order_agent.jobs.capabilities.care_safety import CareSafetyCapability
from order_agent.jobs.capabilities.connectors import DeskConnectors
from order_agent.jobs.capabilities.practice_info import PracticeInfoCapability
from order_agent.jobs.capabilities.staff_handover import StaffHandoverCapability
from order_agent.model.practice import Business


@dataclass(frozen=True)
class DeskContext:
    business: Business
    connectors: DeskConnectors
    clock: Callable[[], datetime]


DeskFactory = Callable[[DeskContext], Capability]

DESK_CAPABILITIES: dict[str, DeskFactory] = {
    "practice_info": lambda context: PracticeInfoCapability(context.business.practice),
    "appointments": lambda context: AppointmentsCapability(
        context.business.practice, context.business.id, context.connectors,
        context.business.policies.limits.answer_seconds, context.clock),
    "staff_handover": lambda context: StaffHandoverCapability(
        context.business.practice, context.connectors, context.business.policies.limits.answer_seconds),
    "care_safety": lambda context: CareSafetyCapability(context.business.practice),
}
