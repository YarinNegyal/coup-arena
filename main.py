"""Command-line interface: watch, replay, or tournament.

Examples:
  python main.py watch
  python main.py tournament --games 1000
  python main.py tournament --games 1000 --bots starter_bot:decide bots:greedy bots:aggressive bots:random_bot
  python main.py replay replays/last_game.json --delay 0.2
"""
import argparse
from collections import defaultdict
from itertools import combinations
import heapq
import importlib
import json
from pathlib import Path
import random
import time

from engine import CoupGame, Entrant, GameTooLong, InvalidMove


DEFAULT_BOTS = ["starter_bot:decide", "bots:greedy", "bots:aggressive", "bots:random_bot"]


def load_bots(specs: list[str], decision_timeout: float | None = None) -> list[Entrant]:
    result = []
    for spec in specs:
        if ":" not in spec:
            raise ValueError(f"Bot {spec!r} should be formatted module:function")
        module, function = spec.split(":", 1)
        imported = importlib.import_module(module)
        display_name = getattr(imported, "BOT_NAME", spec)
        if not isinstance(display_name, str) or not display_name.strip():
            display_name = spec
        display_name = display_name.strip()
        if decision_timeout is None:
            decide = getattr(imported, function)
            if not callable(decide):
                raise ValueError(f"{spec} is not callable")
        else:
            from decision_guard import BotWorker
            decide = BotWorker(spec, decision_timeout)
        result.append(Entrant(display_name, decide))
    if len(set(e.name for e in result)) != len(result):
        raise ValueError("Each competitor needs a unique BOT_NAME (or unique module:function spec).")
    return result


def description(event: dict) -> str:
    players = event["players"]
    def name(p):
        return players[p]["name"] if p is not None else "nobody"
    kind = event["type"]
    if kind == "action":
        target = f" targeting {name(event['target'])}" if event["target"] is not None else ""
        return f"{name(event['player'])}: {event['action']}{target}"
    if kind == "challenge":
        success = "CAUGHT A BLUFF" if not event["truthful"] else "was wrong"
        return f"{name(event['challenger'])} challenges {name(event['claimant'])}'s {event['claim']} — {success}!"
    if kind == "block":
        return f"{name(event['blocker'])} blocks {event['action']} claiming {event['role']}"
    if kind == "lost_influence":
        return f"{name(event['player'])} reveals {event['role']} ({event['reason']})"
    if kind == "paid":
        return f"{name(event['player'])} pays {event['coins']} coins"
    if kind == "eliminated":
        return f"{name(event['player'])} is ELIMINATED"
    if kind == "exchanged":
        return f"{name(event['player'])} exchanges cards (secretly)"
    if kind == "action_cancelled":
        return f"{event['action']} cancelled: {event['reason']}"
    if kind == "block_failed":
        return f"Block by {name(event['blocker'])} failed"
    if kind == "winner":
        return f"WINNER: {event['name']}"
    if kind == "start":
        return "Game begins"
    return f"{event['action']} resolved" if kind == "resolved" else kind


def show_replay(record: dict, delay: float = 0):
    for event in record["events"]:
        print(f"T{event['turn']:03} | {description(event)}")
        if delay > 0:
            time.sleep(delay)
    print(f"\nWinner: {record['winner']} ({record['turns']} turns)")


