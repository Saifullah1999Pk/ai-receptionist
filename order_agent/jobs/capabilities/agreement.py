"""Agreement words (spec 015 research R3, moved here for spec 023): whether a customer's line is a clear yes to a
read-back, says the order is complete, or takes a yes back. Shared by the ordering and appointments capabilities.
"""

from __future__ import annotations

import re

from order_agent.model.spoken_numbers import NUMBER_WORDS

# --- a clear yes (spec 015 research R3)

_YES = ("yes", "yeah", "yep", "yup", "sure", "ok", "okay", "alright", "all right", "goahead", "please do",
        "that's right", "thats right", "that is right", "correct", "addit", "do it", "ofcourse",
        "confirm", "confirmed", "absolutely", "perfect", "sounds good", "that's correct", "thats correct",
        "that is correct", "haan", "ji haan", "jee haan")
_NOT_A_YES = frozenset({
    "no", "nope", "not", "don't", "dont", "wait", "hold", "hang", "but", "change", "remove", "instead", "actually",
    "cancel", "without", "except", "more", "another", "also", "extra", "minus", "less", "make", "maybe", "hmm", "think",
    "and", "plus", "with", "too", "well", "let", "check", "second", "minute", "moment", "repeat", "again", "sorry",
    "pardon", "what", "how", "why", "which", "when", "where", "who", "total",
    "nah", "never", "stop", "forget", "wrong", "scratch", "undo",
    "one", "two", "three", "four", "five", "six", "seven", "eight", "nine", "ten", "eleven", "twelve", "dozen", "half"}
    | NUMBER_WORDS)  # a number in words changes the order as a figure does (spec 018: Deepgram writes the words)
_PHRASES = ((re.compile(r"\badd (?:it|them|that|this|the order|my order|everything)\b"), "addit"),
            (re.compile(r"\bgo ahead(?: and)?\b"), "goahead"), (re.compile(r"\bof course\b"), "ofcourse"),
            (re.compile(r"\bwhy not\b"), "whynot"), (re.compile(r"\band (?:thank you|thanks)\b"), "thanks"))
# "a hundred percent" is a yes word, not a quantity (Pakistani English; spec 020)
_FULL_YES = re.compile(r"\b(?:a\s+)?(?:hundred|100)\s*(?:%|per\s?cent\b)")
# Sounds before the answer, as the recogniser writes them ("Uh, yes."); "hmm" is doubt, and stays.
_FILLERS = re.compile(r"^(?:(?:uh|uhm|um|umm|oh|ah|er|erm)\b[\s,.!-]*)+")


def _answer_words(text: str) -> list[str] | None:
    """The line's words, fillers before it dropped and set phrases joined ("add it" is one word); None for a question
    or a line with a number."""
    line = _FILLERS.sub("", text.strip().lower().replace("\u2019", "'"))
    line = _FULL_YES.sub("absolutely", line)  # "Yes, hundred percent.", "Yes, 100%." (spec 020)
    if "?" in line or re.search(r"\d", line):
        return None
    for phrase, token in _PHRASES:
        line = phrase.sub(token, line)
    return re.findall(r"[a-z']+", line)


def _changes_or_doubts(words: list[str]) -> bool:
    return any(w in _NOT_A_YES or w == "add" for w in words)


def is_clear_yes(text: str) -> bool:
    """A customer's line that agrees to the read-back and asks for nothing else: it starts with a yes, has no question,
    and has no word that changes, doubts or takes back the order ("yes, but change one" and "hmm, maybe" are not)."""
    words = _answer_words(text)
    if not words:
        return False
    joined = " ".join(words)
    if not any(joined == y or joined.startswith(y + " ") for y in _YES):
        return False
    return not _changes_or_doubts(words)


_DONE = re.compile(r"\b(?:that's|thats|that is|that'll be|that will be) (?:all|it|everything)\b|\bnothing else\b")


def says_done(text: str) -> bool:
    """The customer says the order is complete ("That's all.", "Nothing else."), and asks nothing."""
    line = text.lower().replace("\u2019", "'")
    return "?" not in line and bool(_DONE.search(line))


def takes_back(text: str) -> bool:
    """A line after a yes that changes or doubts the order ("wait", "and one more", a question); "Cart." or "Thank you."
    (the recogniser often splits one answer in two) does not."""
    words = _answer_words(text)
    return words is None or _changes_or_doubts(words)
