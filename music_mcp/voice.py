#!/app/.venv/bin/python
import re
from bridge import server, get_client, resolve_player, Timing, snapshot, execute, lock


def uri(q):
    return ((q.get('current_item') or {}).get('media_item') or {}).get('uri')


def summary(q):
    return {'state': q.get('state','unavailable'), 'active': bool(q.get('active')), 'current': (q.get('current_item') or {}).get('name'), 'next': (q.get('next_item') or {}).get('name'), 'length': q.get('items')}


def changed(before, after, allowed):
    return bool(after.get('active') and after.get('state')=='playing' and uri(after) and uri(after)!=uri(before) and (allowed is None or uri(after) in allowed))


@server.mcp.tool()
async def now_playing() -> dict:
    """Read-only default speaker status, current and next song."""
    t=Timing('now_playing')
    status={}
    try:
        client=await get_client()
        player=await t.measure('player',resolve_player(client,None))
        q=await t.measure('read',snapshot(client,player.player_id))
        status['status']=q.get('state','unavailable')
        return summary(q)
    finally:
        t.finish(status)


ALIASES={'cheerful':['happy','upbeat','feel good'],'happy':['cheerful','feel good'],'relaxing':['relax','chill','calm'],'upbeat':['happy','feel good'],'cooking':['kitchen'],'dinner':['dining'],'exercise':['workout'],'studying':['study','focus']}


def words(text):
    return ' '.join(re.findall(r'\w+',text.casefold()))


async def playlist(client,mood,activity):
    terms=[words(x) for x in (mood,activity) if x.strip()]
    if not terms or any(not x or len(x)>60 for x in terms):
        return None
    variants=[[x,*ALIASES.get(x,[])] for x in terms]
    for query in dict.fromkeys([' '.join(terms),*(variants[0][1:] if len(terms)==1 else [])]):
        raw=await client.send('music/search',search_query=query,media_types=['playlist'],limit=20)
        for row in (raw or {}).get('playlists') or []:
            name=' '+words(row.get('name') or '')+' '
            if row.get('available') is False or not row.get('provider') or not row.get('item_id'):
                continue
            if all(any(' '+x+' ' in name for x in group) for group in variants):
                return row
    return None


@server.mcp.tool()
async def find_mood(mood: str, activity: str='') -> dict:
    """Read-only playlist lookup for mood/activity. Does not play."""
    t=Timing('find_mood')
    result={}
    try:
        hit=await t.measure('search',playlist(await get_client(),mood,activity))
        result={'status':'matched','playlist':hit['name']} if hit else {'status':'no_playlist'}
        return result
    finally:
        t.finish(result)


async def change(kind,mood='',activity=''):
    t=Timing(kind)
    result={'verified':False,'status':'unconfirmed','retry':False}
    try:
        async with lock:
            client=await get_client()
            p=await t.measure('player',resolve_player(client,None))
            if not p.available or p.is_grouped:
                result['status']='unavailable_or_grouped'
                return result
            before=await t.measure('before',snapshot(client,p.player_id))
            allowed=None
            if kind=='skip_track':
                if not before.get('active') or before.get('state')!='playing' or not uri(before):
                    result['status']='no_active_track'
                    return result
                if not before.get('next_item') and before.get('repeat_mode')!='all':
                    result['status']='no_next_track'
                    return result
                cmd,args='player_queues/next',{}
            else:
                if kind=='play_mood':
                    hit=await t.measure('search',playlist(client,mood,activity))
                    if not hit:
                        result['status']='no_playlist'
                        return result
                    rows=await t.measure('tracks',client.send('music/playlists/playlist_tracks',item_id=hit['item_id'],provider_instance_id_or_domain=hit['provider']))
                else:
                    rows=await t.measure('search',client.send('music/tracks/library_items',limit=20,order_by='random'))
                allowed=list(dict.fromkeys(r['uri'] for r in rows if isinstance(r,dict) and r.get('uri') and r['uri']!=uri(before) and r.get('available') is not False))[:20 if kind=='play_mood' else 10]
                if not allowed:
                    result['status']='no_tracks'
                    return result
                cmd,args='player_queues/play_media',dict(media=allowed,option='replace')
            async def check(q):
                return changed(before,q,allowed)
            q=await execute(client,p.player_id,cmd,args,check,t)
            if q:
                result=dict(verified=True,status='playing',current=summary(q)['current'])
            return result
    finally:
        t.finish(result)


@server.mcp.tool()
async def skip_track() -> dict:
    """Skip once on default speaker; confirm only verified true."""
    return await change('skip_track')


@server.mcp.tool()
async def random_mix() -> dict:
    """Random/surprise requests only. Replace default queue. Never for moods."""
    return await change('random_mix')


@server.mcp.tool()
async def play_mood(mood: str, activity: str='') -> dict:
    """Play up to 20 tracks from a matching playlist on default speaker, replacing queue. For cheerful, relaxing, dinner etc. Use a short mood or activity, not a sentence. No random fallback."""
    return await change('play_mood',mood,activity)


if __name__=='__main__':
    server.main()
