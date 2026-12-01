"""A first custom bot: cautious, simple, deliberately easy to improve."""

BOT_NAME = "The Banker"


def decide(obs: dict) -> dict:
    options = obs["options"]
    hand = obs["hand"]

    if obs["phase"] == "action":
        rivals = [p for p in obs["players"]
                  if p["alive"] and p["id"] != obs["you"]]
        # First remove the easiest opponent; use coins as a tie-breaker.
        target = min(rivals, key=lambda p: (p["influence"], -p["coins"]))["id"]
        for move in (
            {"action": "coup", "target": target},
            {"action": "tax"} if "Duke" in hand else None,
            {"action": "income"},
        ):
            if move in options:
                return move

    if obs["phase"] == "block":
        for choice in options:
            if choice.get("block") in hand:
                return choice  # Only blocks when we hold the card

    if obs["phase"] == "challenge":
        return {"challenge": False}  # Never risk a challenge

    return options[0]  # Legal exchange / influence-loss fallback
