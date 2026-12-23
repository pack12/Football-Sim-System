"""How you like to watch games. Kept in the save, and only about what you see: no game plays out differently."""
from __future__ import annotations

# The dropdowns of game_viewer.html, by their id, with everything each one offers. The usual choice is first.
CHOICES = {"talk": ("on", "off"), "only": ("full", "key"), "speed": ("1", "0.5", "2", "4"), "tags": ("spot", "number", "name")}


def usual() -> dict[str, str]:
    return {key: values[0] for key, values in CHOICES.items()}


def check_viewing(wanted: object, now: dict[str, str] | None = None) -> dict[str, str]:
    """What was asked for on top of `now`, or a KeyError for anything the game page does not offer."""
    if not isinstance(wanted, dict):
        raise KeyError("Those viewing settings make no sense.")
    for key, value in wanted.items():
        if key not in CHOICES:
            raise KeyError(f"There is no viewing setting called {str(key)[:40]!r}.")
        if value not in CHOICES[key]:
            raise KeyError("One of those viewing settings is not a choice. Pick another one.")
    return (now or usual()) | wanted


def kept_viewing(saved: object) -> dict[str, str]:
    """From a file. Whatever is missing or strange there is as usual, because it is no reason to refuse a league."""
    saved = saved if isinstance(saved, dict) else {}
    return {key: saved[key] if saved.get(key) in values else values[0] for key, values in CHOICES.items()}
