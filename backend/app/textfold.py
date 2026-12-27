"""Vereinheitlicht Text, damit verschiedene Schreibweisen gefunden werden."""

import unicodedata

UMLAUTS = {"ä": "ae", "ö": "oe", "ü": "ue"}
SEPARATORS = set("-‐‑‒–—/_")


def fold_map(text: str) -> tuple[str, list[int]]:
    """Gibt den vereinheitlichten Text und je Zeichen die Stelle im Original zurück."""
    folded: list[str] = []
    positions: list[int] = []
    for index, original in enumerate(text):
        if original == "\u00ad":  # weiches Trennzeichen
            continue
        if original.isspace() or original in SEPARATORS:
            if folded and folded[-1] != " ":
                folded.append(" ")
                positions.append(index)
            continue
        for char in unicodedata.normalize("NFKC", original).casefold():  # ß wird zu ss
            if char in UMLAUTS:
                char = UMLAUTS[char]
            else:
                char = "".join(
                    c for c in unicodedata.normalize("NFD", char) if not unicodedata.combining(c)
                )
            for part in char:
                folded.append(part)
                positions.append(index)
    return "".join(folded), positions


def fold(text: str) -> str:
    return fold_map(text)[0].strip()
