#!/app/.venv/bin/python
import asyncio
from bridge import server, get_client, resolve_player

lock = asyncio.Lock()

async def snapshot(client, key):
    queues = await client.send('player_queues/all')
    return next((q for q in queues if q.get('queue_id') == key), {})

def uri(q):
    return ((q.get('current_item') or {}).get('media_item') or {}).get('uri')

def summary(q):
    return {'state': q.get('state', 'unavailable'), 'active': bool(q.get('active')), 'current': (q.get('current_item') or {}).get('name'), 'next': (q.get('next_item') or {}).get('name'), 'length': q.get('items')}

def changed(before, after, allowed):
    return bool(after.get('active') and after.get('state') == 'playing' and uri(after) and uri(after) != uri(before) and (allowed is None or uri(after) in allowed))

@server.mcp.tool()
async def now_playing() -> dict:
    """Read-only default speaker status, current and next track. Idle is not playing."""
    client = await get_client()
    player = await resolve_player(client, None)
    return summary(await snapshot(client, player.player_id))

async def change(mix):
    async with lock:
        client = await get_client()
        p = await resolve_player(client, None)
        if not p.available or p.is_grouped:
            return {'verified':False,'status':'unavailable_or_grouped'}
        key = p.player_id
        before = await snapshot(client, key)
        allowed = None
        if mix:
            rows = await client.send('music/tracks/library_items',limit=20,order_by='random')
            allowed = list(dict.fromkeys(r['uri'] for r in rows if r.get('uri') and r['uri'] != uri(before) and r.get('available') is not False))[:10]
            if not allowed:
                return {'verified':False,'status':'no_tracks'}
            cmd, args = 'player_queues/play_media', {'media':allowed,'option':'replace'}
        else:
            if not before.get('active') or before.get('state') != 'playing' or not uri(before):
                return {'verified':False,'status':'no_active_track'}
            if not before.get('next_item') and before.get('repeat_mode') != 'all':
                return {'verified':False,'status':'no_next_track'}
            cmd, args = 'player_queues/next', {}
        try:
            conn = await client._ensure_connected()
            await asyncio.wait_for(conn.send_command(cmd,queue_id=key,**args),12)
            async with asyncio.timeout(6):
                while True:
                    after = await snapshot(client,key)
                    if changed(before,after,allowed):
                        return {'verified':True,**summary(after)}
                    await asyncio.sleep(.3)
        except Exception:
            return {'verified':False,'status':'change_unconfirmed','retry':False}

@server.mcp.tool()
async def skip_track() -> dict:
    """Change the song or skip to the next track on the default speaker once. Only verified true confirms a change."""
    return await change(False)

@server.mcp.tool()
async def random_mix() -> dict:
    """Play something random or surprise me: replace default queue with random library music. Check verified."""
    return await change(True)

if __name__ == '__main__':
    server.main()
