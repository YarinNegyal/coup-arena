"""Custom submitted bot names are displayed and validated consistently."""
import unittest
from types import SimpleNamespace
from unittest.mock import patch
from main import load_bots

class BotNameTests(unittest.TestCase):
    def test_display_name_loaded_from_bot_module(self):
        entrants=load_bots(['my_first_bot:decide','starter_bot:decide'])
        self.assertEqual([b.name for b in entrants], ['The Banker','Starter Bot'])

    def test_duplicate_display_names_rejected(self):
        module=SimpleNamespace(BOT_NAME='Same Name',decide=lambda obs: obs['options'][0])
        with patch('main.importlib.import_module', return_value=module):
            with self.assertRaisesRegex(ValueError,'unique BOT_NAME'):
                load_bots(['one:decide','two:decide'])

if __name__=='__main__':
    unittest.main()
