# Setup

Use an existing Music Assistant server. This is not a player or a replacement for Music Assistant.

1. Create a dedicated long-lived access token in Music Assistant's user profile. Grant only the library, queue and player access needed. Do not use a Home Assistant token or Spotify credentials.
2. Set `ma_server_url` to the reachable Music Assistant base URL (not an ingress link), `ma_token` to that token, `default_player_name` to the name in Music Assistant Players, and `source_priority` to a comma-separated provider order.
3. Leave `mcp_bearer_token` unset for a generated private token. Leave the network port disabled. Save and start. Check the app log for discovery.
4. Under Devices & services confirm the discovered MCP Client. Enable the bridge in the chosen conversation agent's AI tools. Test list_players before playback. Discovery does not test the backend credentials.

External clients are optional. Use a separate high-entropy bearer token (at least 32 characters), restrict access and use encrypted transport before publishing any port. Never expose this service directly to the internet. Protect backups containing credentials. The bridge can change volume and replace queues. To disable it, deselect its tools, stop it and revoke its Music Assistant token.
