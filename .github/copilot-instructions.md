# Club calendar repository instructions

- Beşiktaş is the source for the shared calendar engine in `src/club_calendar`, `scripts`, and `tests`. When changing shared code, update all three repositories together so CI can verify the copies.
- The Beşiktaş collector reuses successful source responses and produces separately validated snapshots for each club. Keep each club's published site, ICS file names, subscription URLs, and event UID history independent.
- Generate ICS and HTML through the engine. Preserve the previous valid outputs on source or validation failure. Test changes to provider behavior, UID stability, cancellations, and the publish allowlist with offline fixtures.
- Run `python -m pytest`, `ruff check src tests scripts`, and `bandit -r src scripts -q`. Keep dependencies installed from the hash-locked requirements, and workflow actions pinned to full commit SHAs.
