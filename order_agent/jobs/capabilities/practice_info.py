"""The practice_info capability (spec 023 User Story 1, FR-005): what a practice's folder says, and nothing else.

One tool, ``practice_info``: a provider (their role, days, hours, fee and services), a service (its length, fee and
providers), the front desk's hours, the address, the phone number, all providers, all services or all fees. Anything
the folder does not hold is said to be unknown, with the offer to pass the question to the staff. It is never
refused (a call without a query is, with why), and it changes nothing. The fee guard is the job's (research R4).
"""

from __future__ import annotations

from collections.abc import Mapping
from decimal import Decimal

from order_agent.controller.tools import ToolOutcome
from order_agent.controller.toolspecs import ToolSpec
from order_agent.model.matching import normalise
from order_agent.model.practice import DAY_NAMES, WEEKDAYS, Practice, Provider, Range, Service

PRACTICE_INFO = "practice_info"

_TITLES = frozenset({"dr", "mr", "mrs", "ms", "miss", "prof", "professor", "sahab", "sahib"})
_KEYWORDS = {
    "address": normalise("address where location located directions find reach"),
    "phone": normalise("phone number contact landline"),
    "hours": normalise("hours timings timing open opening close closing"),
    "fees": normalise("fees fee prices price cost costs charges charge"),
    "services": normalise("services service treatments offer"),
}


def _money(amount: Decimal, currency: str) -> str:
    return f"{amount.normalize():f} {currency}"


def _spoken_list(parts: list[str]) -> str:
    return parts[0] if len(parts) == 1 else ", ".join(parts[:-1]) + " and " + parts[-1]


def week_text(hours: Mapping[str, tuple[Range, ...]]) -> str:
    """Weekly hours as people say them: "Monday to Thursday 10:00-14:00", "Monday, Wednesday and Friday 16:00-20:00;
    Saturday 10:00-13:00"."""
    groups: dict[str, list[int]] = {}
    for index, day in enumerate(WEEKDAYS):
        if hours.get(day):
            text = ", ".join(f"{start:%H:%M}-{end:%H:%M}" for start, end in hours[day])
            groups.setdefault(text, []).append(index)
    parts = []
    for text, days in groups.items():
        names = [DAY_NAMES[WEEKDAYS[i]] for i in days]
        run = days == list(range(days[0], days[0] + len(days)))
        parts.append(f"{names[0]} to {names[-1]} {text}" if run and len(days) > 2 else f"{_spoken_list(names)} {text}")
    return "; ".join(parts) if parts else "no set days"


INSTRUCTIONS = """What {name} is and does:
- Answer questions about {word}s, days, hours, fees, services, the address and the phone number only from \
practice_info. Look each one up before you answer, even if you think you know. You know nothing about {name} yourself.
- Say only the fees practice_info gave you. Never guess, round or add up a fee.
- If practice_info says something is not in the information, say so plainly and offer to pass the question to the staff."""


