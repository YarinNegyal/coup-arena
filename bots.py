"""Example opponents (intentionally simple; not meant to be unbeatable)."""
import hashlib
import json

from starter_bot import decide as starter


def random_bot(obs: dict) -> dict:
    """Random but reproducible from the observation, including private hand."""
    payload = json.dumps({
        "seat": obs["you"], "phase": obs["phase"],
        "hand": obs["hand"], "turn": len(obs["history"]),
        "context": obs["context"],
    }, sort_keys=True).encode("utf-8")
    number = int.from_bytes(hashlib.sha256(payload).digest()[:8], "big")
    return obs["options"][number % len(obs["options"])]


def greedy(obs: dict) -> dict:
    if obs["phase"] == "action":
        options = obs["options"]
        me = obs["you"]
        opponents = [p for p in obs["players"] if p["id"] != me and p["alive"]]
        target = max(opponents, key=lambda p: (p["coins"], -p["influence"]))["id"]
        for move in ({"action": "coup", "target": target},
                     {"action": "tax"},
                     {"action": "steal", "target": target},
                     {"action": "foreign_aid"}):
            if move in options:
                return move
    # Use starter bot's sensible reactions and exchange choices.
    return starter(obs)


def aggressive(obs: dict) -> dict:
    if obs["phase"] == "action":
        options = obs["options"]
        me = obs["you"]
        opponents = [p for p in obs["players"] if p["id"] != me and p["alive"]]
        target = min(opponents, key=lambda p: (p["influence"], -p["coins"]))["id"]
        assassination_blocks = sum(
            event["type"] == "block" and event.get("action") == "assassinate"
            and event.get("actor") == me and event.get("target") == target
            for event in obs["history"])
        for move in ({"action": "coup", "target": target},
                     {"action": "assassinate", "target": target}
                       if assassination_blocks < 2 else None,
                     {"action": "tax"},
                     {"action": "steal", "target": target}):
            if move is not None and move in options:
                return move
    if obs["phase"] == "block":
        # A bold bluff: try blocking even without the card.
        return obs["options"][-1]
    if obs["phase"] == "challenge":
        return {"challenge": False}  # Vulnerable to obvious bluffs!
    return starter(obs)
