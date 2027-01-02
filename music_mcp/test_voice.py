import asyncio, unittest
from unittest.mock import AsyncMock, Mock
from voice import changed, playlist
from bridge import Timing, execute, cache, lookup

def playing(track):
    return dict(active=True,state='playing',current_item={'media_item':{'uri':track}})

class Voice(unittest.IsolatedAsyncioTestCase):
    def test_transition(self):
        a,b=playing('a'),playing('b')
        self.assertFalse(changed(a,a,None))
        self.assertFalse(changed(a,{},None))
        self.assertFalse(changed(a,dict(b,state='paused'),None))
        self.assertFalse(changed(a,dict(b,active=False),None))
        self.assertFalse(changed(a,b,['c']))
        self.assertTrue(changed(a,b,['b']))
        self.assertTrue(changed(a,b,None))

    async def test_cache(self):
        cache.clear()
        c=AsyncMock()
        c.send.return_value={'tracks':[dict(uri='library://track/9',name='Song',artists=[dict(name='Test')])]}
        self.assertTrue(await lookup(c,'Song','Test'))
        self.assertTrue(await lookup(c,'song','test'))
        c.send.assert_awaited_once()
        cache.clear()

    async def test_mood(self):
        c=AsyncMock()
        c.send.return_value={'playlists':[dict(name='Happy Hits',provider='library',item_id='1')]}
        self.assertIsNotNone(await playlist(c,'cheerful',''))
        self.assertIsNone(await playlist(c,'sleep',''))

    async def test_event(self):
        c=AsyncMock()
        conn=c._ensure_connected.return_value
        off=Mock()
        def subscribe(cb):
            asyncio.get_running_loop().call_later(.01,cb,Mock(object_id='p'))
            return off
        conn.subscribe=Mock(side_effect=subscribe)
        c.send.side_effect=[[],[dict(queue_id='p',active=True)]]
        t=Timing('test')
        q=await execute(c,'p','test',{},AsyncMock(side_effect=[False,True]),t)
        self.assertTrue(q['active'])
        self.assertEqual(t.data['events'],1)
        off.assert_called_once()
        conn.send_command.assert_awaited_once()

    async def test_uncertain(self):
        c=AsyncMock()
        conn=c._ensure_connected.return_value
        conn.subscribe=Mock(side_effect=AttributeError)
        conn.send_command.side_effect=TimeoutError
        self.assertIsNone(await execute(c,'p','test',{},AsyncMock(),Timing('test')))
        conn.send_command.assert_awaited_once()
