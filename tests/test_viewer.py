"""Release smoke tests for viewer contracts that previously caused blank pages."""
import json
import re
import unittest
from pathlib import Path
from types import ModuleType
from unittest.mock import patch
import sys

ROOT = Path(__file__).resolve().parents[1]


class ViewerReleaseTests(unittest.TestCase):
    def test_viewer_declares_every_dynamic_reveal_target(self):
        viewer = (ROOT / 'viewer.html').read_text(encoding='utf-8')
        self.assertIn('id="revealBanner"', viewer)
        self.assertIn("$('revealBanner')", viewer)
        self.assertIn('PERMANENTLY REVEALED', viewer)
        self.assertIn('CLAIM VERIFIED · THEN SHUFFLED BACK', viewer)

    def test_public_and_local_viewer_are_identical(self):
        site_viewer = ROOT / 'website' / 'viewer.html'
        if not site_viewer.exists():
            self.skipTest('Website is not shipped in the compact friend kit')
        self.assertEqual((ROOT / 'viewer.html').read_bytes(), site_viewer.read_bytes())

    def test_replay_demo_and_published_highlight_format(self):
        html = (ROOT / 'viewer.html').read_text(encoding='utf-8')
        found = re.search(r'<script id="demo" type="application/json">(.*?)</script>', html, re.S)
        self.assertIsNotNone(found)
        record = json.loads(found.group(1))
        self.assertTrue(record['events'])
        self.assertTrue(all('players' in event for event in record['events']))
        self.assertIn("new URLSearchParams(location.search)", html)
        self.assertIn("fetch(replayPath)", html)

    def test_display_name_does_not_change_module_function_spec(self):
        from main import load_bots
        module = ModuleType('example_named_bot')
        module.BOT_NAME = 'The Shadow'
        module.decide = lambda obs: obs['options'][0]
        with patch.dict(sys.modules, {'example_named_bot': module}):
            loaded = load_bots(['example_named_bot:decide'])
        self.assertEqual(loaded[0].name, 'The Shadow')
        self.assertTrue(callable(loaded[0].decide))


if __name__ == '__main__':
    unittest.main()
