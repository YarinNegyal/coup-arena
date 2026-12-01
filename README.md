# Coup Arena

Coup Arena is an independent Python simulator for Coup, a card game with hidden information and strategic claims. It is a testbed for comparing decision policies over seeded deals and inspecting their public decisions.

## Run locally

Use Python 3.11. The engine, bots and unit tests use only the standard library. On Windows, substitute `py -3.11` for `python` if needed.

```sh
python -m unittest discover -s tests
python check_bot.py my_first_bot:decide --games 8
python main.py watch --seed 2026
python main.py tournament --games 240 --seed 64123 --results results/baseline.json --highlights 3
```

Open [viewer.html](viewer.html) and load `replays/last_game.json`. For the standings and replay site, serve it locally and open `http://127.0.0.1:8000/`.

```sh
python -m http.server 8000 --bind 127.0.0.1 --directory website
```

## Architecture

- [Engine](engine.py) resolves actions, challenges and blocks for two to six players. A policy sees its own hand, public history and the legal options for its current decision. It returns one option with `decide(obs)`.
- [Tournament runner](main.py) cycles through entrant combinations and rotates seats. The [worker guard](decision_guard.py) imposes a 0.5-second decision deadline by default. The engine records faults and applies legal fallbacks. Run trusted Python bots only.
- The [static site](website/) imports standings JSON and renders public event logs. [Local export](publish_results.py) prepares site files from a tournament saved on your machine.

## Included policies

| Entry point | Decision rule |
| --- | --- |
| `starter_bot:decide` | Fixed action priorities, truthful blocks, and challenges only when all copies of the claimed role are accounted for |
| `bots:greedy` | Prefers coup and coin-gaining actions. Uses Starter for reactions and fallback decisions. |
| `bots:aggressive` | Targets low-influence opponents, favours attacks, and can bluff blocks. Its attack rules count prior blocks. |
| `bots:random_bot` | Selects a legal option using a deterministic hash of the observation |
| `my_first_bot:decide` | The Banker. Prefers coup, truthful Tax and Income. |
| `bot_template:decide` | Truthful Tax or Income, truthful blocks, and legal defaults |

The website serves the same template and shows a short API example. Tests use scripted policies to exercise rule branches. The release excludes competitive submissions, advanced opponent models and rollout policies.

## Baseline experiment

The four default reference bots played 240 four-player games at seed 64123. Each bot played 60 games in each seat. Win rate is wins divided by appearances, with draws in the denominator. [Recorded standings](website/results/public_tournament.json)

| Policy | Wins / games | Win rate |
| --- | ---: | ---: |
| Starter | 115 / 240 | 47.92% |
| Greedy | 63 / 240 | 26.25% |
| Aggressive | 55 / 240 | 22.92% |
| Random | 7 / 240 | 2.92% |

The run recorded zero draws and zero faults. These estimates describe one opponent field. Shared game outcomes make policy win counts dependent, and worker deadlines can affect reproducibility on a loaded machine. The included standings and replays use only these public baselines.

## Credits and optional browser tests

Coup was designed by Rikki Tahta. The game reference links to the publisher. [Indie Boards and Cards](https://indieboardsandcards.com/our-games/coup/)

The optional browser checks use Microsoft Edge and the pinned [Playwright dependency](requirements-browser.txt).

```sh
python -m pip install -r requirements-browser.txt
python tests/browser_checks.py
```
