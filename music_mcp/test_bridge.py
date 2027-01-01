import unittest
from unittest.mock import AsyncMock, patch
from types import SimpleNamespace
import bridge


class Match(unittest.IsolatedAsyncioTestCase):
    hit = dict(name='Example', artists=[{'name':'Bånd'}], uri='library://track/1')

    def test_artist_and_version(self):
        bad = [dict(self.hit, artists=[{'name':'Another'}]), dict(self.hit, version='Karaoke'), dict(self.hit, name='Example (Live)'), dict(self.hit, available=False), dict(self.hit, artists=[])]
        self.assertIsNone(bridge.choose(bad,'Example','Band'))
        self.assertEqual(bridge.choose(bad+[self.hit],'Example','Band'),self.hit)

    async def test_no_match(self):
        c = AsyncMock()
        c.send.return_value = {'tracks':[]}
        with patch.object(bridge,'get_client',return_value=c):
            self.assertEqual((await bridge.submit('Example','Nobody','replace'))['status'],'no_exact_match')
        c._ensure_connected.assert_not_awaited()

    async def test_next(self):
        c = AsyncMock()
        c.send.side_effect = [{'tracks':[self.hit]},[{'queue_id':'p','next_item':{'media_item':self.hit}}]]
        with patch.object(bridge,'get_client',return_value=c), patch.object(bridge,'resolve_player',return_value=SimpleNamespace(player_id='p')):
            result = await bridge.submit('Example','Band','next')
        self.assertTrue(result['verified'])
        c._ensure_connected.return_value.send_command.assert_awaited_once_with('player_queues/play_media',queue_id='p',media=self.hit['uri'],option='next')
