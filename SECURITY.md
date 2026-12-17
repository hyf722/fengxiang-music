# Security Policy

This repository is a source-only export and intentionally contains no server
sessions, cookies, API tokens, signing keystores, passwords, or personal
server configuration.

If you discover a credential leak or a security vulnerability in this project,
please report it privately to the repository owner through GitHub Security
Advisories (or the equivalent private contact on the hosting platform). Do not
open a public issue containing exploit details, credentials, cookies, or
personal data.

Do not commit any of the following to your fork:

- `player/.sessions.json`, `.users.json`, `.favorites.json`, `.playlists.json`, `.matches.json`
- `.env` files, cookies, tokens, private keys, or certificates
- `android-native/local.properties`, keystores, or signing passwords
- logs, downloaded audio, user databases, or local data directories

Before publishing a fork, run your own secret scan over the complete visible
history, not just the latest working tree.