class PracticeInfoCapability:
    name = PRACTICE_INFO
    enforces: frozenset[str] = frozenset()

    def __init__(self, practice: Practice) -> None:
        self.practice = practice
        self.lookups: list[str] = []
        word = practice.provider_word
        self._spec = ToolSpec(
            name=PRACTICE_INFO,
            description=(f"Look up {practice.name}'s information: a {word} by name or what they do (their days, hours, "
                         f"fee and services, and their id), a service, 'hours', 'address', 'phone', '{word}s', "
                         "'services' or 'fees'."),
            properties={"query": {"type": "string", "description": "What the caller asked about, in their words"}},
            required=["query"],
        )

    def instructions(self) -> str:
        return INSTRUCTIONS.format(name=self.practice.name, word=self.practice.provider_word)

    def tool_specs(self) -> tuple[ToolSpec, ...]:
        return (self._spec,)

    async def dispatch(self, tool: str, arguments: Mapping | None) -> ToolOutcome:
        if tool != PRACTICE_INFO:
            return ToolOutcome(False, f"{tool} is not a {self.name} tool.")
        query = (arguments or {}).get("query")
        if not isinstance(query, str) or not query.strip():
            return ToolOutcome(False, "practice_info needs a query: what the caller asked about, as text.")
        self.lookups.append(query)
        return ToolOutcome(True, self.find(query))

    def heard(self, text: str) -> None:
        pass

    def said(self, text: str) -> None:
        pass

    def report_part(self) -> dict:
        return {"lookups": list(self.lookups)}

    # --- answers

    def find(self, query: str) -> str:
        practice, words = self.practice, normalise(query)
        named = [p for p in practice.providers if words & self._name_words(p)]
        if named:
            return " ".join(self.describe_provider(p) for p in named)
        services = [s for s in practice.services if words & normalise(s.name) - normalise("visit consultation")] \
            or [s for s in practice.services if words & normalise(s.name)]
        if services:
            return " ".join(self.describe_service(s) for s in services)
        for key, keywords in _KEYWORDS.items():
            if words & keywords:
                return getattr(self, f"_{key}")()
        plural = normalise(f"{practice.provider_word} {practice.provider_word}s")
        if words & plural and not words - plural - normalise("all your who are the which"):
            return self._providers()
        by_role = [p for p in practice.providers if words & (normalise(p.role) - normalise(practice.provider_word))]
        if by_role:
            return " ".join(self.describe_provider(p) for p in by_role)
        return (f"No {practice.provider_word} or service at {practice.name} fits {query.strip()!r}, and it is not in "
                f"{practice.name}'s information. Say so plainly, and offer to pass the question to the staff, who will "
                f"call back. {self._providers()} The services are: {_spoken_list([s.name for s in practice.services])}.")

    def _name_words(self, provider: Provider) -> frozenset[str]:
        words = normalise(" ".join((provider.name, *provider.also)))
        return words - _TITLES - normalise(self.practice.provider_word)

    def describe_provider(self, provider: Provider) -> str:
        practice = self.practice
        services = [s.name for s in practice.services if provider.id in s.providers]
        return (f"{provider.name} (id {provider.id}), {provider.role}: {week_text(provider.hours)}. Fee "
                f"{_money(provider.fee, practice.currency)}. Services: {_spoken_list(services) if services else 'none'}.")

    def describe_service(self, service: Service) -> str:
        practice = self.practice
        providers = [practice.provider(p) for p in service.providers]
        if service.fee is not None:
            fee = f"fee {_money(service.fee, practice.currency)}"
        else:
            fee = "fee " + _spoken_list([f"{p.name} {_money(p.fee, practice.currency)}" for p in providers])
        return (f"{service.name} (id {service.id}): {service.minutes} minutes, with "
                f"{_spoken_list([p.name for p in providers])}; {fee}.")

    def _providers(self) -> str:
        practice = self.practice
        people = "; ".join(f"{p.name}, {p.role}" for p in practice.providers)
        return f"The {practice.provider_word}s are: {people}. practice_info with a name gives their days, hours and fee."

    def _services(self) -> str:
        return " ".join(self.describe_service(s) for s in self.practice.services)

    def _fees(self) -> str:
        practice = self.practice
        people = ", ".join(f"{p.name} {_money(p.fee, practice.currency)}" for p in practice.providers)
        own = ", ".join(f"{s.name} {_money(s.fee, practice.currency)}" for s in practice.services if s.fee is not None)
        return f"Visit fees: {people}." + (f" Set fees: {own}." if own else "")

    def _hours(self) -> str:
        practice = self.practice
        return (f"The front desk is staffed {week_text(practice.hours)} ({practice.timezone}); this assistant answers "
                f"at any time. Each {practice.provider_word}'s own days and hours come with their name.")

    def _address(self) -> str:
        return f"{self.practice.name} is at {self.practice.address}."

    def _phone(self) -> str:
        return f"{self.practice.name}'s phone number is {self.practice.phone}."
