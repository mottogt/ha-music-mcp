import unittest
from voice import changed

def playing(track):
    return dict(active=True, state='playing',current_item={'media_item':{'uri':track}})

class Voice(unittest.TestCase):
    def test_transition(self):
        a,b = playing('a'),playing('b')
        self.assertFalse(changed(a,a,None))
        self.assertFalse(changed(a,{},None))
        self.assertFalse(changed(a,dict(b,state='paused'),None))
        self.assertFalse(changed(a,dict(b,active=False),None))
        self.assertFalse(changed(a,b,['c']))
        self.assertTrue(changed(a,b,['b']))
        self.assertTrue(changed(a,b,None))
