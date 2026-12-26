"""Check that no name, address word or city in the client's 2,000 events is on the list of words the AI may see.

    .venv/bin/python scripts/check_safe_words.py

The client's file is not in git, so this is a script and not a test. Its text is in English letters,
so Hindi and Tamil script words on our list can only be checked by a person.
"""

import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from app.language import normalize  # noqa: E402
from app.safe_words import SAFE_WORDS  # noqa: E402


def words_in_events(path):
    """Return ({kind: set of words}, number of events)."""
    found, count = {"name": set(), "address": set(), "city": set()}, 0
    for line in open(path, encoding="utf-8"):
        event, count = json.loads(line), count + 1
        for kind, text in (("name", event["customer"].get("name")), ("address", event["address"].get("line1")), ("city", event["address"].get("city"))):
            found[kind].update(re.findall(r"[^\W\d_]+", normalize(text or "")))
    return found, count


def main():
    files = sorted((ROOT / "data").glob("*/ndr_events.jsonl"))
    if not files:
        sys.exit("ndr_events.jsonl not found in data/")
    found, count = words_in_events(files[0])
    overlap = {kind: sorted(words & SAFE_WORDS) for kind, words in found.items()}
    print(f"{len(SAFE_WORDS)} safe words, {count} events, different words: " + ", ".join(f"{len(words)} {kind}" for kind, words in found.items()))
    print("OVERLAP:" if any(overlap.values()) else "no overlap", {kind: words for kind, words in overlap.items() if words} or "")
    sys.exit(1 if any(overlap.values()) else 0)


if __name__ == "__main__":
    main()
