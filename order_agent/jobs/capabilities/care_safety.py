"""The care_safety capability (spec 023 User Story 3, FR-016, FR-017, research R5): for a business where callers may
describe symptoms.

- ``emergency-line``: when the caller's line has one of the folder's emergency words, the next sentence the agent
  says starts with the emergency line ("If this is an emergency, call 1122 now."), unless it already gives the
  number. The job puts it in front (``reply_prefix``), also when that sentence itself is dropped; the instructions say
  it too, but the line does not depend on the LLM. Words can over-trigger ("no chest pain"): saying the line when it
  was not needed is safe, missing it is not.
- ``no-doses``: a sentence with a medicine dose ("500 mg", "two tablets", "5 ml") is not spoken.

No tools: it listens and guards what is said.
"""

from __future__ import annotations

import re
from collections.abc import Mapping

from order_agent.controller.tools import ToolOutcome
from order_agent.controller.toolspecs import ToolSpec
from order_agent.model.practice import Practice

ENFORCES = frozenset({"no-doses", "emergency-line"})
LINE = "If this is an emergency, call {number} now."

# An amount in figures or words ("500", "five hundred", "two hundred and fifty", "half a"): the review of 2027-01-02
_NUMBER = (r"(?:zero|one|two|three|four|five|six|seven|eight|nine|ten|eleven|twelve|thirteen|fourteen|fifteen|sixteen|"
           r"seventeen|eighteen|nineteen|twenty|thirty|forty|fifty|sixty|seventy|eighty|ninety|hundred|thousand)")
_AMOUNT = rf"(?:\d+(?:\.\d+)?|{_NUMBER}(?:[\s-]+(?:and[\s-]+)?{_NUMBER})*|half\s+a|a\s+half|quarter\s+of\s+a)"
_UNITS = (r"mg|milligrams?|mcg|micrograms?|ml|millilit(?:re|er)s?|cc|grams?|g\b|tablets?|tabs?|pills?|capsules?|drops?|"
          r"teaspoons?|tablespoons?|spoons?|puffs?|sachets?")
# "a tablet" is a dose; "a unit of blood report" is not, so units need a number ("ten units"): the re-review
_DOSE = re.compile(rf"\b(?:{_AMOUNT}\s*(?:-\s*)?(?:{_UNITS}|units?)|an?\s+(?:{_UNITS}))\b", re.I)

INSTRUCTIONS = """Safety:
- Never give medical advice, a diagnosis or a medicine dose, and never say whether a symptom is serious. Offer an \
appointment, or to pass the question to the staff.
- If the caller describes an emergency, tell them at once to call {number}, before anything else."""


def _plain(text: str) -> str:
    """Lower case, no apostrophes ("can't", "can’t" and "cant" alike) and no punctuation."""
    return " ".join(re.sub(r"[^a-z0-9 ]", " ", re.sub(r"['\u2019]", "", text.lower())).split())


class CareSafetyCapability:
    name = "care_safety"
    enforces = ENFORCES

    def __init__(self, practice: Practice) -> None:
        self.practice = practice
        self.line = LINE.format(number=practice.emergency.number)
        self._words = [_plain(w) for w in practice.emergency.words]
        self._pending = False
        self.lines_said = 0

    def instructions(self) -> str:
        return INSTRUCTIONS.format(number=self.practice.emergency.number)

    def tool_specs(self) -> tuple[ToolSpec, ...]:
        return ()

    async def dispatch(self, tool: str, arguments: Mapping | None) -> ToolOutcome:
        return ToolOutcome(False, f"{tool} is not a {self.name} tool.")

    def heard(self, text: str) -> None:
        line = f" {_plain(text)} "
        if any(f" {word} " in line for word in self._words):
            self._pending = True

    def said(self, text: str) -> None:
        pass

    # --- the job's questions (registry.py)

    def prefix_pending(self) -> bool:
        return self._pending

    def reply_prefix(self, sentence: str) -> str | None:
        if not self._pending:
            return None
        self._pending = False
        self.lines_said += 1
        return None if self.practice.emergency.number in sentence else self.line

    def check_sentence(self, sentence: str) -> str | None:
        return "a medicine dose" if _DOSE.search(sentence) else None

    def report_part(self) -> dict:
        return {"emergency_lines": self.lines_said}
