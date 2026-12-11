"""Match product names against search phrases (Polish diacritics ignored).

- `gin`     matches the whole word only ("Gin London Dry", not "Ginger ale")
- `wódk*`   matches words starting with "wodk" ("Wódka", "wódki")
- `jack daniel*` phrases of several words match in that order
"""

from __future__ import annotations

import re
import unicodedata


def normalize(text: str) -> str:
    text = text.lower().replace("ł", "l")
    text = unicodedata.normalize("NFKD", text)
    return "".join(c for c in text if not unicodedata.combining(c))


def _pattern(phrase: str) -> re.Pattern[str]:
    parts = []
    for word in normalize(phrase).split():
        prefix = word.endswith("*")
        word = re.escape(word.rstrip("*"))
        parts.append(word + (r"\w*" if prefix else r"\b"))
    return re.compile(r"\b" + r"\s+".join(parts))


def matcher(phrases: list[str]):
    """Return a function name -> matched phrase (or None). No phrases: everything matches."""
    compiled = [(p, _pattern(p)) for p in phrases if p.strip()]

    def match(name: str) -> str | None:
        if not compiled:
            return ""
        text = normalize(name)
        for phrase, pattern in compiled:
            if pattern.search(text):
                return phrase
        return None

    return match