def tournament(entrants: list[Entrant], games: int, players_per_game: int, seed: int,
               results_path: str = "results/latest_tournament.json",
               highlights: int = 3, fallback_on_fault: bool = True,
               decision_timeout: float | None = None) -> dict:
    if not players_per_game <= len(entrants):
        raise ValueError("Not enough bots for the requested game size")
    if not 2 <= players_per_game <= 6:
        raise ValueError("Each game must have 2–6 players")
    if games < 1 or highlights < 0:
        raise ValueError("--games must be positive and --highlights nonnegative")
    rng = random.Random(seed)
    stats = defaultdict(lambda: {"played": 0, "wins": 0, "draws": 0, "faults": 0})
    for entrant in entrants:
        stats[entrant.name]  # show all competitors

    # A shuffled cycle through combinations avoids random matchmaking skew.
    matchups = list(combinations(range(len(entrants)), players_per_game))
    matches = []
    matchup_appearances = defaultdict(int)
    matchup_base_orders = {}
    drawn_games = 0
    featured = []
    for g in range(games):
        if not matches:
            matches = matchups.copy()
            rng.shuffle(matches)
        matchup = matches.pop()
        appearance = matchup_appearances[matchup]
        if appearance % players_per_game == 0:
            # Fresh random clockwise order per k-game cycle.
            base = list(matchup)
            rng.shuffle(base)
            matchup_base_orders[matchup] = base
        base = matchup_base_orders[matchup]
        offset = appearance % players_per_game
        seat_indices = base[offset:] + base[:offset]
        seats = [entrants[i] for i in seat_indices]
        matchup_appearances[matchup] += 1
        game = CoupGame(seats, seed=rng.randrange(2**63), fallback_on_fault=fallback_on_fault)
        for seat_id, e in enumerate(seats):
            stats[e.name]["played"] += 1
            stats[e.name].setdefault("seat_counts", [0] * players_per_game)[seat_id] += 1
        try:
            winner = game.play()
            stats[winner]["wins"] += 1
        except GameTooLong:
            drawn_games += 1
            for e in seats:
                stats[e.name]["draws"] += 1
        except InvalidMove as exc:
            raise SystemExit(f"Game {g + 1} aborted: {exc}") from exc
        for name, count in game.fault_counts.items():
            stats[name]["faults"] += count
        if highlights:
            score = sum(6 if event["type"] == "challenge" else
                        3 if event["type"] == "block" else
                        2 if event["type"] == "eliminated" else 0
                        for event in game.history)
            item = (score, g, game.replay())
            if len(featured) < highlights:
                heapq.heappush(featured, item)
            elif item[:2] > featured[0][:2]:
                heapq.heapreplace(featured, item)

    print(f"\nCOUP ARENA | {games:,} matches | {players_per_game} players per game | seed {seed}")
    print(f"{'BOT':<25} {'PLAYED':>7} {'WINS':>7} {'WIN %':>8} {'FAULTS':>7}")
    print("-" * 60)
    for name, s in sorted(stats.items(), key=lambda pair: (-pair[1]["wins"] / max(pair[1]["played"], 1), pair[0])):
        win_rate = 100 * s["wins"] / max(s["played"], 1)
        print(f"{name:<25} {s['played']:>7} {s['wins']:>7} {win_rate:>7.1f}% {s['faults']:>7}")
    print(f"Drawn games (turn cap): {drawn_games}")
    leaderboard = sorted((
        {"name": name, "played": s["played"], "wins": s["wins"],
         "draws": s["draws"], "faults": s["faults"], "seat_counts": s["seat_counts"],
         "win_rate": round(s["wins"] / max(1, s["played"]), 6)}
        for name, s in stats.items()
    ), key=lambda row: (-row["win_rate"], row["name"]))
    base = Path(results_path)
    base.parent.mkdir(parents=True, exist_ok=True)
    highlight_dir = Path("replays/highlights")
    highlight_dir.mkdir(parents=True, exist_ok=True)
    chosen = []
    for number, (score, game_number, replay) in enumerate(
            sorted(featured, key=lambda x: (-x[0], x[1])), start=1):
        filename = f"highlight_{number:02}.json"
        location = highlight_dir / filename
        location.write_text(json.dumps(replay, indent=2), encoding="utf-8")
        chosen.append({"game": game_number + 1, "score": score,
                       "winner": replay["winner"], "turns": replay["turns"],
                       "file": str(location).replace("\\", "/")})
    report = {"format": "coup-arena-tournament-v1", "games": games,
              "players_per_game": players_per_game, "seed": seed,
              "seating": "balanced-cycle-v1", "decision_timeout_s": decision_timeout,
              "drawn_games": drawn_games, "standings": leaderboard,
              "highlights": chosen}
    base.write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(f"Saved leaderboard: {base.resolve()}")
    if chosen:
        print(f"Saved {len(chosen)} dramatic match replays: {highlight_dir.resolve()}")
    return report


def main():
    parser = argparse.ArgumentParser(description="Coup Arena")
    parser.add_argument("mode", choices=["watch", "replay", "tournament"], nargs="?", default="watch")
    parser.add_argument("replay_file", nargs="?", default="replays/last_game.json")
    parser.add_argument("--bots", nargs="+", default=DEFAULT_BOTS,
                        help="module:function for each competing bot")
    parser.add_argument("--games", type=int, default=1000)
    parser.add_argument("--players-per-game", type=int, default=4)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--delay", type=float, default=0.0)
    parser.add_argument("--decision-timeout", type=float, default=0.5,
                        help="Wall-clock seconds per decision (default 0.5; enforced via worker process)")
    parser.add_argument("--results", default="results/latest_tournament.json",
                        help="Path to save a JSON leaderboard")
    parser.add_argument("--highlights", type=int, default=3,
                        help="Save up to N high-drama games as replay JSON")
    args = parser.parse_args()
    if args.mode == "replay":
        with open(args.replay_file, encoding="utf-8") as f:
            show_replay(json.load(f), args.delay)
        return
    if args.decision_timeout <= 0:
        parser.error("--decision-timeout must be greater than zero")
    entrants = load_bots(args.bots, decision_timeout=args.decision_timeout)
    try:
        if args.mode == "tournament":
            tournament(entrants, args.games, args.players_per_game, args.seed,
                       results_path=args.results, highlights=args.highlights,
                       decision_timeout=args.decision_timeout)
        else:
            game = CoupGame(entrants, seed=args.seed, fallback_on_fault=True)
            game.play()
            path = Path("replays/last_game.json")
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(json.dumps(game.replay(), indent=2), encoding="utf-8")
            show_replay(game.replay(), args.delay)
            print(f"\nSaved replay: {path.resolve()}")
            print("Open viewer.html in your browser to watch it on a visual board.")
    finally:
        for entrant in entrants:
            close = getattr(entrant.decide, 'close', None)
            if close:
                close()


if __name__ == "__main__":
    main()
