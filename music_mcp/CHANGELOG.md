## 0.2.0

- Added find_song (read only), play_song (replace) and queue_song (next/add) on the configured default player. Supply title and artist separately. Strict normalised name and credited artist matching; unrequested alternate versions are excluded, with remasters allowed. No title-only fallback without artist verification.
- Verification reports observed Music Assistant queue state, not audible sound or proof of new insertion for duplicates. If not verified, inspect queue before retrying. Existing generic play tool is unchanged.
- Run offline matching and queue tests at build time. Pinned upstream revision unchanged.
