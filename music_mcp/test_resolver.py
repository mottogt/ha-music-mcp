import unittest
from unittest.mock import AsyncMock, patch
from music_assistant_mcp.tools import playback
from music_assistant_mcp.resolver import resolve_media, target_name
from music_assistant_mcp.search import filter_by_source, MediaItem

class ResolverTests(unittest.IsolatedAsyncioTestCase):
    async def test_artist_recovery(self):
        self.assertIs(playback.search_and_pick, resolve_media)
        client = AsyncMock()
        client.send.side_effect = [{'tracks': [{'name':'Other','uri':'other'}]}, {'artists':[{'name':'Example Band','uri':'example','provider':'demo--A'}]}]
        hit, candidates = await resolve_media(client, 'Example Band', ['track'], 'demo--A', ['demo--A'])
        self.assertEqual(hit.media_type, 'artist')
        self.assertEqual(candidates, [hit])
        self.assertEqual(filter_by_source(candidates, 'demo--B'), [])

    async def test_title_credit(self):
        client = AsyncMock()
        client.send.return_value = {'tracks':[{'name':'Sample','artists':[{'name':'Example Band'}],'uri':'demo://track/1'}]}
        for text in ['Sample by Example Band','Example Band Sample','Sample Example Band']:
            hit, _ = await resolve_media(client, text, ['track'])
            self.assertEqual(hit.name, 'Sample')
        self.assertEqual(await resolve_media(client, 'Sample by Someone Else', ['track']), (None, []))

    def test_alias(self):
        with patch('pathlib.Path.read_text', return_value='{"default_player_aliases":"Room, Room Speaker"}'):
            self.assertEqual(target_name('room speaker','abc',[]),'abc')
            self.assertEqual(target_name('other','abc',[]),'other')
