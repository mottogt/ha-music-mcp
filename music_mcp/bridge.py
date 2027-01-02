import asyncio, inspect, json, re, sys, unicodedata
from collections import OrderedDict
from contextlib import suppress
from time import monotonic
from typing import Literal
from music_assistant_mcp import server
from music_assistant_mcp.config import settings
from music_assistant_mcp.ma_client import get_client
from music_assistant_mcp.players import resolve_player

lock = asyncio.Lock()
cache = OrderedDict()

class Timing:
    def __init__(self, tool):
        self.start = monotonic()
        self.data = dict(tool=tool)

    async def measure(self, stage, coro):
        start = monotonic()
        try:
            return await coro
        finally:
            self.data[stage+'_ms'] = round((monotonic()-start)*1000, 1)

    def finish(self, result):
        self.data.update(total_ms=round((monotonic()-self.start)*1000,1), status=result.get('status','error'), verified=result.get('verified'))
        print('voice_metrics', json.dumps(self.data), file=sys.stderr, flush=True)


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


def key(title, artist):
    return title.strip().casefold(), artist.strip().casefold()


async def lookup(client, title, artist, timing=None):
    if not all(0 < len(s) <= 160 and norm(s) for s in (title, artist)):
        return None
    k = key(title, artist)
    expires, row = cache.pop(k, (0,None))
    if timing:
        timing.data['cache_hit'] = expires > monotonic()
    if expires > monotonic():
        cache[k] = expires, row
        return row
    for query in (f'{title} {artist}', title):
        raw = await client.send('music/search', search_query=query, media_types=['track'], limit=25)
        hit = choose((raw or {}).get('tracks') or [], title, artist)
        if hit:
            cache[k] = monotonic()+300, hit
            if len(cache)>128:
                cache.popitem(last=False)
            return hit
    return None


def describe(hit):
    if not hit:
        return {'status':'no_exact_match'}
    return dict(status='matched',title=hit['name'],artist=', '.join(x['name'] for x in hit['artists'] if isinstance(x,dict) and x.get('name')),version=hit.get('version') or '',provider=hit['uri'].split('://')[0].split('--')[0])


async def snapshot(client, player):
    return next((q for q in await client.send('player_queues/all') if q.get('queue_id')==player), {})


async def execute(client, player, command, args, check, timing, timeout=6):
    conn = await client._ensure_connected()
    signal = asyncio.Event()
    def notify(event):
        if str(getattr(event,'object_id','')) == str(player):
            signal.set()
    unsubscribe = None
    timing.data['events'] = 0
    try:
        with suppress(Exception):
            unsubscribe = conn.subscribe(notify)
            if inspect.isawaitable(unsubscribe):
                unsubscribe = await unsubscribe
        timing.data['subscribed'] = callable(unsubscribe)
        # A transport failure may follow a successful mutation: never replay it.
        await timing.measure('submit', asyncio.wait_for(conn.send_command(command,queue_id=player,**args),15))
        async def verify():
            async with asyncio.timeout(timeout):
                while True:
                    signal.clear()
                    q = await snapshot(client,player)
                    if await check(q):
                        return q
                    try:
                        await asyncio.wait_for(signal.wait(),.30)
                        timing.data['events'] += 1
                        await asyncio.sleep(.02)
                    except TimeoutError:
                        pass
        return await timing.measure('verify',verify())
    except Exception as exc:
        timing.data['failure'] = type(exc).__name__
        return None
    finally:
        if callable(unsubscribe):
            with suppress(Exception):
                value = unsubscribe()
                if inspect.isawaitable(value):
                    await value


@server.mcp.tool()
async def find_song(title: str, artist: str) -> dict:
    """Read-only exact song lookup, no playback."""
    t = Timing('find_song')
    result = {}
    try:
        result = describe(await t.measure('search',lookup(await get_client(),title,artist,t)))
        return result
    finally:
        t.finish(result)


async def submit(title,artist,option):
    t = Timing('play_song' if option=='replace' else 'queue_song')
    result = {'status':'outcome_unknown','verified':False,'retry':False}
    try:
        async with lock:
            client = await get_client()
            hit = await t.measure('search',lookup(client,title,artist,t))
            if not hit:
                result.update(status='no_exact_match')
                return result
            p = await t.measure('player',resolve_player(client,None))
            async def check(q):
                if option=='add':
                    rows=await client.send('player_queues/items',queue_id=p.player_id,offset=max(0,int(q['items'])-1),limit=1)
                    item=rows[0] if rows else {}
                else:
                    item=q.get('next_item' if option=='next' else 'current_item') or {}
                return (item.get('media_item') or {}).get('uri')==hit['uri'] and (option!='replace' or (q.get('active') and q.get('state')=='playing'))
            q=await execute(client,p.player_id,'player_queues/play_media',dict(media=hit['uri'],option=option),check,t)
            if q:
                result=dict(status='playing' if option=='replace' else 'queued',verified=True,title=hit['name'],artist=describe(hit)['artist'])
            else:
                cache.pop(key(title,artist),None)
            return result
    finally:
        t.finish(result)


@server.mcp.tool()
async def play_song(title: str, artist: str) -> dict:
    """Play exact song now on default speaker, replacing queue."""
    return await submit(title,artist,'replace')


@server.mcp.tool()
async def queue_song(title: str, artist: str, position: Literal['next','add']='next') -> dict:
    """Insert exact song next or append (add), never replace."""
    if position not in ('next','add'):
        return {'status':'invalid_position'}
    return await submit(title,artist,position)
