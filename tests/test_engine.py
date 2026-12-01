"""Regression tests for Coup rules. Run: python -m unittest discover -s tests -v"""
from collections import Counter
import unittest

from engine import CoupGame, Entrant, InvalidMove, ROLES
from bots import greedy, aggressive, random_bot
from starter_bot import decide as starter


def policy(action="income", target=None, challenge=False, block=None, keep=None):
    def decide(obs):
        options = obs["options"]
        if obs["phase"] == "action":
            sought = {"action": action}
            if target is not None:
                sought["target"] = target
            return sought if sought in options else options[0]
        if obs["phase"] == "challenge":
            return {"challenge": challenge}
        if obs["phase"] == "block":
            wished = {"block": block}
            return wished if wished in options else {"block": None}
        if obs["phase"] == "exchange" and keep is not None:
            return next((op for op in options if op["keep"] == keep), options[0])
        return options[0]
    return decide


def game(*policies):
    return CoupGame([Entrant(f"player{i}", p) for i, p in enumerate(policies)], seed=41)


def rig(g, hands):
    """Set a controlled deal while preserving the 3-of-each card inventory."""
    leftovers = Counter({role: 3 for role in ROLES})
    for hand in hands:
        for role in hand:
            leftovers[role] -= 1
            if leftovers[role] < 0:
                raise AssertionError(f"More than 3 copies of {role}")
    for s, hand in zip(g.seats, hands):
        s["hand"] = list(hand)
    g.deck = [role for role, count in leftovers.items() for _ in range(count)]
    g.rng.shuffle(g.deck)
    g.history = []
    g.record("start", message="Game begins")


def inventory(g):
    cards = list(g.deck)
    for s in g.seats:
        cards.extend(s["hand"])
        cards.extend(s["revealed"])
    return Counter(cards)


