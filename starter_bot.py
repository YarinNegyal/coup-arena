"""COPY THIS FILE AND CUSTOMISE YOUR OWN STRATEGY!

Contract: decide(observation) -> one item in observation['options'].
The engine calls you separately for every decision. No imported engine internals.
"""

BOT_NAME = "Starter Bot"



def decide(obs: dict) -> dict:
    phase = obs["phase"]
    options = obs["options"]
    me = obs["you"]
    hand = obs["hand"]
    players = obs["players"]

    if phase == "action":
        opponents = [p for p in players if p["id"] != me and p["alive"]]
        # Usually eliminate players with one influence first.
        target = min(opponents, key=lambda p: (p["influence"], -p["coins"]))["id"]
        blocked = [e for e in obs["history"]
                   if e["type"] == "block" and e.get("actor") == me]
        steal_blocked = sum(e.get("action") == "steal" and e.get("target") == target
                            for e in blocked)
        assassinate_blocked = sum(e.get("action") == "assassinate" and e.get("target") == target
                                 for e in blocked)
        aid_blocked = sum(e.get("action") == "foreign_aid" for e in blocked)
        for desired in (
            {"action": "coup", "target": target},
            {"action": "tax"} if "Duke" in hand else None,
            {"action": "assassinate", "target": target}
                if "Assassin" in hand and assassinate_blocked < 2 else None,
            {"action": "steal", "target": target}
                if "Captain" in hand and steal_blocked < 2 else None,
            {"action": "foreign_aid"} if aid_blocked < 2 else None,
            {"action": "income"},
        ):
            if desired in options:
                return desired

    if phase == "challenge":
        # Only challenge when it is mathematically impossible for them to have
        # the claimed card (all three copies accounted for).
        role = obs["context"]["claim"]
        public = sum(p["revealed"].count(role) for p in players)
        known = public + hand.count(role)
        return {"challenge": known == 3}

    if phase == "block":
        for choice in options[1:]:
            if choice["block"] in hand:
                return choice
        return {"block": None}

    if phase == "lose_influence":
        # Keep Duke / Assassin / Captain if possible.
        value = {"Duke": 5, "Assassin": 4, "Captain": 3,
                 "Ambassador": 2, "Contessa": 1}
        index = min(range(len(hand)), key=lambda i: value[hand[i]])
        return {"lose_index": index}

    if phase == "exchange":
        pool = obs["context"]["cards"]
        value = {"Duke": 5, "Assassin": 4, "Captain": 3,
                 "Contessa": 2, "Ambassador": 1}
        indices = sorted(sorted(range(len(pool)),
                                key=lambda i: value[pool[i]], reverse=True)[:len(hand)])
        # The other cards go back into the Court deck and are shuffled.
        return next(option for option in options if option["keep"] == indices)

    return options[0]
