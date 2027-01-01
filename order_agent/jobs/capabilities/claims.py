"""Whether a sentence claims something happened, or promises it will (spec 023 SC-005, FR-018; the reviews of
2027-01-02): for the guards that keep the agent from saying "booked", "sent" or "someone will call you back" before it
is true. When in doubt, a sentence counts as a claim: a true sentence dropped is silent, a false one heard is wrong.

A sentence is judged clause by clause. A clause ends at a comma, a semicolon, a dash, "and", "but", "so", "then", a
"?", "!", or a full stop; not at the ":" or "." of a time ("10:00", "10.30") or of "a.m.", or the "." after a title
("Dr."). Each match is judged in its own clause:

- **A claim by default** (the third re-review): any clause with the verb ("you're booked", "the 11:00 slot is now
  booked for you", "Tuesday at 11:00 is confirmed", "Booked for Monday.") is a claim, unless it says the time is taken
  ("we're fully booked", "Tuesday is all booked", "it's already booked", "just been booked by someone else") or the
  caller did it ("you've confirmed your number"). "All booked" is a taken time unless it is about the caller ("you're
  all booked").
- **Not a claim** when its clause is a question, or has a negation or a modal ("will", "can") before the verb, or
  "nothing"/"not yet" right after it, or when a condition about the caller or the agent is in its clause or the one just
  before it ("once it's booked, ...", "if you say yes, ...").
- **A promise** ("you'll get a WhatsApp", "they'll call you back") is made with a modal; it is not one only when its
  clause is a question or has a negation before it, or when the agent's own offer or a condition about the caller or
  the agent comes before it or after it in its clause ("I can pass it on, and someone will call you back", "you'll get
  a WhatsApp after I book it"). A time ("before the end of the day", "once the desk opens") does not make a promise
  into a condition.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

_TITLE = r"(?<!\bdr)(?<!\bmr)(?<!\bms)(?<!\bmrs)(?<!\bprof)(?<!\bst)"
_DELIMITER = re.compile(rf"[,;!?]|(?<!\d):(?!\d)|(?<!\d){_TITLE}\.(?!\d)|\s[-\u2013\u2014]\s|[\u2013\u2014]|"
                        r"\b(?:and|but|so|then)\b", re.I)
_ABBREVIATION = re.compile(r"\b([a-z])\.([a-z])\.", re.I)  # "a.m.", "p.m.", "e.g.": no full stops in them
_NEGATION = re.compile(r"n't\b|\b(?:not|no|nothing|never|cannot|unable)\b", re.I)
_NOTHING_AFTER = re.compile(r"^\s*(?:nothing|not\s+yet|no\s+one|yet)\b", re.I)
_MODAL = re.compile(r"\b(?:will|'ll|would|'d|can|could|shall|should|may|might|going\s+to|want|need|let\s+me|let'?s)\b",
                    re.I)
# A condition about what the caller or the agent does: "once it's booked", "if you say yes", "after I book it"
_OWN_CONDITION = re.compile(r"\b(?:if|once|when|after|as\s+soon\s+as|until|before)\s+(?:i\b|i'm|i've|i'll|we\b|we've|"
                            r"it'?s\b|it\s+is|it\s+has|your\b|you\s+(?:say|confirm|agree|like|want|choose|pick|"
                            r"tell|give|need|'d\s+like))", re.I)
# For a promise, fewer: a time ("before it's too late", "when it's quiet") does not excuse one
_PROMISE_CONDITION = re.compile(r"\b(?:if|once|after|as\s+soon\s+as)\s+(?:i\b|i'm|i've|i'll|we\b|we've|it'?s\b|"
                                r"it\s+is|it\s+has|you\s+(?:say|confirm|agree|like|want|choose|pick))", re.I)
_OFFER = re.compile(r"\b(?:i\s+can|i\s+could|i'll|i\s+will|i'd|i\s+would|shall\s+i|would\s+you\s+like|do\s+you\s+want|"
                    r"want\s+me\s+to|if\s+you\s+like|if\s+you\s+want|happy\s+to)\b", re.I)
_OPENER = re.compile(r"^\s*(?:(?:i'?m|i\s+am)\s+(?:afraid|sorry)|sorry|unfortunately|apologies)\b[\s,]*", re.I)
# The time is taken: "we're fully booked", "it's already booked", "booked up", "been booked by someone"
_TAKEN = re.compile(r"\b(?:already|fully|completely)\s+booked\b|\bbooked\s+(?:up|out|solid|by|until|till|from)\b|"
                    r"\bbeen\s+booked\s+by\b|\bsomeone\s+else\b|\bgot\s+booked\b|\bwas\s+just\s+booked\b", re.I)
# Taken too, unless the clause is about the caller: "Tuesday is all booked", "10:00 and 10:20 are booked, but 10:40 is
# free" (the sentence says what is free: the fourth re-review)
_ALL_BOOKED = re.compile(r"\ball\s+booked\b", re.I)
_AVAILABILITY = re.compile(r"\b(?:free|available|open)\b", re.I)
_THE_CALLER = re.compile(r"\b(?:you'?re|you\s+are|you'?ve\s+been|you\s+have\s+been|i'?ve|i\s+have|we'?ve\s+got\s+you)\b",
                         re.I)
_ABOUT_CALLER = re.compile(r"\b(?:you'?re|you\s+are|you|your|i'?ve|i\s+have|we'?ve|it'?s|it\s+is|that'?s)\b", re.I)
_CALLER_DID = re.compile(r"\b(?:you'?ve|you\s+have)\s*$", re.I)  # "you've confirmed", "you've changed"


@dataclass(frozen=True)
class _Place:
    clause: str  # the whole clause
    before: str  # the clause, up to the match
    after: str  # the clause, after the match
    sentence_before: str  # the whole sentence, up to the match
    near_before: str  # the clause before it and its own, up to the match: where a condition for it may be
    question: bool  # its clause ends with "?"


def _place(sentence: str, start: int, end: int) -> _Place:
    starts = [m.end() for m in _DELIMITER.finditer(sentence, 0, start)]
    clause_start = starts[-1] if starts else 0
    near_start = starts[-2] if len(starts) > 1 else 0
    after = _DELIMITER.search(sentence, end)
    clause_end = after.start() if after is not None else len(sentence)
    question = after.group(0) == "?" if after is not None else sentence.rstrip().endswith("?")
    return _Place(sentence[clause_start:clause_end], sentence[clause_start:start], sentence[end:clause_end],
                  sentence[:start], sentence[near_start:start], question)


def _plain(sentence: str) -> str:
    return _ABBREVIATION.sub(r"\1\2", sentence)


def states(sentence: str, verb: re.Pattern[str], near: re.Pattern[str] | None = None,
           unless: re.Pattern[str] | None = None, about_caller: bool = False) -> bool:
    """Whether the sentence says, as done, what ``verb`` matches ("booked", "cancelled"); with ``near``, only in a
    clause that also names it ("sent" and "WhatsApp"); not in a clause that ``unless`` matches; with ``about_caller``,
    only when the clause is about the caller or the booking ("your appointment is scheduled", "reserved for you"; not
    "the gynaecologist is scheduled on Tuesdays")."""
    sentence = _plain(sentence)
    for match in verb.finditer(sentence):
        place = _place(sentence, match.start(), match.end())
        if near is not None and not near.search(place.clause):
            continue
        if unless is not None and unless.search(place.clause):
            continue
        before = _OPENER.sub("", place.before)
        if place.question or _NEGATION.search(before) or _NOTHING_AFTER.search(place.after) or _MODAL.search(before):
            continue
        if _OWN_CONDITION.search(place.near_before) or _CALLER_DID.search(before):
            continue
        if about_caller and not _ABOUT_CALLER.search(place.clause):
            continue
        if _TAKEN.search(place.clause):
            continue  # "we're fully booked", "it's already booked": the time is taken
        if (_ALL_BOOKED.search(place.clause) or _AVAILABILITY.search(sentence)) and not _THE_CALLER.search(before):
            continue  # "Tuesday is all booked", "10:00 is booked, but 10:40 is free"; not "you're all booked"
        return True
    return False


def promises(sentence: str, pattern: re.Pattern[str], unless: re.Pattern[str] | None = None) -> bool:
    """Whether the sentence promises what ``pattern`` matches ("you'll get a WhatsApp", "call you back"); not in a
    clause that ``unless`` matches."""
    sentence = _plain(sentence)
    for match in pattern.finditer(sentence):
        place = _place(sentence, match.start(), match.end())
        if place.question or _NEGATION.search(place.before) or (unless is not None and unless.search(place.clause)):
            continue
        if _PROMISE_CONDITION.search(place.near_before) or _OFFER.search(place.sentence_before):
            continue
        if _PROMISE_CONDITION.search(place.after) or _OFFER.search(place.after):  # "... after I book it", "if you like"
            continue
        return True
    return False
