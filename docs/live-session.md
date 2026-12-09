# Running a session live

For the Claude session on parker during a game (Peter SSHes in from giskard). The table's copy runs from
`~/Projects/last-stable-orbit` at http://parker.local. Players are mid-game: a broken boot or a wiped save stops the table.

## The save

- The whole game is `lso.db` in the Docker volume `lso_lso-data`: an event log plus a snapshot of the state, rewritten on
  every change. The app holds the state in memory and writes it through; it reads the file only at boot.
- **`make backup`** copies it to `backups/lso-<date>-<time>.db`, safe while the game runs. Do it before anything risky.
  `make up` and `make reset-world` now back up first on their own.
- **`make restore FILE=backups/<file>`** checks the file, backs up the current save, stops the app, puts the file back and
  starts the app. Every screen drops and reconnects. Run `make restore` alone to list the newest backups.
- Never write to `lso.db` by hand while the app is up: the app would overwrite it from memory, and the log would no longer
  match the snapshot. Game state changes go through the GM's screen.

## Reading the state

The snapshot is the current state, as JSON:

```bash
docker compose exec -T app python -c "import sqlite3; print(sqlite3.connect('/data/lso.db').execute('select state from snapshot').fetchone()[0])" > /tmp/lso-state.json
```

Its keys: `vitals` (hp and Entropy per crew member), `inventory` (per character: item ids and counts), `chrome`, `maxes`,
`tokens` (map, position, hidden, an NPC's hp once hurt), `maps` (mood, switches, shown objects), `codex` (unlocked pages),
`station` (lit places), `fights`, `party_map`, `rolls`. Item, NPC and codex ids are in `content/*.yaml`. Lore questions:
the live Campaign Bible (see CLAUDE.md), then `content/npcs.yaml` (`gm_note`), `content/codex.yaml` and `content/items.yaml`.

## Changing things mid-game

| Change | How | Risk |
|---|---|---|
| HP, Entropy, items, chrome, moods, Codex unlocks, hidden tokens, NPC hurt | Peter, on the GM screen | none: no rebuild |
| Texts: NPC notes, item and Codex text, object texts, an NPC's stats, a new item or NPC | edit `content/*.yaml`, check, then `make up` | every screen reconnects; the save is kept |
| Web or server code | avoid mid-game; if needed, test with `make sandbox` first | a bug stops the table |
| Presets (`content/presets/`) | edit freely | only matters when Peter loads one |
| Loading a preset from the GM's Run page | Peter only, on purpose | resets positions, vitals and inventories |
| `make reset-world`, `make down`, `docker volume rm` | **never during a game** | wipes or stops the game |

Rules for a content edit:

- **Don't rename or delete an id** the save may use (a character, NPC, item, map, object or codex page). Add a new one
  instead. The save refers to content by id.
- **Check before `make up`.** The app loads all content at boot and refuses to start on a broken reference, so a typo takes
  the table down. Build the new image and load its content without touching the running app:

  ```bash
  docker compose build app && docker compose run --rm --no-deps -T --entrypoint python app -c "from lso.config import load_settings as L; from lso.content import load_content as C; s=L(); C(s.content_dir, s.assets_dir); print('content ok')"
  ```

  Then `make up` (it backs up, rebuilds from the cache and restarts). Commit and push the edit afterwards, so giskard and
  the repo stay in step.

## If something breaks

- **App won't start after `make up`:** `make logs` shows the content error. Fix it, or `git stash && make up` to go back.
- **Save looks wrong:** `make restore FILE=` the newest backup from before the problem.
- **parker restarted:** the boot service brings the app back up with the save. It never rebuilds, so `make up` if code or
  content changed since the last build.
