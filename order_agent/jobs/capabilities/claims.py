"""Whether a sentence claims something happened, or promises it will (spec 023 SC-005, FR-018; the review of
2027-01-02): for the guards that keep the agent from saying "booked", "sent" or "someone will call you back" before it
is true.

A sentence is judged clause by clause (commas, semicolons, "and", "but", "so" and the end of a sentence part end it, not
the ":" of "10:00" or the "." of "Dr."), so
"You're booked, anything else?" is a claim although the sentence ends in a question. A **state** claim ("you're
booked", "it's cancelled", "booked for Monday") is not one when its own clause is a question, or has a negation or a
modal ("will", "can", "would") before the verb, or a negation anywhere ("changed nothing yet"), or says the time is taken
("fully booked", "booked by someone else"), or when a condition ("if", "once", "when", "after") comes before it in the
sentence. A **promise** ("you'll get a WhatsApp", "they can call you back") is made with a modal, so only a
question, a negation in its clause, or a condition or the agent's own offer before it or after it in its clause ("I can
pass it on, and someone will call you back", "you'll get a WhatsApp after I book it") keep it from being one.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

# A clause ends at a comma, a semicolon, a dash, "and", "but", "so", "then", or the end of a sentence part; not at the
# ":" or "." of a time ("10:00", "10.30") or the "." after a title ("Dr."): the re-review of 2027-01-02
_TITLE = r"(?<!\bdr)(?<!\bmr)(?<!\bms)(?<!\bmrs)(?<!\bprof)(?<!\bst)"
_END = rf"(?<!\d)[:](?!\d)|(?<!\d){_TITLE}[.](?!\d)|[!?]"
_DELIMITER = re.compile(rf"[,;]|{_END}|\s-\s|\b(?:and|but|so|then)\b", re.I)
_NEGATION = re.compile(r"n't\b|\b(?:not|no|nothing|never|cannot|unable)\b", re.I)
_MODAL = re.compile(r"\b(?:will|'ll|would|'d|can|could|shall|should|may|might|going\s+to|want|need)\b", re.I)
_CONDITION = re.compile(r"\b(?:if|once|when|after|as\s+soon\s+as|until|before)\b", re.I)
_OFFER = re.compile(r"\b(?:i\s+can|i\s+could|i'll|i\s+will|i'd|i\s+would|shall\s+i|would\s+you\s+like|do\s+you\s+want|"
                    r"want\s+me\s+to|if\s+you\s+like|happy\s+to)\b", re.I)
_SUBJECT = re.compile(r"\b(?:you'?re|you\s+are|you|your\b[^,;]*?\b(?:appointment|booking|visit|slot)|it'?s|it\s+is|it|that'?s|"
                      r"that\s+is|that|i'?ve|i\s+have|i|we'?ve|we\s+have|we|all\s+(?:set|done)|everything\s+is|"
                      r"(?:the|a|your)\s+(?:whats\s*app\s+)?(?:message|confirmation|question))\b", re.I)
_FILLERS = frozenset({"", "okay", "ok", "great", "perfect", "done", "all done", "lovely", "wonderful", "good", "right",
                      "sure", "thank you", "thanks", "so"})
# A time that is taken, not a booking made: "it's already booked", "fully booked", "booked up", "just been booked by"
_TAKEN = re.compile(r"\b(?:already|fully|all|completely|just)\s+(?:been\s+)?booked\b|\bbooked\s+(?:up|out|by)\b|"
                    r"\bbeen\s+booked\s+by\b", re.I)


@dataclass(frozen=True)
class _Place:
    clause: str  # the whole clause
    clause_before: str  # the clause, up to the match
    clause_after: str  # the clause, after the match
    sentence_before: str  # the whole sentence, up to the match
    question: bool  # its clause ends with "?"


def _place(sentence: str, start: int, end: int) -> _Place:
    before = [m.end() for m in _DELIMITER.finditer(sentence, 0, start)]
    clause_start = before[-1] if before else 0
    after = _DELIMITER.search(sentence, end)
    clause_end = after.start() if after is not None else len(sentence)
    question = after.group(0) == "?" if after is not None else sentence.rstrip().endswith("?")
    return _Place(sentence[clause_start:clause_end], sentence[clause_start:start], sentence[end:clause_end],
                  sentence[:start], question)


def states(sentence: str, verb: re.Pattern[str], near: re.Pattern[str] | None = None,
           unless: re.Pattern[str] | None = None) -> bool:
    """Whether the sentence says, as done, what ``verb`` matches ("booked", "cancelled"); with ``near``, only in a
    clause that also names it ("sent" and "WhatsApp"); not in a clause that ``unless`` matches."""
    for match in verb.finditer(sentence):
        place = _place(sentence, match.start(), match.end())
        if near is not None and not near.search(place.clause):
            continue
        if unless is not None and unless.search(place.clause):
            continue
        clause = place.clause_before
        if place.question or _NEGATION.search(place.clause) or _MODAL.search(clause):
            continue
        if _CONDITION.search(place.sentence_before) or _TAKEN.search(place.clause):
            continue
        if _SUBJECT.search(clause) or clause.strip(" ,.-!").lower() in _FILLERS:
            return True
    return False


def promises(sentence: str, pattern: re.Pattern[str], unless: re.Pattern[str] | None = None) -> bool:
    """Whether the sentence promises what ``pattern`` matches ("you'll get a WhatsApp", "call you back"); not in a
    clause that ``unless`` matches."""
    for match in pattern.finditer(sentence):
        place = _place(sentence, match.start(), match.end())
        if place.question or _NEGATION.search(place.clause) or (unless is not None and unless.search(place.clause)):
            continue
        if _CONDITION.search(place.sentence_before) or _OFFER.search(place.sentence_before):
            continue
        if _CONDITION.search(place.clause_after) or _OFFER.search(place.clause_after):  # "... after I book it"
            continue
        return True
    return False
