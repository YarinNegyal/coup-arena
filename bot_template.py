"""COUP ARENA — your submission.

1. Copy this file to my_bot.py, set BOT_NAME, and change the decisions as you like.
2. Implement decide(observation) -> ONE dictionary from observation['options'].
3. Test: python check_bot.py my_bot:decide --games 200

Bluffing is ALLOWED. Seeing opponents' hidden cards is NOT.
You can use any Python logic; the starter example uses only legal options.
"""

BOT_NAME = "Your Bot Name"

# Optional dependency metadata for your local bot.
BOT_DEPENDENCIES = []



def decide(obs: dict) -> dict:
    """Your bot is called for actions, challenges, blocks, card losses and exchanges.

    obs['phase']   : action | challenge | block | lose_influence | exchange
    obs['hand']    : YOUR private roles only (e.g., ['Duke', 'Captain'])
    obs['players'] : public coins, influence count, revealed cards, names
    obs['history'] : all previous PUBLIC game events
    obs['context'] : information about the specific question
    obs['options'] : exact list of permitted response dictionaries

    IMPORTANT: return one of obs['options'], unchanged. If your answer is not
    in that list, the validator rejects your bot.
    """
    phase = obs["phase"]
    options = obs["options"]
    hand = obs["hand"]

    if phase == "action":
        # A tiny baseline: use tax if you actually have Duke, else earn coins.
        if {"action": "tax"} in options and "Duke" in hand:
            return {"action": "tax"}
        if {"action": "income"} in options:
            return {"action": "income"}
        # When you start a turn at 10+ coins, only coup options exist.
        return options[0]

    if phase == "challenge":
        # The template passes on every challenge offer.
        return {"challenge": False}

    if phase == "block":
        # This baseline only makes truthful blocks. Bluffing is allowed!
        for option in options:
            if option["block"] in hand:
                return option
        return {"block": None}

    if phase == "lose_influence":
        # Pick an influence to lose; index 0 is a legal baseline choice.
        return options[0]

    if phase == "exchange":
        # Choose which cards to KEEP; unused cards are shuffled into the deck.
        # Each option looks like {"keep": [0, 2]}.
        # Indices refer to obs["context"]["cards"].
        return options[0]

    # Defensive fallback for future API versions.
    return options[0]
