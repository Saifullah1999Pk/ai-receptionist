"""Whether a sentence claims something happened, or promises it will (spec 023 SC-005, FR-018; the reviews of
2027-01-02): for the guards that keep the agent from saying "booked", "sent" or "someone will call you back" before it
is true. When in doubt, a sentence counts as a claim: a true sentence dropped is silent, a false one heard is wrong.

A sentence is judged clause by clause. A clause ends at a comma, a semicolon, a dash, "and", "but", "so", "then", a
"?", "!", or a full stop; not at the ":" or "." of a time ("10:00", "10.30") or of "a.m.", or the "." after a title
("Dr."). Each match is judged in its own clause:

- **Who it is about.** A clause about the caller, the agent or the booking ("you're booked", "I've booked you",
  "it's booked", "your appointment at 10:00 is booked") is a claim, unless it says the time is taken ("it's already
  booked", "it's fully booked"). A bare verb ("Booked for Monday.") is a claim. A clause about someone or something
  else ("Tuesday is all booked", "Monday is fully booked") says what is free, and is not; an opener like "I'm afraid"
  or "sorry" does not make it about the agent.
- **Not a claim** when its clause is a question, or has a negation or a modal ("will", "can") before the verb, or
  "nothing"/"not yet" right after it, or when a condition about the caller or the agent comes before it ("once it's
  booked", "if you say yes", "after I book it").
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
_MODAL = re.compile(r"\b(?:will|'ll|would|'d|can|could|shall|should|may|might|going\s+to|want|need)\b", re.I)
# A condition about what the caller or the agent does: "once it's booked", "if you say yes", "after I book it"
_OWN_CONDITION = re.compile(r"\b(?:if|once|when|after|as\s+soon\s+as|until|before)\s+(?:i\b|i'm|i've|i'll|we\b|we've|"
                            r"it'?s\b|it\s+is|it\s+has|that'?s\b|you\s+(?:say|confirm|agree|like|want|choose|pick|tell|"
                            r"give|call)|your\s+(?:appointment|booking))", re.I)
_OFFER = re.compile(r"\b(?:i\s+can|i\s+could|i'll|i\s+will|i'd|i\s+would|shall\s+i|would\s+you\s+like|do\s+you\s+want|"
                    r"want\s+me\s+to|if\s+you\s+like|if\s+you\s+want|happy\s+to)\b", re.I)
# Who a clause is about: the caller, the agent, or the booking
_PERSON = re.compile(r"\b(?:you'?re|you\s+are|you|your|i'?ve|i'?m|i\s+have|i|we'?ve|we'?re|we\s+have|we|everything)\b",
                     re.I)
_THE_BOOKING = re.compile(r"\b(?:it'?s|it\s+is|it\s+has|it|that'?s|that\s+is|that|this\s+is|"
                          r"(?:the|a)\s+(?:whats\s*app\s+)?(?:message|confirmation|appointment|booking))\b", re.I)
_OPENER = re.compile(r"^\s*(?:(?:i'?m|i\s+am)\s+(?:afraid|sorry)|sorry|unfortunately|apologies)\b[\s,]*", re.I)
_FILLERS = frozenset({"", "okay", "ok", "great", "perfect", "done", "all done", "lovely", "wonderful", "good", "right",
                      "sure", "thank you", "thanks", "alright", "great news", "all right"})
# The time is taken: "it's already booked", "fully booked", "booked up", "been booked by someone"
_TAKEN = re.compile(r"\b(?:already|fully|completely)\s+booked\b|\bbooked\s+(?:up|out)\b|\bbeen\s+booked\s+by\b", re.I)


@dataclass(frozen=True)
class _Place:
    clause: str  # the whole clause
    before: str  # the clause, up to the match
    after: str  # the clause, after the match
    sentence_before: str  # the whole sentence, up to the match
    question: bool  # its clause ends with "?"


def _place(sentence: str, start: int, end: int) -> _Place:
    starts = [m.end() for m in _DELIMITER.finditer(sentence, 0, start)]
    clause_start = starts[-1] if starts else 0
    after = _DELIMITER.search(sentence, end)
    clause_end = after.start() if after is not None else len(sentence)
    question = after.group(0) == "?" if after is not None else sentence.rstrip().endswith("?")
    return _Place(sentence[clause_start:clause_end], sentence[clause_start:start], sentence[end:clause_end],
                  sentence[:start], question)


def _plain(sentence: str) -> str:
    return _ABBREVIATION.sub(r"\1\2", sentence)


def states(sentence: str, verb: re.Pattern[str], near: re.Pattern[str] | None = None,
           unless: re.Pattern[str] | None = None) -> bool:
    """Whether the sentence says, as done, what ``verb`` matches ("booked", "cancelled"); with ``near``, only in a
    clause that also names it ("sent" and "WhatsApp"); not in a clause that ``unless`` matches."""
    sentence = _plain(sentence)
    for match in verb.finditer(sentence):
        place = _place(sentence, match.start(), match.end())
        if near is not None and not near.search(place.clause):
            continue
        if unless is not None and unless.search(place.clause):
            continue
        before = _OPENER.sub("", place.before)  # "I'm afraid Tuesday is all booked": about Tuesday
        if place.question or _NEGATION.search(before) or _NOTHING_AFTER.search(place.after) or _MODAL.search(before):
            continue
        if _OWN_CONDITION.search(place.sentence_before):
            continue
        if _PERSON.search(before):
            return True  # about the caller or the agent: "you're all booked", "I've just booked you"
        if _THE_BOOKING.search(before):
            if _TAKEN.search(place.clause):
                continue  # "it's already booked": the time is taken
            return True
        if before.strip(" ,.-!").lower() in _FILLERS:
            return True  # "Booked for Monday.", "Great news - booked."
        # about someone or something else: "Tuesday is all booked", "Monday is fully booked"
    return False


def promises(sentence: str, pattern: re.Pattern[str], unless: re.Pattern[str] | None = None) -> bool:
    """Whether the sentence promises what ``pattern`` matches ("you'll get a WhatsApp", "call you back"); not in a
    clause that ``unless`` matches."""
    sentence = _plain(sentence)
    for match in pattern.finditer(sentence):
        place = _place(sentence, match.start(), match.end())
        if place.question or _NEGATION.search(place.before) or (unless is not None and unless.search(place.clause)):
            continue
        if _OWN_CONDITION.search(place.sentence_before) or _OFFER.search(place.sentence_before):
            continue
        if _OWN_CONDITION.search(place.after) or _OFFER.search(place.after):  # "... after I book it", "... if you like"
            continue
        return True
    return False
