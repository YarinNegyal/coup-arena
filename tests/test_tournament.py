"""Smoke tests for tournament export and publishing the site."""
import json
from pathlib import Path
import tempfile
import unittest

from engine import Entrant
from bots import aggressive, greedy, random_bot
from starter_bot import decide as starter
from main import tournament
from publish_results import publish


class TournamentExportTests(unittest.TestCase):
    def test_export_standings_and_public_replays(self):
        entrants = [Entrant('Starter', starter), Entrant('Greedy', greedy),
                    Entrant('Aggressive', aggressive), Entrant('Random', random_bot)]
        with tempfile.TemporaryDirectory() as td:
            from os import getcwd, chdir
            old = getcwd()
            try:
                chdir(td)
                report = tournament(entrants, games=20, players_per_game=4, seed=18,
                                    results_path='results/test.json', highlights=2)
                saved = json.loads(Path('results/test.json').read_text())
                self.assertEqual(saved, report)
                self.assertEqual(sum(r['played'] for r in saved['standings']), 80)
                self.assertEqual(sum(r['wins'] for r in saved['standings'])+saved['drawn_games'], 20)
                self.assertEqual(len(saved['highlights']), 2)
                for h in saved['highlights']:
                    replay = json.loads(Path(h['file']).read_text())
                    self.assertEqual(replay['format'], 'coup-arena-replay-v1')
                    self.assertNotIn('deck', json.dumps(replay))
                    self.assertTrue(all('hand' not in p for e in replay['events']
                                        for p in e['players']))
                published = publish(Path('results/test.json'), Path('www'), 'Test Championship')
                self.assertEqual(published['label'], 'Test Championship')
                self.assertTrue(Path('www/results/public_tournament.json').is_file())
                self.assertTrue(Path('www/replays/published_highlight_01.json').is_file())
            finally:
                chdir(old)

    def test_full_table_balances_each_seat_exactly(self):
        entrants = [Entrant('Starter', starter), Entrant('Greedy', greedy),
                    Entrant('Aggressive', aggressive), Entrant('Random', random_bot)]
        with tempfile.TemporaryDirectory() as td:
            report = tournament(entrants, games=40, players_per_game=4, seed=42,
                                results_path=str(Path(td)/'balanced.json'), highlights=0)
            self.assertEqual(report['seating'], 'balanced-cycle-v1')
            self.assertTrue(all(row['seat_counts'] == [10, 10, 10, 10]
                                for row in report['standings']))

    def test_tournament_more_than_six_bots(self):
        entrants = [Entrant(f"Bot {i}", random_bot) for i in range(8)]
        with tempfile.TemporaryDirectory() as td:
            path = str(Path(td)/'many.json')
            report = tournament(entrants,games=8,players_per_game=4,seed=2,
                                results_path=path,highlights=0)
            self.assertEqual(len(report['standings']), 8)
            self.assertEqual(sum(r['played'] for r in report['standings']), 32)
            self.assertTrue(Path(path).is_file())
