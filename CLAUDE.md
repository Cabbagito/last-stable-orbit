# Last Stable Orbit

Companion web app for Peter's sci-fi tabletop campaign. The plan, with what's done and what's next, is `docs/planning/2026-11-04-build-plan.md`; read its Progress section first.

## Sources of truth

- **What's been played:** `docs/sessions/`, one recap per session (what happened, where everyone stands, open threads). Read the newest before prepping or running the next one.
- **Story, world and rules:** the live Campaign Bible (https://claude.ai/artifact/M1yC81nP1if8VLKYnviCHp). Read it with the Docs tools, and never copy it back into the repo.
- **UI:** `design/reference/ui/R6.dc.html`, the latest round ("Meridian, ruled", modified from round 4's Meridian). Always build from the latest round.
- **Login:** the LSO — Login canvas (https://claude.ai/artifact/4g3KqSFUoZfMkfWbDmqM1e), board B, "The wall". Board A was the other direction and isn't built.
- **Roll banners, God and the GM's roll modes:** the UI canvas, page "Round 17" (`R17Stage` holds them all).
- **Codex and Station:** the UI canvas (https://claude.ai/artifact/6qy97FyBbNdFJafigwiKff), pages "Codex, pinned" and "Station". The decisions are in the plan's M6.
- **Maps:** `design/reference/maps/*.dc.html` (Main = The Event Horizon). Every board shares one isometric formula; see `web/src/lib/proj.ts`.
- **Heist maps** (decks 6 to 9, the Secure floor, the Bot bays): `design/reference/heist-maps/`, from the Heist maps canvas (https://claude.ai/artifact/LpMi1WHzziSMdTDEoQ9uYk). These replaced the old Executive tower, Secure and Bot bays boards. What's where, the cameras and the routes come from the Heist playground (https://claude.ai/artifact/62VgjT7Grfw2TK9YMSbgsr).
- **Takeover art** (Act 4, the station shot up): the LSO — Takeover canvas (https://claude.ai/artifact/Gmv7MPt5H32nqnzCGusGoo). Peter approves a picture there before it goes into the repo. `scripts/promenade_takeover.py` paints the Promenade's pair over Calm, and `scripts/takeover_floors.py` paints decks 6 to 9, the Secure floor and the Bot bays over their Alert art.
- **Cutscenes and the TV ("Stage"):** the claude.ai doc LSO — Cutscenes and Stage (https://claude.ai/artifact/8Bh5PsiSBjLaJaHyJfNUz8, read it with the Claude Docs connector), plus one canvas per cutscene (the first is The shotgun, https://claude.ai/artifact/ExqP99kRwpzUP9Funyg7Sv).
- **Burns:** the Burn animations canvas (https://claude.ai/artifact/C4xxchodAbqihiwNazLQNg): the five films, their icons, and the Burn row on the sheet.
- **The GM's crew card, the item pickers and chrome:** the canvas LSO — GM crew card and Pockets (https://claude.ai/artifact/ANA6cyA8mHu8jx8LS4soKZ), boards Card C, Give, Install chrome and Pockets A. What was built is in the plan's Progress section.
- **Sarge's rush:** the canvas LSO — Sarge's rush (https://claude.ai/artifact/5aYBgU1YhVv3cr1m1CQvHN), board Main (the game) and Sounds; its numbers are in `content/rush.yaml`. Its Events entry follows the "GM's side" board on the Bot bay racing canvas (https://claude.ai/artifact/5r9V3M158fam1CqMDdEKgn).
- **Bot bay racing:** the canvas LSO — Bot bay racing (https://claude.ai/artifact/5r9V3M158fam1CqMDdEKgn): boards Main and Final (the TV), Prep (a player's screen), GM, Fuel, Sounds and Cup. Its numbers, fuel lines and sound are in `content/race.yaml`; the simulation is `web/src/race/sim.ts`, checked against the prototype's own races.
- **The Sound deck** (music, flares, pads, and the sounds that play by themselves): the LSO — Soundboard canvas (https://claude.ai/artifact/8zLteqgQmJoNiKfrNUVTgG), boards Sound deck and Where it sits. What's on it is `content/soundboard.yaml`; the audio is in `assets/music/` and `assets/sounds/`, made by the Project's `music/*.py`, and can all be heard on the LSO — Sound review page (https://claude.ai/artifact/V4X2caLd2KTKt4enDFzVK5).
- **Slots:** the Slots canvas (https://claude.ai/artifact/EPiC8wXsHQy7o5to3Rd8kj); its numbers are in `content/slots.yaml`.
- **Art:** imported from the claude.ai artifacts. `assets/manifest.yaml` lists each file's store and asset id. Fetch more with the Artifact tool's read action, using the asset id as the path, one call per asset.

## Scope decisions (override the artifacts)

- No Humanity, no ISCO compute meter, no Comms, no AI features for now.
- Tabs: Scene / Station / Codex, plus a GM-only tab. There is no Crew tab (crew pages are in the Codex) and no Items tab.
- **Private briefs:** each crew member's Codex page has one private block (`private:` in `content/codex.yaml`), sent only to the player logged in as that character and to the GM, like pockets. A player's own page is always open to them. Design: the LSO — Private briefs canvas (https://claude.ai/artifact/RDa5xguvF5MnGNjCR8HAb9).
- **Rolls:** the full animation shows only on the roller's screen. Everyone else sees a big banner, then the number on the token (Round 17). The GM picks what players see for each NPC roll: Public, Hidden, Someone, Secret or God.
- **The TV is always there:** cutscenes, Burn films, a failed skill's downside and all the sound play only on the TV, and laptops are silent. The TV / no TV / Online choice is gone. The GM's Play waits until a TV is connected. See the plan's Stage section.
- **Sound:** the GM plays music, flares and pads from the Sound deck (one button on the top bar, B). Its volume slider is the TV's volume: the music, films, the opening, Burns, rolls, pads, flares, the automatic sounds and the minigames all follow it. Its Mix button opens one more slider per kind of sound under that master (`stage.mix`: music, films, effects, rolls, minigames). Music never gets quieter for a roll or a pad; a film or the opening ends it, and a Burn or a minigame only holds it. A fight rings a bell and brings the track picked in "Who's in the fight"; ending it brings back what was playing. Sounds that play by themselves (a hit, a heal, an item, arriving) have no button, switch or settings page: they're `auto:` in `content/soundboard.yaml`, and changing one is a change to that file or to `_sound_follows` in `commands.py`.
- **The opening:** its row on the GM's Run page holds players on their own character's Codex page, brief first, with nothing else of the game reachable and Change character always there, while the TV loops the stars and station with the music. Play takes the page away (the laptops show the silent loop) and starts the intro film on the music's next beat, and its end lets everyone in. It's the one film whose sound is a separate file, played by the TV. See `content/opening.yaml` and the plan's Progress section.
- **The GM controls:** map moods and switches, HP and Entropy and the most of each a character can have, rolls (including hidden ones), NPCs, every inventory, and chrome. Clues are handed out as items, such as a note. The GM doesn't roll or Burn for a player.
- **Chrome:** a piece is a fourth skill on the sheet, or an item that raises a maximum by 1 while it's held. It's the only item effect the app applies.
- **Login:** players pick their character; only the GM has a passcode. The GM and the TV are the two icons in the login's top-right corner.
- **Fights:** the app never knows the number to beat or who attacks whom. The GM names the check out loud and sets HP and Entropy by hand. It does know who's in a fight: the GM picks them, and the app rolls their Reflex for the turn order. Players spend Entropy and Burn whenever they want. See the plan's M8.

## Architecture rules

- **Every change follows one path:** `commands.py` (permission check) → events → `state.apply`, logged by `store.py`.
- **Only `views.project()` sends state out.** Anything players must not see is filtered there, and gets a leak test in `server/tests/`.
- **Positions are world coordinates** (X, Y, Z) per map, never pixels.
- **Content** (characters, NPCs, items and the shelves the GM's pickers sort them into (`shelves.yaml`), maps and the objects on them, how the GM's map picker groups them (`map_groups.yaml`), presets, the sandbox's `scenarios/`, the natural-1 insults, the cutscene cues, the Sound deck (`soundboard.yaml`)) is YAML in `content/`, not code.
- **Dice are rolled only on the server** (`rules.py`, from `commands.py`). The roller's screen gets the dice to animate. Everyone else gets each die only once it has landed there. `web/src/roll/rollfx.js` is generated from R6, and `rollfx.test.ts` checks it still draws exactly what R6 draws.

## Working here

- `make up` runs the app on http://localhost:8070. `make dev` hot-reloads on :5173. `make test` runs all tests. `make passcode` shows the GM passcode. `make reset-world` wipes the saved game.
- Node isn't installed on this Mac. npm runs in Docker (see `make test-web`). The server tests use uv: `cd server && uv run pytest`.
- **Keep Peter's running copy current:** whenever you change something, finish by running `make up`, so http://localhost:8070 on his Mac has it. It builds from the working folder, so it includes anything else in progress there. Tell him if it fails.
- **Hosting:** the table's copy runs on parker at http://parker.local (port 80; the README's "Hosting it at the table"). `git pull && make up` there updates it. Peter's Mac can still run its own on 8070.
- **During a game on parker:** read `docs/live-session.md` first. `make backup` before anything risky; never `make reset-world` or `make down` mid-game.
- **To test, use the sandbox:** `make sandbox` copies the real save to http://localhost:8072 (GM passcode `test`) with hot reload, and the GM tab gains Bench (scenarios, moments, forced dice, firing any animation) and Seats (every player and the TV at once, each able to act). It only exists when the server starts with `LSO_SANDBOX=1`; parker never sets it. `make sandbox` again starts over from the save.
- **Git:** commit straight to `main` and push. No branches, no pull requests.
