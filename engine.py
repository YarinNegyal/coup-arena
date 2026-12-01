"""Coup Arena: headless engine for base-game Coup (not Reformation/Inquisitor).

Security note: bot functions run in this Python process. This is for trusted
local bots; third-party submissions will require isolated subprocesses.
"""
from __future__ import annotations

from dataclasses import dataclass
from copy import deepcopy
from itertools import combinations
import random
from typing import Callable


ROLES = ("Duke", "Assassin", "Captain", "Ambassador", "Contessa")
CLAIMS = {"tax": "Duke", "assassinate": "Assassin", "steal": "Captain", "exchange": "Ambassador"}
TARGETED = ("coup", "assassinate", "steal")


class InvalidMove(ValueError):
    pass


class GameTooLong(RuntimeError):
    pass


@dataclass(frozen=True)
class Entrant:
    name: str
    decide: Callable[[dict], dict]


class CoupGame:
    def __init__(self, entrants: list[Entrant], seed: int = 0, max_turns: int = 1000,
                 fallback_on_fault: bool = False):
        if not 2 <= len(entrants) <= 6:
            raise ValueError("Coup supports 2 to 6 seats per game")
        if len({e.name for e in entrants}) != len(entrants):
            raise ValueError("Entrant names must be unique within a game")
        self.rng = random.Random(seed)
        self.entrants = entrants
        self.max_turns = max_turns
        self.fallback_on_fault = fallback_on_fault
        self.fault_counts = {e.name: 0 for e in entrants}
        self.deck = [role for role in ROLES for _ in range(3)]
        self.rng.shuffle(self.deck)
        self.seats = [
            {"name": e.name, "hand": [self.deck.pop(), self.deck.pop()],
             "coins": 2, "revealed": []}
            for e in entrants
        ]
        # Published base-game two-player setup: first player starts with
        # one coin, second with two. Every other table size starts on two.
        if len(entrants) == 2:
            self.seats[0]["coins"] = 1
        self.history: list[dict] = []
        self.turns = 0
        self.winner: str | None = None
        self.record("start", message="Game begins")

    def alive(self, p: int) -> bool:
        return bool(self.seats[p]["hand"])

    def other_alive(self, p: int) -> list[int]:
        return [i for i in range(len(self.seats)) if i != p and self.alive(i)]

    def clockwise_after(self, p: int) -> list[int]:
        n = len(self.seats)
        return [(p + distance) % n for distance in range(1, n)]

    def public_players(self) -> list[dict]:
        return [
            {"id": i, "name": s["name"], "coins": s["coins"],
             "influence": len(s["hand"]), "revealed": list(s["revealed"]),
             "alive": bool(s["hand"])}
            for i, s in enumerate(self.seats)
        ]

    def record(self, kind: str, **data) -> None:
        # Intentionally never serialize unexposed hands or the deck.
        self.history.append({"type": kind, "turn": self.turns,
                             **data, "players": self.public_players()})

    @staticmethod
    def safe_fallback(phase: str, options: list[dict]) -> dict:
        """A legal deterministic fallback for EVERY decision type, not just turns."""
        if phase == "action":
            return next((o for o in options if o.get("action") == "income"), options[0])
        if phase == "challenge":
            return next(o for o in options if o.get("challenge") is False)
        if phase == "block":
            return next(o for o in options if o.get("block", "missing") is None)
        return options[0]  # exchange retains first cards; influence reveals first card

    def ask(self, p: int, phase: str, options: list[dict], **context) -> dict:
        if not options:
            raise AssertionError(f"No options for player {p} in {phase}")
        obs = {
            "phase": phase, "you": p,
            "hand": list(self.seats[p]["hand"]),
            "players": self.public_players(),
            "history": deepcopy(self.history),
            "context": deepcopy(context),
            "options": deepcopy(options),
        }
        try:
            choice = self.entrants[p].decide(obs)
            if not isinstance(choice, dict) or choice not in options:
                raise InvalidMove(f"Illegal response during {phase}: {str(choice)[:120]}")
            return choice
        except Exception as exc:
            if not self.fallback_on_fault:
                raise InvalidMove(
                    f"Bot {self.seats[p]['name']} failed during {phase}: {exc}"
                ) from exc
            fallback = self.safe_fallback(phase, options)
            reason = 'timeout' if isinstance(exc, TimeoutError) else ('invalid' if isinstance(exc, InvalidMove) else 'error')
            self.fault_counts[self.seats[p]['name']] += 1
            self.record('bot_fault', player=p, phase=phase, reason=reason,
                        fallback=deepcopy(fallback))
            return fallback

    def lose_influence(self, p: int, reason: str) -> None:
        if not self.alive(p):
            return
        choices = [{"lose_index": i} for i in range(len(self.seats[p]["hand"]))]
        choice = self.ask(p, "lose_influence", choices, reason=reason)
        role = self.seats[p]["hand"].pop(choice["lose_index"])
        self.seats[p]["revealed"].append(role)
        self.record("lost_influence", player=p, role=role, reason=reason)
        if not self.alive(p):
            # Eliminated players return remaining coins to the Treasury.
            self.seats[p]["coins"] = 0
            self.record("eliminated", player=p)

    def first_challenger(self, claimant: int, claim: str, context: dict) -> int | None:
        for p in self.clockwise_after(claimant):
            if self.alive(p):
                response = self.ask(p, "challenge", [{"challenge": False}, {"challenge": True}],
                                    claimant=claimant, claim=claim, **context)
                if response["challenge"]:
                    return p
        return None

    def defend_claim(self, claimant: int, role: str, context: dict) -> bool:
        """True when an action/block survived any challenge."""
        challenger = self.first_challenger(claimant, role, context)
        if challenger is None:
            return True
        truth = role in self.seats[claimant]["hand"]
        self.record("challenge", challenger=challenger, claimant=claimant,
                    claim=role, truthful=truth)
        if truth:
            # The proven role leaves the hand, goes into deck, then a fresh
            # random card comes back. No one else learns the new card.
            hand = self.seats[claimant]["hand"]
            hand.remove(role)
            self.deck.append(role)
            self.rng.shuffle(self.deck)
            hand.append(self.deck.pop())
            self.lose_influence(challenger, reason="failed_challenge")
            return True
        self.lose_influence(claimant, reason="caught_bluffing")
        return False

    def action_options(self, p: int) -> list[dict]:
        coins = self.seats[p]["coins"]
        targets = self.other_alive(p)
        if coins >= 10:
            return [{"action": "coup", "target": t} for t in targets]
        options = [{"action": "income"}, {"action": "foreign_aid"},
                   {"action": "tax"}, {"action": "exchange"}]
        options += [{"action": "steal", "target": t} for t in targets]
        if coins >= 3:
            options += [{"action": "assassinate", "target": t} for t in targets]
        if coins >= 7:
            options += [{"action": "coup", "target": t} for t in targets]
        return options

    def first_blocker(self, actor: int, action: str, target: int | None) -> tuple[int, str] | None:
        if action == "foreign_aid":
            candidates = self.clockwise_after(actor)
            roles = ["Duke"]
        elif action == "assassinate" and target is not None:
            candidates = [target]
            roles = ["Contessa"]
        elif action == "steal" and target is not None:
            candidates = [target]
            roles = ["Captain", "Ambassador"]
        else:
            return None
        for p in candidates:
            if not self.alive(p):
                continue
            options = [{"block": None}] + [{"block": role} for role in roles]
            response = self.ask(p, "block", options, actor=actor, action=action, target=target)
            if response["block"] is not None:
                return p, response["block"]
        return None

    def exchange(self, actor: int) -> None:
        current = len(self.seats[actor]["hand"])
        drawn = [self.deck.pop(), self.deck.pop()]
        pool = self.seats[actor]["hand"] + drawn
        # Published rule: choose the cards you retain, return the rest to
        # the Court deck, and SHUFFLE. There is no meaningful return order.
        options = [{"keep": list(kept)}
                   for kept in combinations(range(len(pool)), current)]
        # 'pool' is private and only disclosed to the exchanging player.
        decision = self.ask(actor, "exchange", options, cards=pool)
        kept = set(decision["keep"])
        self.seats[actor]["hand"] = [pool[i] for i in decision["keep"]]
        self.deck.extend(pool[i] for i in range(len(pool)) if i not in kept)
        self.rng.shuffle(self.deck)
        self.record("exchanged", player=actor)

    def take_turn(self, actor: int) -> None:
        if not self.alive(actor):
            return
        self.turns += 1
        move = self.ask(actor, "action", self.action_options(actor))
        action = move["action"]
        target = move.get("target")
        self.record("action", player=actor, action=action, target=target)

        if action in CLAIMS:
            if not self.defend_claim(actor, CLAIMS[action],
                                     {"kind": "action", "actor": actor,
                                      "action": action, "target": target}):
                self.record("action_cancelled", player=actor, action=action,
                            reason="successful_challenge")
                return

        # On a failed action challenge, assassination cost is not paid.
        # On a successfully BLOCKED assassination, its cost IS paid.
        if action == "assassinate":
            self.seats[actor]["coins"] -= 3
            self.record("paid", player=actor, coins=3, action=action)
        elif action == "coup":
            self.seats[actor]["coins"] -= 7
            self.record("paid", player=actor, coins=7, action=action)

        block = self.first_blocker(actor, action, target)
        if block is not None:
            blocker, claimed_role = block
            self.record("block", blocker=blocker, actor=actor,
                        action=action, role=claimed_role, target=target)
            if self.defend_claim(blocker, claimed_role,
                                 {"kind": "block", "actor": actor,
                                  "action": action, "target": target}):
                self.record("action_cancelled", player=actor, action=action,
                            reason="blocked")
                return
            self.record("block_failed", blocker=blocker, action=action)

        # Target may have been eliminated by a failed challenge; no further
        # influence/coins can be taken from an eliminated player.
        if action == "income":
            self.seats[actor]["coins"] += 1
        elif action == "foreign_aid":
            self.seats[actor]["coins"] += 2
        elif action == "tax":
            self.seats[actor]["coins"] += 3
        elif action == "exchange":
            self.exchange(actor)
        elif action == "steal" and target is not None and self.alive(target):
            amount = min(2, self.seats[target]["coins"])
            self.seats[target]["coins"] -= amount
            self.seats[actor]["coins"] += amount
        elif action in ("coup", "assassinate") and target is not None:
            self.lose_influence(target, reason=action)
        self.record("resolved", player=actor, action=action, target=target)

    def play(self) -> str:
        # First seat moves first. Seat order is shuffled externally per match.
        current = 0
        while sum(self.alive(p) for p in range(len(self.seats))) > 1:
            if self.turns >= self.max_turns:
                raise GameTooLong(f"No winner in {self.max_turns} turns")
            if self.alive(current):
                self.take_turn(current)
            current = (current + 1) % len(self.seats)
        winner_id = next(p for p in range(len(self.seats)) if self.alive(p))
        self.winner = self.seats[winner_id]["name"]
        self.record("winner", player=winner_id, name=self.winner)
        return self.winner

    def replay(self) -> dict:
        """Public record for a spectator/replay website (no hidden cards)."""
        return {"format": "coup-arena-replay-v1", "players": [e.name for e in self.entrants],
                "winner": self.winner, "turns": self.turns, "events": self.history}
