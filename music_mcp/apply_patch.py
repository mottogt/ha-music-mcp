"""Apply narrow edits to the pinned MCP source before packaging. Fail on drift."""
from pathlib import Path
root = Path('src/music_assistant_mcp')

def replace(file, old, new):
    path = root / file
    text = path.read_text()
    if text.count(old) != 1:
        raise RuntimeError(f'Unexpected upstream layout: {file}: {old}')
    path.write_text(text.replace(old, new))

replace('search.py', '    source = source.lower()', '''    if '--' in source:
        return filter_by_providers(items, [source.strip()])
    source = source.strip().lower()''')
replace('players.py', '    target = name_or_id or settings.default_player_name', '''    from .resolver import target_name
    target = target_name(name_or_id, settings.default_player_name, players)''')
replace('tools/playback.py', 'from ..search import normalize_media_types, search_and_pick', 'from ..search import normalize_media_types\nfrom ..resolver import resolve_media as search_and_pick')
replace('tools/playback.py', '''        raise ValueError(f"No results found for '{query}'" + (f" from {source}" if source else ""))''', '''        return {'status': 'no_match', 'verified': False, 'requested_types': media_types, 'playback_started': False}''')
(root / 'resolver.py').write_text(Path('resolver.py').read_text())