class CoupTests(unittest.TestCase):
    def test_initial_deal_and_visibility(self):
        g = game(policy(), policy(), policy(), policy())
        self.assertEqual([s["coins"] for s in g.seats], [2, 2, 2, 2])
        self.assertEqual(len(g.deck), 7)
        self.assertEqual(inventory(g), Counter({role: 3 for role in ROLES}))
        obs = []
        g.entrants[0] = Entrant("player0", lambda o: (obs.append(o) or o["options"][0]))
        g.take_turn(0)
        self.assertNotIn("deck", obs[0])
        self.assertNotIn("hand", obs[0]["players"][1])
        self.assertEqual(len(obs[0]["hand"]), 2)

    def test_two_player_published_first_player_one_coin(self):
        g = game(policy(), policy())
        self.assertEqual([s["coins"] for s in g.seats], [1, 2])

    def test_forced_coup_at_ten(self):
        g = game(policy("income"), policy())
        g.seats[0]["coins"] = 10
        self.assertEqual(g.action_options(0), [{"action": "coup", "target": 1}])
        g.take_turn(0)
        self.assertEqual(g.seats[0]["coins"], 3)
        self.assertEqual(len(g.seats[1]["hand"]), 1)

    def test_true_duke_survives_challenge_and_recycles_card(self):
        g = game(policy("tax"), policy(challenge=True), policy())
        rig(g, [["Duke", "Captain"], ["Ambassador", "Contessa"], ["Assassin", "Duke"]])
        g.take_turn(0)
        self.assertEqual(g.seats[0]["coins"], 5)
        self.assertEqual(len(g.seats[1]["hand"]), 1)
        self.assertEqual(len(g.seats[0]["hand"]), 2)
        self.assertEqual(inventory(g), Counter({role: 3 for role in ROLES}))

    def test_false_tax_challenged_and_cancelled(self):
        g = game(policy("tax"), policy(challenge=True))
        rig(g, [["Captain", "Contessa"], ["Duke", "Assassin"]])
        g.take_turn(0)
        self.assertEqual(g.seats[0]["coins"], 1)
        self.assertEqual(len(g.seats[0]["hand"]), 1)

    def test_assassination_challenge_refunds_cost(self):
        g = game(policy("assassinate", target=1), policy(challenge=True))
        rig(g, [["Duke", "Captain"], ["Assassin", "Contessa"]])
        g.seats[0]["coins"] = 3
        g.take_turn(0)
        self.assertEqual(g.seats[0]["coins"], 3)
        self.assertEqual(len(g.seats[0]["hand"]), 1)
        self.assertEqual(len(g.seats[1]["hand"]), 2)

    def test_blocked_assassination_still_costs_three(self):
        g = game(policy("assassinate", target=1), policy(block="Contessa"))
        rig(g, [["Assassin", "Captain"], ["Contessa", "Duke"]])
        g.seats[0]["coins"] = 3
        g.take_turn(0)
        self.assertEqual(g.seats[0]["coins"], 0)
        self.assertEqual(len(g.seats[1]["hand"]), 2)

    def test_false_contessa_challenged_causes_double_loss(self):
        # Actor challenges target's fake Contessa. Target loses one influence
        # for bluffing and another from the still-resolving assassination.
        def actor(obs):
            if obs["phase"] == "challenge" and obs["context"]["kind"] == "block":
                return {"challenge": True}
            return policy("assassinate", target=1)(obs)
        g = game(actor, policy(block="Contessa"))
        rig(g, [["Assassin", "Duke"], ["Captain", "Ambassador"]])
        g.seats[0]["coins"] = 3
        g.take_turn(0)
        self.assertFalse(g.alive(1))
        self.assertEqual(g.seats[0]["coins"], 0)

    def test_any_opponent_can_block_foreign_aid(self):
        g = game(policy("foreign_aid"), policy(), policy(block="Duke"))
        rig(g, [["Duke", "Captain"], ["Assassin", "Contessa"], ["Ambassador", "Duke"]])
        g.take_turn(0)
        self.assertEqual(g.seats[0]["coins"], 2)
        self.assertTrue(any(e["type"] == "block" and e["blocker"] == 2 for e in g.history))

    def test_false_steal_block_challenged_steal_proceeds(self):
        def attacker(obs):
            if obs["phase"] == "challenge":
                return {"challenge": True}
            return policy("steal", target=1)(obs)
        g = game(attacker, policy(block="Ambassador"))
        rig(g, [["Captain", "Assassin"], ["Contessa", "Duke"]])
        g.seats[1]["coins"] = 2  # Standard two-player setup for seat 1.
        g.take_turn(0)
        self.assertEqual(g.seats[0]["coins"], 3)
        self.assertEqual(g.seats[1]["coins"], 0)
        self.assertEqual(len(g.seats[1]["hand"]), 1)

    def test_exchange_returns_two_and_keeps_influence(self):
        g = game(policy("exchange", keep=[0, 2]), policy())
        rig(g, [["Ambassador", "Duke"], ["Assassin", "Captain"]])
        g.take_turn(0)
        self.assertEqual(len(g.seats[0]["hand"]), 2)
        self.assertEqual(inventory(g), Counter({role: 3 for role in ROLES}))
        self.assertEqual(len(g.deck), 11)
        self.assertTrue(any(e["type"] == "exchanged" for e in g.history))

    def test_exchange_shuffles_returned_cards_and_only_chooses_kept_cards(self):
        from unittest.mock import patch
        choices = []
        def exchange_bot(obs):
            if obs["phase"] == "exchange":
                choices.append(obs)
                return {"keep": [0, 1]}
            return policy("exchange")(obs)
        g = game(exchange_bot, policy())
        rig(g, [["Ambassador", "Duke"], ["Assassin", "Captain"]])
        with patch.object(g.rng, "shuffle", wraps=g.rng.shuffle) as shuffled:
            g.take_turn(0)
            self.assertEqual(shuffled.call_count, 1)
        self.assertEqual(g.seats[0]["hand"], ["Ambassador", "Duke"])
        self.assertEqual(inventory(g), Counter({role: 3 for role in ROLES}))
        self.assertEqual(len(choices[0]["options"]), 6)
        self.assertTrue(all(list(op.keys()) == ["keep"] for op in choices[0]["options"]))

    def test_two_player_exchange_when_one_influence_keeps_one_of_three(self):
        observations = []
        def exchange_bot(obs):
            if obs["phase"] == "exchange":
                observations.append(obs)
                return obs["options"][0]
            return policy("exchange")(obs)
        g = game(exchange_bot, policy())
        rig(g, [["Ambassador"], ["Assassin", "Captain"]])
        g.take_turn(0)
        self.assertEqual(len(g.seats[0]["hand"]), 1)
        self.assertEqual(len(observations[0]["options"]), 3)
        self.assertEqual(inventory(g), Counter({role: 3 for role in ROLES}))

    def test_elimination_returns_remaining_coins(self):
        g=game(policy("coup",target=1),policy())
        g.seats[0]["coins"] = 7
        g.seats[1]["coins"] = 9
        g.seats[1]["hand"] = [g.seats[1]["hand"][0]]
        g.take_turn(0)
        self.assertFalse(g.alive(1))
        self.assertEqual(g.seats[1]["coins"], 0)

    def test_game_play_and_replay_public(self):
        contestants = [Entrant("starter", starter), Entrant("greedy", greedy),
                       Entrant("aggressive", aggressive), Entrant("random", random_bot)]
        for seed in range(30):
            g = CoupGame(contestants, seed=seed)
            self.assertIn(g.play(), [e.name for e in contestants])
            self.assertEqual(sum(g.alive(p) for p in range(4)), 1)
            self.assertEqual(inventory(g), Counter({role: 3 for role in ROLES}))
            self.assertNotIn("deck", g.replay())
            self.assertTrue(all("hand" not in p for e in g.history for p in e["players"]))

    def test_invalid_move_is_rejected(self):
        g = game(lambda obs: {"action": "I win"}, policy())
        with self.assertRaises(InvalidMove):
            g.take_turn(0)


