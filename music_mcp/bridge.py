#!/app/.venv/bin/python
"""Additional tools on the pinned upstream server. No separate credentials."""
import asyncio
import re
import unicodedata
from typing import Literal
from music_assistant_mcp import server
from music_assistant_mcp.config import settings
from music_assistant_mcp.ma_client import get_client
from music_assistant_mcp.players import resolve_player


def norm(s):
    return ''.join(c for c in unicodedata.normalize('NFKD', s.casefold()) if c.isalnum())


def choose(rows, title, artist):
    if not norm(title) or not norm(artist):
        return None
    matches = []
    for row in rows:
        name = row.get('name') or ''
        uri = row.get('uri')
        if not uri or row.get('available') is False or norm(name) != norm(title):
            continue
        artists = [x.get('name') or '' for x in row.get('artists') or [] if isinstance(x, dict)]
        if norm(artist) not in map(norm, artists):
            continue
        version = (row.get('version') or '').strip()
        if version and not re.fullmatch(r'(?:\d{4} )?remaster(?:ed)?(?: \d{4})?', version, re.I):
            continue
        provider = uri.split('://')[0].split('--')[0]
        priority = settings.source_priority
        rank = priority.index(provider) if provider in priority else len(priority)
        matches.append(((bool(version), rank), row))
    return min(matches, key=lambda pair: pair[0])[1] if matches else None


async def lookup(client, title, artist):
    if not all(0 < len(s) <= 160 and norm(s) for s in (title, artist)):
        return None
    for query in (f'{title} {artist}', title):
        raw = await client.send('music/search', search_query=query, media_types=['track'], limit=25)
        hit = choose((raw or {}).get('tracks') or [], title, artist)
        if hit:
            return hit
    return None


def describe(hit):
    if not hit:
        return {'status': 'no_exact_match'}
    return {'status': 'matched', 'title': hit['name'], 'artist': ', '.join(x['name'] for x in hit['artists'] if isinstance(x, dict) and x.get('name')), 'version': hit.get('version') or '', 'provider': hit['uri'].split('://')[0].split('--')[0]}


@server.mcp.tool()
async def find_song(title: str, artist: str) -> dict:
    """Read-only exact track lookup, no playback or queue changes."""
    return describe(await lookup(await get_client(), title, artist))


async def submit(title, artist, option):
    client = await get_client()
    hit = await lookup(client, title, artist)
    result = describe(hit)
    if not hit:
        return result
    player = await resolve_player(client, None)
    # Avoid the upstream wrapper's automatic retry for non-idempotent commands.
    connection = await client._ensure_connected()
    try:
        await asyncio.wait_for(connection.send_command('player_queues/play_media', queue_id=player.player_id, media=hit['uri'], option=option), 15)
    except Exception:
        return {'status':'outcome_unknown', 'retry':False}
    result.update(status='requested', option=option, verified=False)
    for delay in (0, .4, .8, 1.2):
        await asyncio.sleep(delay)
        try:
            queues = await asyncio.wait_for(client.send('player_queues/all'), 3)
            q = next(q for q in queues if q['queue_id'] == player.player_id)
            if option == 'add':
                items = await asyncio.wait_for(client.send('player_queues/items', queue_id=player.player_id, offset=max(0,int(q['items'])-1), limit=1), 3)
                item = items[0] if items else {}
            else:
                item = q.get('next_item' if option == 'next' else 'current_item') or {}
            media = item.get('media_item') or {}
            if media.get('uri') == hit['uri'] and (option != 'replace' or (q.get('active') and q.get('state') == 'playing')):
                result.update(verified=True, status='playing' if option == 'replace' else 'queued')
                break
        except Exception:
            break
    return result


@server.mcp.tool()
async def play_song(title: str, artist: str) -> dict:
    """Play a named song by its artist now on default speaker, replacing queue. Not for queueing."""
    return await submit(title, artist, 'replace')


@server.mcp.tool()
async def queue_song(title: str, artist: str, position: Literal['next','add']='next') -> dict:
    """Queue an exact track on default speaker. next inserts next; add appends. Never replaces."""
    if position not in ('next', 'add'):
        return {'status':'invalid_position'}
    return await submit(title, artist, position)


if __name__ == '__main__':
    server.main()
