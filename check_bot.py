"""Check a bot's interface and play it against three example opponents.

Usage:
  python check_bot.py my_bot:decide
  python check_bot.py my_bot:decide --games 200
"""
import argparse
import random

from bots import greedy, aggressive, random_bot
from engine import CoupGame, Entrant, GameTooLong, InvalidMove
from main import load_bots


def main():
    parser = argparse.ArgumentParser(description="Coup Arena bot smoke test")
    parser.add_argument("bot", help="module:function, for example my_bot:decide")
    parser.add_argument("--games", type=int, default=100)
    parser.add_argument("--seed", type=int, default=987)
    parser.add_argument("--decision-timeout", type=float, default=0.5)
    args = parser.parse_args()
    if args.games < 1:
        parser.error("--games must be positive")
    if args.decision_timeout <= 0:
        parser.error("--decision-timeout must be positive")
    bot = load_bots([args.bot], decision_timeout=args.decision_timeout)[0]
    opponents = [Entrant("Greedy", greedy), Entrant("Aggressive", aggressive),
                 Entrant("Random", random_bot)]
    rng = random.Random(args.seed)
    wins = 0
    draws = 0
    try:
        for i in range(args.games):
            players = [bot, *opponents]
            rng.shuffle(players)
            match = CoupGame(players, seed=rng.randrange(2**63))
            try:
                wins += match.play() == bot.name
            except GameTooLong:
                draws += 1
            except InvalidMove as exc:
                raise SystemExit(f"FAILED in test game #{i+1}:\n{exc}") from exc
    finally:
        bot.decide.close()
    print(f"VALIDATED: {args.games} games without an invalid bot response")
    print(f"Your bot: {bot.name}")
    print(f"Win rate: {wins}/{args.games} = {wins/args.games:.1%}")
    print(f"Drawn games: {draws}")
    print("This checks behaviour and timeouts, not sandbox security or strategy strength.")


if __name__ == "__main__":
    main()