if __name__ == "__main__":
    unittest.main()

class AdditionalIntegrityTests(unittest.TestCase):
    def test_ten_coin_coup_has_no_alternatives_even_exactly_ten(self):
        g = game(policy(), policy(), policy(), policy())
        g.seats[0]["coins"] = 10
        options = g.action_options(0)
        self.assertEqual({option["action"] for option in options}, {"coup"})
        self.assertEqual(len(options), 3)
        self.assertEqual({option["target"] for option in options}, {1, 2, 3})

    def test_nine_coins_can_choose_other_action(self):
        g = game(policy(), policy())
        g.seats[0]["coins"] = 9
        self.assertIn({"action": "income"}, g.action_options(0))
        self.assertIn({"action": "coup", "target": 1}, g.action_options(0))

    def test_bots_cannot_mutate_authoritative_public_history(self):
        snapshots = []
        def cheater(obs):
            snapshots.append(obs["history"])
            obs["history"][0]["players"][1]["coins"] = 9999
            return obs["options"][0]
        g = game(cheater, policy())
        g.take_turn(0)
        self.assertEqual(g.history[0]["players"][1]["coins"], 2)

    def test_two_player_assassination_target_challenges_true_assassin(self):
        g = game(policy("assassinate", target=1), policy(challenge=True))
        rig(g, [["Assassin", "Duke"], ["Captain", "Contessa"]])
        g.seats[0]["coins"] = 3
        g.take_turn(0)
        self.assertFalse(g.alive(1))
        self.assertEqual(g.seats[0]["coins"], 0)

    def test_bot_template_can_complete_matches(self):
        from bot_template import decide
        contestants = [Entrant("template", decide), Entrant("starter", starter),
                       Entrant("greedy", greedy), Entrant("aggressive", aggressive)]
        for seed in range(5):
            match = CoupGame(contestants, seed=seed)
            self.assertIn(match.play(), [p.name for p in contestants])


class BotObservationIntegrityTests(unittest.TestCase):
    def test_bot_cannot_inject_new_legal_move(self):
        def tamper(obs):
            if obs["phase"] == "action":
                fake = {"action": "mint_100_coins"}
                obs["options"].append(fake)
                return fake
            return obs["options"][0]
        g = game(tamper, policy())
        with self.assertRaises(InvalidMove):
            g.take_turn(0)

    def test_bot_cannot_mutate_exchange_card_pool(self):
        def tamper(obs):
            if obs["phase"] == "exchange":
                obs["context"]["cards"][0] = "FAKE"
                return obs["options"][0]
            return policy("exchange")(obs)
        g=game(tamper,policy())
        rig(g, [["Ambassador", "Duke"], ["Assassin", "Captain"]])
        g.take_turn(0)
        self.assertEqual(inventory(g), Counter({role: 3 for role in ROLES}))
