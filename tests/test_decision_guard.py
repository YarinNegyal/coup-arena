import unittest
from engine import CoupGame, Entrant
from decision_guard import BotWorker

class DecisionGuardTests(unittest.TestCase):
    def test_invalid_action_falls_back_to_income(self):
        def invalid(obs):
            return {'action': 'not-an-action'}
        game = CoupGame([Entrant('broken',invalid),Entrant('valid',lambda obs: obs['options'][0])],seed=3,fallback_on_fault=True)
        game.take_turn(0)
        self.assertEqual(game.seats[0]['coins'],2)  # two-player player 1 starts on one coin
        self.assertEqual(game.fault_counts['broken'],1)
        self.assertTrue(any(e['type']=='bot_fault' for e in game.history))

    def test_mandatory_coup_fallback_does_not_choose_income(self):
        def invalid(obs): return None
        game=CoupGame([Entrant('broken',invalid),Entrant('valid',lambda obs: obs['options'][0])],seed=2,fallback_on_fault=True)
        game.seats[0]['coins']=10
        game.take_turn(0)
        self.assertEqual(game.seats[0]['coins'],3)
        self.assertEqual(game.fault_counts['broken'],1)
        self.assertEqual(next(e for e in game.history if e['type']=='action')['action'],'coup')

    def test_subprocess_valid_response(self):
        worker=BotWorker('bot_template:decide', timeout=1.0)
        try:
            reply=worker({'phase':'action','options':[{'action':'income'}], 'hand':[], 'players':[],'history':[], 'you':0,'context':{}})
            self.assertEqual(reply,{'action':'income'})
        finally:
            worker.close()

if __name__=='__main__': unittest.main()
