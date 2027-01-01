"""Voice-aware selection for the existing MCP play tool. No playback side effects."""
import json
import re
import unicodedata
from pathlib import Path
from .search import MediaItem, filter_by_providers, filter_by_source, pick_best, search_and_pick


def target_name(request, default, players):
    if not request:
        return default
    key = request.strip().casefold()
    if any(key in (p.name.casefold(), p.player_id.casefold()) for p in players):
        return request
    try:
        aliases = json.loads(Path('/data/options.json').read_text()).get('default_player_aliases') or ''
    except FileNotFoundError:
        return request
    if default and key and key in {a.strip().casefold() for a in aliases.split(',')}:
        return default
    return request


def norm(value):
    return ''.join(c for c in unicodedata.normalize('NFKD', value.casefold()) if c.isalnum())


def matches(row, query):
    title = norm(row.get('name') or '')
    if not title:
        return False
    if query == title:
        return True
    for credit in row.get('artists') or []:
        if isinstance(credit, dict):
            artist = norm(credit.get('name') or '')
            if artist and query in (title + artist, artist + title, title + 'by' + artist):
                return True
    return False


async def resolve_media(client, query, media_types, source=None, providers=None):
    if media_types != ['track']:
        return await search_and_pick(client, query, media_types=media_types, source=source, providers=providers)
    key = norm(query)
    if not key:
        return None, []
    def eligible(rows, kind):
        items = [MediaItem.from_raw(r, kind) for r in rows if r.get('uri') and r.get('available') is not False]
        return filter_by_source(filter_by_providers(items, providers), source)
    # Search without the spoken separator, retaining literal titles containing 'by'.
    simplified = re.sub(r'\s+by\s+', ' ', query, flags=re.I)
    for text in dict.fromkeys((simplified, query)):
        raw = await client.send('music/search', search_query=text, media_types=['track'], providers=providers, limit=25) or {}
        tracks = eligible([r for r in raw.get('tracks') or [] if matches(r, key)], 'track')
        if tracks:
            return pick_best(tracks), tracks
    # A track hint from a voice agent is not proof the request is a title.
    raw = await client.send('music/search', search_query=query, media_types=['artist'], providers=providers, limit=15) or {}
    artists = eligible([r for r in raw.get('artists') or [] if norm(r.get('name') or '') == key], 'artist')
    return pick_best(artists), artists
