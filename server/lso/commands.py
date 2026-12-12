"""Turn a client intent into events: authorize, validate, then describe the change.

Nothing here touches the database or the network, so every rule is easy to test.
"""

from __future__ import annotations

import math
import random

from . import rules, rush, sheet
from .auth import Viewer
from .content import Content
from .models import MIX_CHANNELS, STATION_STATES, VOLUME_MAX, RaceLook, BURN_COST, CAMERA_PAN_MAX, CAMERA_ZOOM_MAX, CAMERAS, TV_CHIPS, TV_ZOOM, COUNT_MAX, DIE_SIDES, ENTROPY_CAP, HEALTH_CAP, STATS, GameState, InvEntry, RollState, SlotBank, SlotSeat, TokenState
from .state import state_from_preset
from .views import viewer_map

Events = list[tuple[str, dict]]
COORD_LIMIT = 500.0  # world units; far beyond any map, just stops garbage

# The sweeper, for a roller whose laptop sleeps or whose tab closes mid-roll:
GM_ROLL_MODES = ("public", "hidden", "someone", "secret", "god")
REVEAL_AFTER = 45.0  # everyone sees the result even if the roller's screen never got there (6 exploding dice with every gate held run about 40 s)
OFFLINE_CLOSE_AFTER = 30.0  # a roll this old whose roller has gone away is closed
STALE_CLOSE_AFTER = 600.0  # nothing stays open longer than this

FILM_LEAD = 1.5  # a film starts this long after the GM presses Play. The TV has every film already
OPENING_LEAD = 0.75  # the opening's film starts on the first beat at least this long after Play, so the TV hears in time
BURN_LEAD = 0.4  # and every Burn film, so a Burn starts almost at once
BURN_HOLD = 0.75  # seconds a Burn film's last frame stays up before the hard cut back
MUSIC_FADE = 1.5  # seconds a track picked on the deck takes to come in, as the one before it goes out
FIGHT_MUSIC_LEAD = 1.2  # a fight's track starts this long after its bell, on its first beat and at full level
WON_MUSIC_LEAD = 2.6  # and what was playing before the fight returns this long after the win's jingle starts
ARRIVE_LEAD = 0.4  # the arriving sound lands as the new map comes up, once the old one has faded (web/src/map/arrival.tsx)
RUSH_BEHIND = 3000  # ms: a serve the cook's laptop says happened longer ago than this lands this long ago
RUSH_AHEAD = 500  # ms: and one it says happens later than now lands this much later at most
RACE_LONGEST = 3.3 + 100  # s from the lights to the flag, at most: the lights, and the longest race (web/src/race/sim.test.ts)


class CommandError(Exception):
    def __init__(self, code: str, message: str = ""):
        super().__init__(message or code)
        self.code = code  # "forbidden" | "invalid"


def _forbid(msg: str) -> CommandError:
    return CommandError("forbidden", msg)


def _invalid(msg: str) -> CommandError:
    return CommandError("invalid", msg)


def _vec3(raw) -> tuple[float, float, float]:
    try:
        x, y, z = (float(v) for v in raw)
    except (TypeError, ValueError):
        raise _invalid("at must be [X, Y, Z]") from None
    if not all(math.isfinite(v) and abs(v) <= COORD_LIMIT for v in (x, y, z)):
        raise _invalid("at is out of range")
    return (round(x, 3), round(y, 3), round(z, 3))


def _str(args: dict, key: str) -> str:
    v = args.get(key)
    if not isinstance(v, str) or not v:
        raise _invalid(f"{key} is required")
    return v


def can_move(viewer: Viewer, state: GameState, token_id: str) -> bool:
    t = state.tokens.get(token_id)
    if t is None:
        return False
    if viewer.is_gm:
        return True
    return t.kind == "crew" and t.ref == viewer.char and not t.hidden and not state.stage.opening


def check_drag(viewer: Viewer, state: GameState, args: dict) -> tuple[str, tuple[float, float, float]]:
    """A live drag frame: relayed to others, never logged."""
    token = _str(args, "token")
    if not can_move(viewer, state, token):
        raise _forbid("you can't move that token")
    return token, _vec3(args.get("at"))


def _int(args: dict, key: str) -> int:
    v = args.get(key)
    if not isinstance(v, int) or isinstance(v, bool):
        raise _invalid(f"{key} must be a whole number")
    return v


def _stat(args: dict) -> str:
    stat = _str(args, "stat")
    if stat not in STATS:
        raise _invalid(f"stat must be one of {', '.join(STATS)}")
    return stat


def _the_roll(viewer: Viewer, state: GameState, args: dict, gm_too: bool) -> RollState:
    roll_id = _str(args, "roll")
    r = next((r for r in state.rolls if r.id == roll_id), None)
    if r is None:
        raise _invalid("unknown roll")
    if r.by != viewer.seat and not (gm_too and viewer.is_gm):
        raise _forbid("that's someone else's roll")
    return r


def _new_roll(state: GameState, content: Content, rng, now: float, **fields) -> Events:
    """Roll the dice. A seat has one roll open at a time, so a new one closes the last."""
    dice = rules.roll_dice(fields["sides"], rng)
    roll = RollState(
        id=f"r{state.seq + 1}",
        dice=dice,
        seed=rng.randrange(2**31),
        insult=rules.pick_insult(fields["stat"], content.insults, rng) if rules.is_nat1(dice) else None,
        started=now,
        **fields,
    )
    events: Events = [("roll.closed", {"roll": r.id}) for r in state.rolls if r.open and r.by == roll.by]
    events.append(("roll.started", {"roll": roll.model_dump()}))
    return events


def _roll_intent(viewer: Viewer, state: GameState, content: Content, kind: str, args: dict, rng, now: float) -> Events:
    if kind == "roll.start":
        if viewer.is_gm:
            raise _invalid("the GM rolls with gm.roll.start")
        char = content.characters[viewer.char]
        stat = _stat(args)
        entry = args.get("entry")
        rows = sheet.entries(state, content, char.id)
        if entry is not None and (not isinstance(entry, int) or isinstance(entry, bool) or not 0 <= entry < len(rows)):
            raise _invalid("entry must be the index of one of your skills or chrome")
        sides, bonus = rules.effective_die(char.stats[stat], entry is not None)
        return _new_roll(
            state, content, rng, now,
            by=viewer.seat, char=char.id, handle=char.id, stat=stat,
            entry=rows[entry].name if entry is not None else None, sides=sides, bonus=bonus,
        )

    if kind == "roll.reveal":
        r = _the_roll(viewer, state, args, gm_too=False)
        shown = min(_int(args, "shown"), len(r.dice))
        if not r.open or shown <= r.shown:
            return []
        return [("roll.revealed", {"roll": r.id, "shown": shown})]

    if kind == "roll.push":
        r = _the_roll(viewer, state, args, gm_too=False)
        if not r.open:
            raise _invalid("that roll is over")
        if r.char is None:
            raise _invalid("only crew rolls can be pushed")
        v = state.vitals.get(r.char)
        hp, entropy = (v.hp, v.entropy) if v else (content.characters[r.char].health, 2)
        if why := rules.push_refusal(r.dice, r.pushes, entropy):
            raise _invalid(why)
        return [
            ("roll.pushed", {"roll": r.id, "gain": rules.push_gain(r.dice)}),
            ("vitals.set", {"char": r.char, "hp": hp, "entropy": entropy - rules.PUSH_COST}),
        ]

    if kind == "roll.close":
        r = _the_roll(viewer, state, args, gm_too=True)
        return [("roll.closed", {"roll": r.id})] if r.open else []

    raise _invalid(f"unknown intent {kind!r}")


def _gm_roll(state: GameState, content: Content, args: dict, rng, now: float) -> Events:
    """An NPC rolls the die on its sheet for a stat, in one of the modes on its card (Round 17): Public, Hidden, Secret
    or God, or Someone, Secret or God for an NPC players can't see. "Just a die" has no stat: Public and Hidden are both
    God rolls, with and without the number, and Secret is only the GM's."""
    token = args.get("token")
    mode = args.get("mode", "public")
    if mode not in GM_ROLL_MODES:
        raise _invalid(f"mode must be one of {', '.join(GM_ROLL_MODES)}")
    flags = {"hidden": mode == "secret", "sealed": mode in ("hidden", "someone"), "god": mode == "god"}
    if token is None:
        sides = _int(args, "sides")
        if sides not in DIE_SIDES:
            raise _invalid(f"sides must be one of {DIE_SIDES}")
        if mode not in ("public", "hidden", "secret"):
            raise _invalid("just a die is Public, Hidden or Secret")
        flags = {"hidden": mode == "secret", "sealed": mode == "hidden", "god": mode != "secret"}
        return _new_roll(state, content, rng, now, by="gm", token=None, handle="gm", stat=None, sides=sides, **flags)
    stat = _stat(args)
    if not isinstance(token, str):
        raise _invalid("token must be a token id or null")
    t = state.tokens.get(token)
    if t is None or t.kind != "npc":
        raise _invalid("the GM rolls for NPC tokens")
    if "sides" in args:
        raise _invalid("an NPC rolls the die on its sheet: send the stat, not sides")
    if t.hidden and mode in ("public", "hidden"):
        raise _invalid("that token is hidden from players: roll as Someone, Secret or God, or show the token first")
    if not t.hidden and mode == "someone":
        raise _invalid("players can see that token: roll as Public, Hidden, Secret or God")
    sides = content.npcs[t.ref].stats[stat]
    return _new_roll(state, content, rng, now, by="gm", token=token, handle=t.ref, stat=stat, sides=sides, **flags)


def _holder(content: Content, args: dict, key: str = "holder") -> str:
    holder = _str(args, key)
    if holder not in content.characters:
        raise _invalid(f"{key} must be a character")
    return holder


def _held(state: GameState, holder: str, uid: str) -> InvEntry:
    e = next((e for e in state.inventory.get(holder, []) if e.uid == uid), None)
    if e is None:
        raise _invalid("they don't hold that")
    return e


def _count(args: dict, lowest: int) -> int:
    n = _int(args, "count")
    if not lowest <= n <= COUNT_MAX:
        raise _invalid(f"count must be {lowest}..{COUNT_MAX}")
    return n


def _fit(state: GameState, content: Content, char: str, without: str | None = None, health: int | None = None, entropy: int | None = None) -> Events:
    """A maximum is about to come down: what they have comes down with it. `without` is the chrome that's leaving
    them; `health` and `entropy` are the new maximums, when the GM set them by hand."""
    v = state.vitals.get(char)
    if not v:
        return []
    top_hp = sheet.max_health(state, content, char, without) if health is None else health
    top_en = sheet.max_entropy(state, content, char, without) if entropy is None else entropy
    if v.hp <= top_hp and v.entropy <= top_en:
        return []
    return [("vitals.set", {"char": char, "hp": min(v.hp, top_hp), "entropy": min(v.entropy, top_en)})]


def _gm_item(state: GameState, content: Content, kind: str, args: dict, rng) -> Events:
    """Only the GM moves items. Counted items (credits) merge into what the holder already has."""
    holder = _holder(content, args)

    if kind == "gm.item.draw":  # one thing from a group of findables, picked here: someone searched somewhere
        shelf = next((s for s in content.shelves if s.id == _str(args, "shelf")), None)
        if not shelf or not shelf.draw:
            raise _invalid("that isn't a group to draw from")
        pool = [it for it in content.items.values() if it.shelf == shelf.id and not it.counted]
        it = pool[rng.randrange(len(pool))]
        entry = InvEntry(uid=f"i{state.seq + 1}", item=it.id, new=True)
        return [("item.given", {"holder": holder, "entry": entry.model_dump()})]

    if kind == "gm.item.give":
        item_id = _str(args, "item")
        it = content.items.get(item_id)
        if not it:
            raise _invalid("unknown item")
        if not it.counted:
            if "count" in args:
                raise _invalid(f"{it.name} isn't counted")
            entry = InvEntry(uid=f"i{state.seq + 1}", item=item_id, new=True)
            return [("item.given", {"holder": holder, "entry": entry.model_dump()})]
        n = _count(args, 1)
        have = next((e for e in state.inventory.get(holder, []) if e.item == item_id), None)
        if have:
            return [("item.counted", {"holder": holder, "uid": have.uid, "count": min(COUNT_MAX, (have.count or 0) + n), "new": True})]
        entry = InvEntry(uid=f"i{state.seq + 1}", item=item_id, count=n, new=True)
        return [("item.given", {"holder": holder, "entry": entry.model_dump()})]

    e = _held(state, holder, _str(args, "uid"))

    if kind == "gm.item.take":
        return [("item.taken", {"holder": holder, "uid": e.uid})] + _fit(state, content, holder, without=e.uid)

    if kind == "gm.item.move":
        to = _holder(content, args, "to")
        if to == holder:
            return []
        it = content.items.get(e.item)
        have = next((x for x in state.inventory.get(to, []) if x.item == e.item), None) if it and it.counted else None
        if have:
            total = min(COUNT_MAX, (have.count or 0) + (e.count or 0))
            return [
                ("item.taken", {"holder": holder, "uid": e.uid}),
                ("item.counted", {"holder": to, "uid": have.uid, "count": total, "new": True}),
            ]
        return [("item.moved", {"holder": holder, "uid": e.uid, "to": to})] + _fit(state, content, holder, without=e.uid)

    if kind == "gm.item.count":
        it = content.items.get(e.item)
        if not it or not it.counted:
            raise _invalid("that item isn't counted")
        n = _count(args, 0)
        if n == e.count:
            return []
        return [("item.counted", {"holder": holder, "uid": e.uid, "count": n, "new": n > (e.count or 0)})]

    raise _invalid(f"unknown intent {kind!r}")


def _gm_chrome(state: GameState, content: Content, kind: str, args: dict) -> Events:
    """Chrome, from a crew card's chrome menu. A piece that raises a maximum is handed over as an item, and the
    maximum follows whoever holds it. Any other piece goes on the sheet as a skill."""
    char = _holder(content, args, "char")
    it = content.items.get(_str(args, "item"))
    if not it or not it.chrome:
        raise _invalid("that isn't chrome")
    on = sheet.chrome(state, content, char)
    if kind == "gm.chrome.install":
        if it.raises:
            entry = InvEntry(uid=f"i{state.seq + 1}", item=it.id, new=True)
            return [("item.given", {"holder": char, "entry": entry.model_dump()})]
        return [] if it.id in on else [("chrome.installed", {"char": char, "item": it.id})]
    if kind == "gm.chrome.remove":
        if it.raises:
            raise _invalid("that one is held: take it from their pockets")
        return [("chrome.removed", {"char": char, "item": it.id})] if it.id in on else []
    raise _invalid(f"unknown intent {kind!r}")


def film_playing(state: GameState, now: float) -> bool:
    f, o = state.stage.film, state.stage.opening
    return (f is not None and now < f.ends) or (o is not None and o.ends is not None and now < o.ends)


def burn_playing(state: GameState, now: float) -> bool:
    """A Burn film is on the TV: a crew member's, or an NPC's."""
    b, n = state.stage.burn, state.stage.npc_burn
    return (b is not None and now < b.ends) or (n is not None and now < n.ends)


def _burns_over(state: GameState) -> Events:
    """End whatever Burn just finished and the sweeper hasn't caught up with, before another starts."""
    out: Events = [("burn.ended", {"char": state.stage.burn.char})] if state.stage.burn else []
    return out + ([("npc_burn.ended", {"npc": state.stage.npc_burn.npc})] if state.stage.npc_burn else [])


def _npc_burn(state: GameState, content: Content, args: dict, now: float) -> Events:
    """An NPC's Burn (Lucan's): only its film on the TV. It costs nothing the app tracks, and the laptops show nothing."""
    n = content.npcs.get(_str(args, "npc"))
    if not n or not n.burns:
        raise _invalid("that NPC has no Burns")
    b = next((x for x in n.burns if x.id == args.get("burn")), None)
    if not b:
        raise _invalid(f"{n.name} has no Burn {args.get('burn')!r}")
    if state.stage.opening or film_playing(state, now):
        raise _invalid("a film is playing: Burn once it ends")
    if burn_playing(state, now):
        raise _invalid("a Burn is playing: wait for it to end")
    at = round(now + BURN_LEAD, 3)
    return _burns_over(state) + [("npc_burn.started", {"npc": n.id, "burn": b.id, "at": at, "ends": round(at + b.length + BURN_HOLD, 3)})]


def _burn(state: GameState, content: Content, char: str, cut_id, now: float) -> Events:
    """A Burn: 2 Entropy, no roll, and its film on the TV. What it does, Peter applies."""
    c = content.characters[char]
    if not c.burn:
        raise _invalid(f"{c.short} has no Burn")
    if cut_id is not None and not isinstance(cut_id, str):
        raise _invalid("cut must be one of the Burn's films")
    cut = c.burn.cut(cut_id)
    if not cut:
        raise _invalid(f"{c.burn.name} has no film {cut_id!r}")
    v = state.vitals.get(char)
    hp, entropy = (v.hp, v.entropy) if v else (c.health, 2)
    if entropy < BURN_COST:
        raise _invalid(f"a Burn costs {BURN_COST} Entropy")
    if state.stage.opening or film_playing(state, now):
        raise _invalid("a film is playing: Burn once it ends")
    if burn_playing(state, now):
        raise _invalid("a Burn is playing: wait for it to end")
    events = _burns_over(state)
    at = round(now + BURN_LEAD, 3)
    return events + [
        ("vitals.set", {"char": char, "hp": hp, "entropy": entropy - BURN_COST}),
        ("burn.started", {"char": char, "cut": cut.id, "at": at, "ends": round(at + cut.length + BURN_HOLD, 3)}),
    ]


def _stepped(value: int, args: dict, key: str, most: int) -> int:
    """`value` moved by the steps in `args[key]`, if any, and kept within `most` either way."""
    return max(-most, min(most, value + (_int(args, key) if key in args else 0)))


def _gm_stage(state: GameState, content: Content, kind: str, args: dict, now: float) -> Events:
    """Films and the TV. A film can't be stopped once it starts, so nothing here touches one that's playing."""
    if kind == "gm.stage.look":  # the TV's standing zoom and chip size, in percent: fine to move under a film
        st = state.stage
        zoom = _int(args, "zoom") if "zoom" in args else st.tv_zoom
        chips = _int(args, "chips") if "chips" in args else st.tv_chips
        if not TV_ZOOM[0] <= zoom <= TV_ZOOM[1]:
            raise _invalid(f"zoom must be {TV_ZOOM[0]}..{TV_ZOOM[1]}")
        if not TV_CHIPS[0] <= chips <= TV_CHIPS[1]:
            raise _invalid(f"chips must be {TV_CHIPS[0]}..{TV_CHIPS[1]}")
        return [] if (zoom, chips) == (st.tv_zoom, st.tv_chips) else [("stage.look_set", {"zoom": zoom, "chips": chips})]

    if kind == "gm.film.play":
        cue = content.cutscenes.get(_str(args, "cue"))
        if not cue:
            raise _invalid("unknown cutscene")
        if not cue.file or not cue.length:
            raise _invalid(f"{cue.name} isn't made yet")
        if state.stage.opening:
            raise _invalid("the opening is on: play the film once it has ended")
        if film_playing(state, now):
            raise _invalid("a film is playing: it can't be stopped, so wait for it to end")
        if burn_playing(state, now):
            raise _invalid("a Burn is playing: play the film once it ends")
        events: Events = []
        if state.stage.film:  # it ended a moment ago and the sweeper hasn't caught up
            events.append(("film.ended", {"cue": state.stage.film.cue}))
        at = round(now + FILM_LEAD, 3)
        events += _music_off(state)
        events.append(("film.started", {"cue": cue.id, "at": at, "ends": round(at + cue.length, 3)}))
        events.append(("run.at_set", {"step": f"film:{cue.id}"}))
        if cue.then:  # the film brings its scene: the preset loads behind it, as "Load it" would
            return events + [("world.loaded", {"preset": cue.then, "state": state_from_preset(content.presets[cue.then], content), "scene": True})]
        return events + _cue_sets(state, content, cue)

    if film_playing(state, now):
        raise _invalid("a film is playing: change the TV once it ends")

    if kind == "gm.stage.camera":
        camera = _str(args, "camera")
        if camera not in CAMERAS:
            raise _invalid(f"camera must be one of {', '.join(CAMERAS)}")
        follow = args.get("follow", state.stage.follow)
        if camera == "follow" and follow is None:
            follow = next(iter(content.characters), None)
        token = state.tokens.get(follow) if isinstance(follow, str) else None
        if follow is not None and follow not in content.characters and token is None:
            raise _invalid("follow must be a crew member or a token")
        if token and token.kind == "npc" and token.hidden:
            raise _invalid("that token is hidden from the TV: show it first")
        if (camera, follow) == (state.stage.camera, state.stage.follow):
            return []
        return [("stage.camera_set", {"camera": camera, "follow": follow})]

    if kind == "gm.stage.nudge":  # zoom and pan the shot, by steps from where it is, or put it back
        st = state.stage
        zoom, x, y = 0, 0, 0
        if args.get("reset") is not True:
            zoom = _stepped(st.zoom, args, "zoom", CAMERA_ZOOM_MAX)
            x = _stepped(st.pan[0], args, "x", CAMERA_PAN_MAX)
            y = _stepped(st.pan[1], args, "y", CAMERA_PAN_MAX)
        return [] if (zoom, (x, y)) == (st.zoom, tuple(st.pan)) else [("stage.nudged", {"zoom": zoom, "pan": [x, y]})]

    if kind == "gm.stage.join":
        show = args.get("show")
        if not isinstance(show, bool):
            raise _invalid("show must be true or false")
        return [] if show == state.stage.join else [("stage.join_set", {"show": show})]

    raise _invalid(f"unknown intent {kind!r}")


def beat_after(loop_at: float, pressed: float, beat: float) -> float:
    """The first beat of the loop at least OPENING_LEAD seconds after the press."""
    return round(loop_at + math.ceil(max(0.0, pressed + OPENING_LEAD - loop_at) / beat) * beat, 3)


def _gm_opening(state: GameState, content: Content, kind: str, args: dict, now: float) -> Events:
    """The opening: on, the TV loops and players are held. Play starts the film, which can't be stopped; its end lets them in."""
    game, o = content.opening, state.stage.opening
    if not game:
        raise _invalid("this campaign has no opening")

    if kind == "gm.opening.set":
        on = args.get("on")
        if not isinstance(on, bool):
            raise _invalid("on must be true or false")
        if on == (o is not None):
            return []
        if not on:
            if o.film_at is not None:
                raise _invalid("the film has started: it can't be stopped, so wait for it to end")
            return [("opening.cleared", {})]
        if film_playing(state, now) or burn_playing(state, now):
            raise _invalid("a film is playing: turn the opening on once it ends")
        return _music_off(state) + [("opening.armed", {"loop_at": round(now, 3)})]

    if kind == "gm.opening.play":
        if o is None:
            raise _invalid("turn the opening on first")
        if o.film_at is not None:
            raise _invalid("the film has already started")
        film_at = beat_after(o.loop_at, now, game.beat)
        events: Events = [("opening.started", {"film_at": film_at, "ends": round(film_at + game.length, 3)})]
        events.append(("run.at_set", {"step": "film:opening"}))
        return events + ([("stage.join_set", {"show": False})] if state.stage.join else [])  # everyone's in

    if kind == "gm.opening.reset":  # a button, not the film, so the intro can be watched without losing the game
        if o is None or o.film_at is not None:
            raise _invalid("the game can only be reset while the players are held")
        start = content.presets[game.resets_to]
        return [("world.loaded", {"preset": start.id, "state": state_from_preset(start, content)}), ("run.at_set", {"step": None})]

    raise _invalid(f"unknown intent {kind!r}")


def _cue_sets(state: GameState, content: Content, cue) -> Events:
    """What a cue sets behind its film: the map, its mood and switches, and NPCs placed where the film leaves them."""
    st = cue.sets
    if not st:
        return []
    events: Events = []
    if st.party and state.party_map != st.map:
        events.append(("party.map_set", {"map": st.map}))
    if st.party:
        events += _lit(state, content, st.map)
    if st.mood and state.maps[st.map].mood != st.mood:
        events.append(("map.mood_set", {"map": st.map, "mood": st.mood}))
    for sw, value in st.switches.items():
        if state.maps[st.map].switches.get(sw, 0) != value:
            events.append(("map.switch_set", {"map": st.map, "switch": sw, "value": value}))
    for t in st.tokens:
        tok = TokenState(kind="npc", ref=t.ref, map=st.map, at=t.at, hidden=t.hidden)
        events.append(("token.placed", {"token": t.id or t.ref, "state": tok.model_dump()}))
    return events


def _race_go(state: GameState, content: Content, without: set[str], now: float) -> Events:
    """Racers are leaving before the lights (the GM took it back, or sent them something else). If everyone left has
    revved, the race starts now."""
    r, g = state.race, content.race
    if not r or not g or r.start is not None:
        return []
    left = [q for c, q in r.preps.items() if c not in without]
    if not left or any(q.level is None for q in left):
        return []
    return [("race.started", {"id": r.id, "start": round(now + g.lead + (g.intro if r.final else 0), 3)})]


def _gm_overview(state: GameState, content: Content, kind: str, args: dict, rng, now: float) -> Events:
    """The GM tab's Events: send an overview to some of the crew, or take one back. Sending one replaces what's open."""
    if kind == "gm.overview.send":
        ov = content.overviews.get(_str(args, "overview"))
        if not ov:
            raise _invalid("unknown overview")
        chars = args.get("chars")
        if not isinstance(chars, list) or not chars or not all(isinstance(c, str) and c in content.characters for c in chars):
            raise _invalid("pick one or more of the crew")
        chars = [c for c in content.characters if c in chars]
        if ov.rush:  # one cook, and one shift at a time: the TV shows it
            if len(chars) != 1:
                raise _invalid("Sarge's rush has one cook: pick one of the crew")
            events: Events = [("overview.closed", {"char": state.rush.char})] if state.rush and state.rush.char != chars[0] else []
            return events + [("overview.sent", {"kind": ov.id, "chars": chars, "id": f"o{state.seq + 1}", "seed": rng.randrange(2**31)})]
        if ov.race:  # one race at a time: a new one replaces it, on every screen
            g = content.race
            if ov.race == "final" and len(chars) != 1:
                raise _invalid("the final is one player against CSAT-1: pick one of the crew")
            old = state.race
            events = [("overview.closed", {"char": c}) for c in old.preps if c not in chars and c in state.overviews] if old else []
            bots = {c: g.crew[c].model_dump() for c in chars}
            race = {"final": ov.race == "final", "seed": 1 + rng.randrange(2**31 - 2), "bots": bots, "look": g.look.model_dump()}
            return events + [("overview.sent", {"kind": ov.id, "chars": chars, "id": f"o{state.seq + 1}", "race": race})]
        return [("overview.sent", {"kind": ov.id, "chars": chars, "id": f"o{state.seq + 1}"})] + _race_go(state, content, set(chars), now)
    if kind == "gm.overview.recall":
        char = _str(args, "char")
        if char not in content.characters:
            raise _invalid("unknown character")
        return [("overview.closed", {"char": char})] + _race_go(state, content, {char}, now) if char in state.overviews else []
    raise _invalid(f"unknown intent {kind!r}")


def _rush_bowl(content: Content, args: dict) -> dict:
    g = content.rush
    n, b, t = args.get("n"), args.get("b"), args.get("t", [])
    if n is not None and n not in g.ids("noodles"):
        raise _invalid("that's not a noodle Sarge has")
    if b is not None and b not in g.ids("broths"):
        raise _invalid("that's not a broth Sarge has")
    if not isinstance(t, list) or not all(isinstance(x, str) and x in g.ids("toppings") for x in t) or len(set(t)) != len(t):
        raise _invalid("toppings are some of Sarge's, once each")
    return {"n": n, "b": b, "t": [x for x in g.ids("toppings") if x in t]}


def _rush_intent(viewer: Viewer, state: GameState, content: Content, kind: str, args: dict, now: float) -> Events:
    """The cook at Sarge's stall: clock in, fill the bowl, serve it. Nobody else touches it, the GM included. A serve
    carries when it happened on the cook's screen, so the shift plays out there exactly as it does here and on the TV."""
    r, g = state.rush, content.rush
    if not r or not g or not viewer.char or viewer.char != r.char:
        raise _forbid("only the cook works the shift")
    if args.get("id") != r.id:
        return []  # a shift that's over
    if kind == "rush.clock_in":
        return [] if r.start is not None else [("rush.clocked_in", {"id": r.id, "at": round(now, 3)})]
    if kind not in ("rush.bowl", "rush.serve"):
        raise _invalid(f"unknown intent {kind!r}")
    bowl = _rush_bowl(content, args)
    el = round((now - r.start) * 1000) if r.start is not None else -1
    if el < 0 or r.tally is not None or el >= rush.ms(g.shift) + RUSH_AHEAD:
        return []  # not clocked in, or the shift is over
    if kind == "rush.bowl":
        return [] if bowl == r.bowl.model_dump() else [("rush.bowl", {"id": r.id, **bowl})]
    k = _int(args, "k")
    at = args.get("at")
    if not isinstance(at, (int, float)) or isinstance(at, bool) or not math.isfinite(at):
        raise _invalid("at is when it was served: ms after clocking in")
    if any(x.k == k for x in r.serves):
        return []  # already in
    last = r.serves[-1].at if r.serves else 0
    at = max(last, min(max(round(at), el - RUSH_BEHIND), el + RUSH_AHEAD))
    if at >= rush.ms(g.shift):
        return []
    return [("rush.served", {"id": r.id, "serve": {"k": k, "at": at, **bowl}})]


def _race_intent(viewer: Viewer, state: GameState, content: Content, kind: str, args: dict, rng, now: float) -> Events:
    """A player preps their own bot, in order: dress it, tune it, burn its fuel, rev it. Nobody else touches it, the
    GM included. Fuel is the one thing a player ever takes out of their own pockets, and only while their prep is open."""
    r, g = state.race, content.race
    if not r or not g or not viewer.char or viewer.char not in r.preps:
        raise _forbid("only the racers prep their bots")
    char = viewer.char
    p = r.preps[char]
    if args.get("id") != r.id or p.level is not None or r.start is not None:
        return []  # a race that's gone, or a bot that's done
    ev = {"id": r.id, "char": char}

    if kind == "race.dress":
        try:
            look = RaceLook.model_validate(args.get("look"))
        except ValueError as e:
            raise _invalid(f"look: {e}") from e
        name = "".join(ch for ch in str(args.get("name", "")).upper() if ch.isprintable()).strip()[:10]
        num = "".join(ch for ch in str(args.get("num", "")) if ch in "0123456789")[:2]
        if look == p.look and name == p.name and num == p.num:
            return []
        return [("race.dressed", ev | {"look": look.model_dump(), "name": name, "num": num})]

    if kind == "race.tune":  # one roll of their Tech, on the server's dice like every roll, and no second go
        if p.tune is not None:
            return []
        dice = rules.roll_dice(content.characters[char].stats["tech"], rng)
        return [("race.tuned", ev | {"dice": dice, "rung": g.tune(dice)})]

    if kind == "race.fuel":  # an item from their own pockets, gone for good, or nothing
        if p.tune is None:
            raise _invalid("tune it first")
        if p.fuel is not None:
            return []
        if args.get("uid") is None:
            return [("race.fueled", ev | {"item": "none"})]
        e = _held(state, char, _str(args, "uid"))
        return [("item.taken", {"holder": char, "uid": e.uid}), *_fit(state, content, char, without=e.uid), ("race.fueled", ev | {"item": e.item})]

    if kind == "race.rev":  # where the needle was when their lights went out
        if p.fuel is None:
            raise _invalid("fuel it first")
        level = args.get("level")
        if not isinstance(level, (int, float)) or isinstance(level, bool) or not math.isfinite(level):
            raise _invalid("level is where the needle was, 0 to 1")
        events: Events = [("race.revved", ev | {"level": round(min(1.0, max(0.0, float(level))), 4)})]
        if all(q.level is not None for c, q in r.preps.items() if c != char):  # the last one in: lights
            events.append(("race.started", {"id": r.id, "start": round(now + g.lead + (g.intro if r.final else 0), 3)}))
        return events

    raise _invalid(f"unknown intent {kind!r}")


def _slots_key(content: Content, args: dict) -> str:
    """The "map/object" of a slot machine named in an intent."""
    map_id, obj = _str(args, "map"), _str(args, "object")
    m = content.maps.get(map_id)
    if not content.slots or not m or not any(o.id == obj and o.game == "slots" for o in m.objects):
        raise _invalid("there are no slot machines there")
    return f"{map_id}/{obj}"


def _my_seat(viewer: Viewer, state: GameState) -> tuple[str, SlotBank, SlotSeat]:
    for key, bank in state.slots.items():
        for x in bank.seats:
            if x.char == viewer.char:
                return key, bank, x
    raise _invalid("you aren't at a machine")


def _credits_changed(state: GameState, currency: str, char: str, delta: int) -> Events:
    """Change someone's credits; the machines are the one thing that touches them without the GM."""
    e = next((e for e in state.inventory.get(char, []) if e.item == currency), None)
    if e:
        return [("item.counted", {"holder": char, "uid": e.uid, "count": max(0, min(COUNT_MAX, (e.count or 0) + delta))})]
    entry = InvEntry(uid=f"slots-{state.seq + 1}-{char}", item=currency, count=max(0, min(COUNT_MAX, delta)))
    return [("item.given", {"holder": char, "entry": entry.model_dump()})]


def _slots_intent(viewer: Viewer, state: GameState, content: Content, kind: str, args: dict, rng, now: float) -> Events:
    game = content.slots
    if not game or not viewer.char:
        raise _invalid("the machines are for the crew")
    char = viewer.char

    if kind == "slots.sit":
        key = _slots_key(content, args)
        map_id, obj = key.split("/", 1)
        ms = state.maps.get(map_id)
        if map_id != viewer_map(state, viewer) or not ms or obj not in ms.shown:
            raise _invalid("there are no slot machines here")
        if any(x.char == char for b in state.slots.values() for x in b.seats):
            raise _invalid("you're already sitting at a machine")
        bank = state.slots.get(key) or SlotBank()
        if bank.out:
            raise _invalid("the machines are out of service")
        taken = {x.unit for x in bank.seats}
        unit = next((u for u in range(1, game.seats + 1) if u not in taken), None)
        if unit is None:
            raise _invalid("all the seats are taken")
        return [("slots.sat", {"key": key, "char": char, "unit": unit})]

    key, bank, seat = _my_seat(viewer, state)

    if kind == "slots.pull":
        if seat.page != "play":
            raise _invalid("you can't pull now")
        have = next((e.count or 0 for e in state.inventory.get(char, []) if e.item == game.currency), 0)
        if not seat.free and have < game.pull:
            raise _invalid("insert credits")
        reels, near = rules.spin_reels(rng, game.near_percent, force_near=seat.free)
        line = game.near_line if near else game.miss_lines[rng.randrange(len(game.miss_lines))]
        cost = 0 if seat.free else game.pull
        events: Events = _credits_changed(state, game.currency, char, -cost) if cost else []
        return events + [("slots.pulled", {"key": key, "char": char, "cost": cost, "reels": reels, "near": near, "line": line})]

    if kind == "slots.stand":
        if seat.page != "play":
            raise _invalid("you can't stand up now")
        if seat.lost == 0:  # nothing to pay back: you just get up
            return [("slots.left", {"key": key, "char": char})]
        return [("slots.stood", {"key": key, "char": char, "until": bank.until if bank.until is not None else now + game.window})]

    if kind == "slots.sit_back":
        if seat.page != "wait":
            raise _invalid("you're already sitting")
        return [("slots.sat_back", {"key": key, "char": char})]

    if kind == "slots.free":
        if seat.page != "lucky":
            raise _invalid("there's no free spin to take")
        return [("slots.free", {"key": key, "char": char})]

    if kind == "slots.leave":
        if seat.page not in ("lucky", "flood", "out"):
            raise _invalid("stand up first")
        return [("slots.left", {"key": key, "char": char})]

    raise _invalid(f"unknown intent {kind!r}")


def _slots_close(state: GameState, game, key: str, bank: SlotBank, now: float) -> Events:
    """The stand window is over: count who stood, and pay each their own lost x the rate. All the seats at once is the
    flood: every machine pays the jackpot, whatever was lost at it."""
    standing = sorted((x for x in bank.seats if x.page == "wait"), key=lambda x: x.unit)
    flood = len(standing) == game.seats
    paid = {x.char: game.jackpot if flood else rules.payback(x.lost, len(standing), game.paid_back) for x in standing}
    events: Events = []
    for char, amount in paid.items():
        events += _credits_changed(state, game.currency, char, amount)
    return events + [("slots.paid", {"key": key, "paid": paid, "flood": flood, "at": now, "ends": now + game.flood_seconds})]


def _send_crew(state: GameState, content: Content, map_id: str) -> Events:
    """The whole crew to a map's entrance (its `arrive` spots, in crew order), and it becomes the party's map. Where
    the map has a door to the one the party is leaving (`arrive_from`), they land there instead.
    A hidden crew token stays hidden. One that isn't on any map yet is placed."""
    m = content.maps.get(map_id)
    if not m:
        raise _invalid("unknown map")
    if not m.arrive:
        raise _invalid(f"{m.name} has nowhere for the crew to arrive")
    events: Events = []
    spots = m.arrive_from.get(state.party_map or "") or m.arrive
    for i, char in enumerate(content.characters):
        at = list(spots[i])
        tid = next((tid for tid, t in state.tokens.items() if t.kind == "crew" and t.ref == char), None)
        if tid is None:
            tok = TokenState(kind="crew", ref=char, map=map_id, at=tuple(at))
            events.append(("token.placed", {"token": char, "state": tok.model_dump()}))
        else:
            events.append(("token.sent", {"token": tid, "map": map_id, "at": at}))
    if state.party_map != map_id:
        events.append(("party.map_set", {"map": map_id}))
    return events + _lit(state, content, map_id)


def _lit(state: GameState, content: Content, map_id: str) -> Events:
    """The crew is going somewhere: it lights up on the Station."""
    places = {p.map for p in content.station.places} if content.station else set()
    return [("station.shown", {"map": map_id, "shown": True})] if map_id in places and map_id not in state.station else []


def _send_token(state: GameState, content: Content, token: str, map_id: str) -> Events:
    """One token to another map's entrance, on the first spot nobody is standing on. Up the stairs, down the vent:
    the GM moves whoever goes, and the party's map stays where it is."""
    t = state.tokens.get(token)
    if t is None:
        raise _invalid("unknown token")
    m = content.maps.get(map_id)
    if not m:
        raise _invalid("unknown map")
    if not m.arrive:
        raise _invalid(f"{m.name} has nowhere to arrive")
    if t.map == map_id:
        return []
    taken = {tuple(x.at) for x in state.tokens.values() if x.map == map_id}
    at = next((a for a in m.arrive if tuple(a) not in taken), m.arrive[0])
    return [("token.sent", {"token": token, "map": map_id, "at": list(at)})] + (_lit(state, content, map_id) if t.kind == "crew" else [])


# ---------------------------------------------------------------- fights (M8)


def _reflex(state: GameState, content: Content, token: str) -> tuple[int, bool]:
    """A fighter's Reflex die, from their sheet, and whether they're crew."""
    t = state.tokens[token]
    if t.kind == "crew":
        return content.characters[t.ref].stats["reflex"], True
    return content.npcs[t.ref].stats["reflex"], False


def is_down(state: GameState, content: Content, token: str) -> bool:
    """At 0 health: a down fighter keeps their place in the order, but Next skips them."""
    t = state.tokens.get(token)
    if t is None:
        return True
    if t.kind == "crew":
        v = state.vitals.get(t.ref)
        return v is not None and v.hp <= 0
    return t.hp is not None and t.hp <= 0


def _fight_tokens(state: GameState, map_id: str, raw) -> list[str]:
    if not isinstance(raw, list) or not all(isinstance(x, str) for x in raw):
        raise _invalid("tokens must be a list of token ids")
    if len(set(raw)) != len(raw):
        raise _invalid("a token is listed twice")
    for tid in raw:
        t = state.tokens.get(tid)
        if t is None:
            raise _invalid(f"unknown token {tid!r}")
        if t.map != map_id:
            raise _invalid(f"{tid} isn't on that map")
    return raw


def _gm_fight(state: GameState, content: Content, kind: str, args: dict, rng, now: float) -> Events:
    """A fight belongs to a map. Its order comes from everyone's Reflex, rolled once on the server when it starts (or
    when someone joins); the GM moves it on with Next and applies every result by hand."""
    map_id = _str(args, "map")
    if map_id not in content.maps:
        raise _invalid("unknown map")
    f = state.fights.get(map_id)

    def roll(tid: str) -> int:
        return sum(rules.roll_dice(_reflex(state, content, tid)[0], rng))

    def order_of(ini: dict[str, int]) -> list[str]:
        return rules.turn_order({tid: (v, *_reflex(state, content, tid)) for tid, v in ini.items()})

    if kind == "gm.fight.start":
        if f:
            raise _invalid("there's already a fight on that map")
        tokens = _fight_tokens(state, map_id, args.get("tokens"))
        if len(tokens) < 2:
            raise _invalid("a fight needs at least two")
        # a hidden NPC joins in plain sight: the strip never shows a slot for something players can't see
        events: Events = [("token.hidden_set", {"token": t, "hidden": False}) for t in tokens if state.tokens[t].hidden]
        ini = {t: roll(t) for t in tokens}
        events.append(("fight.started", {"map": map_id, "order": order_of(ini), "rolled": tokens, "ini": ini, "at": now}))
        if args.get("music") is not None:  # the track picked in "Who's in the fight": it comes in after the bell
            track = content.deck.tracks.get(_str(args, "music"))
            if not track:
                raise _invalid("unknown track")
            m = state.stage.music
            back = (m.back if m.fight else m.track) if m else None  # a second fight keeps what the first one interrupted
            events.append(("stage.music_set", {"track": track.id, "at": round(now + FIGHT_MUSIC_LEAD, 3), "fade": 0.05, "fight": map_id, "back": back}))
        return events
    if f is None:
        raise _invalid("there's no fight on that map")

    if kind == "gm.fight.next":
        n, t, rnd = len(f.order), f.turn, f.round
        for _ in range(n):
            t += 1
            if t >= n:
                t, rnd = 0, rnd + 1
            if not is_down(state, content, f.order[t]):
                break
        return [("fight.turned", {"map": map_id, "turn": t, "round": rnd})]

    if kind == "gm.fight.add":
        (tid,) = _fight_tokens(state, map_id, [_str(args, "token")])
        if tid in f.order:
            raise _invalid("they're already in the fight")
        events = [("token.hidden_set", {"token": tid, "hidden": False})] if state.tokens[tid].hidden else []
        ini = {**f.ini, tid: roll(tid)}
        order = order_of(ini)
        # whoever's turn it is keeps it
        events.append(("fight.joined", {"map": map_id, "token": tid, "ini": ini[tid], "order": order, "turn": order.index(f.order[f.turn]), "at": now}))
        return events

    if kind == "gm.fight.remove":
        tid = _str(args, "token")
        if tid not in f.order:
            raise _invalid("they aren't in the fight")
        return [("fight.left", {"map": map_id, "token": tid})]

    if kind == "gm.fight.end":
        events = [("fight.ended", {"map": map_id})]
        m = state.stage.music
        if m and m.fight == map_id:  # its track goes with it, and what it interrupted returns (after the win's jingle)
            if m.back in content.deck.tracks:
                at = now + (WON_MUSIC_LEAD if _won(state, content, map_id) and "fight_won" in content.deck.auto else 0)
                events.append(("stage.music_set", {"track": m.back, "at": round(at, 3), "fade": 2.0}))
            else:
                events.append(("stage.music_set", {"track": None}))
        return events

    raise _invalid(f"unknown intent {kind!r}")


def sweep(state: GameState, now: float, online: set[str], content: Content | None = None, seated: set[str] | None = None) -> Events:
    """System housekeeping: rolls whose roller's screen stopped talking to us, films that have ended, and the slots'
    stand windows and flood. `seated` is who still counts as being at the table: anyone else loses their machine."""
    events: Events = []
    game = content.slots if content else None
    for key, bank in state.slots.items() if game else ():
        if bank.until is not None and now >= bank.until:
            events += _slots_close(state, game, key, bank, now)
        if seated is not None:
            events += [("slots.left", {"key": key, "char": x.char}) for x in bank.seats if x.char not in seated and x.page != "wait"]
    r, rg = state.rush, content.rush if content else None
    if r and rg and r.start is not None:  # the shift ends on the clock, and its screen closes itself after the verdict
        el = now - r.start
        if r.tally is None and el >= rg.shift:
            end = rush.simulate(rg, r.seed, r.serves, rush.ms(rg.shift))
            events.append(("rush.ended", {"id": r.id} | {k: end[k] for k in ("out", "wrong", "lost", "score", "rank")}))
        if el >= rg.shift + rg.hold:
            events.append(("overview.closed", {"char": r.char}))
    race, rc = state.race, content.race if content else None
    if race and rc and race.start is not None and now >= race.start + RACE_LONGEST + rc.hold:  # the TV's result has closed
        events += [("overview.closed", {"char": c}) for c in race.preps if (o := state.overviews.get(c)) and o.id == race.id]
        events.append(("race.ended", {"id": race.id}))
    if state.stage.flood and now >= state.stage.flood.ends:
        events.append(("slots.flood_ended", {}))
    if state.stage.opening and state.stage.opening.ends is not None and now >= state.stage.opening.ends:
        events.append(("opening.ended", {}))
    if state.stage.film and now >= state.stage.film.ends:
        events.append(("film.ended", {"cue": state.stage.film.cue}))
    if state.stage.burn and now >= state.stage.burn.ends:
        events.append(("burn.ended", {"char": state.stage.burn.char}))
    if state.stage.npc_burn and now >= state.stage.npc_burn.ends:
        events.append(("npc_burn.ended", {"npc": state.stage.npc_burn.npc}))
    for r in state.rolls:
        if not r.open:
            continue
        age = now - r.started
        if age > STALE_CLOSE_AFTER or (r.by not in online and age > OFFLINE_CLOSE_AFTER):
            events.append(("roll.closed", {"roll": r.id}))
        elif r.shown < len(r.dice) and age > REVEAL_AFTER:
            events.append(("roll.revealed", {"roll": r.id, "shown": len(r.dice)}))
    return events


def handle(viewer: Viewer, state: GameState, content: Content, kind: str, args: dict, rng: rules.Rng | None = None, now: float = 0.0) -> Events:
    """One intent, checked and turned into events. Pages of the Codex that open by themselves are added last."""
    events = _handle(viewer, state, content, kind, args, rng, now)
    return events + _codex_follows(state, content, events) + _sound_follows(state, content, kind, events, now)


def _sound_follows(state: GameState, content: Content, kind: str, events: Events, now: float) -> Events:
    """The sounds that play by themselves (content/soundboard.yaml, `auto`): the TV plays one when the GM does the
    thing it belongs to. Only these GM commands make one, so a player's push, a Burn, a slot pull or a maximum coming
    down never does: those have their own sound, or none. Nothing here says who or what: the TV gets only the sound."""
    have = content.deck.auto
    out: list[tuple[str, float]] = []
    if kind == "gm.vitals.set":
        for k, d in events:
            if k != "vitals.set":
                continue
            v = state.vitals.get(d["char"])
            hp0, en0 = (v.hp, v.entropy) if v else (sheet.max_health(state, content, d["char"]), 2)
            if d["hp"] < hp0:
                out.append(("crew_down" if d["hp"] <= 0 else "crew_hit", now))
            elif d["hp"] > hp0:
                out.append(("healed", now))
            if d["entropy"] != en0:
                out.append(("entropy_gained" if d["entropy"] > en0 else "entropy_spent", now))
    elif kind == "gm.npc.hp":
        for k, d in events:
            t = state.tokens.get(d["token"]) if k == "npc.hp_set" else None
            if t is None or t.hidden:  # a hidden one makes no noise: nobody at the table knows it's there
                continue
            npc = content.npcs[t.ref]
            hp0 = npc.health if t.hp is None else t.hp
            who = "machine" if npc.machine else "npc"
            if d["hp"] < hp0:
                out.append((f"{who}_down" if d["hp"] <= 0 else f"{who}_hit", now))
            elif d["hp"] > hp0:
                out.append(("healed", now))
    elif kind in ("gm.item.draw", "gm.item.give", "gm.item.take", "gm.item.count"):  # a move between two of the crew is silent
        for k, d in events:
            if k == "item.given":
                it = content.items.get(d["entry"]["item"])
                out.append(("credits_gained" if it and it.counted else "item_found", now))
            elif k in ("item.taken", "item.counted"):
                e = next((e for e in state.inventory.get(d["holder"], []) if e.uid == d["uid"]), None)
                it = content.items.get(e.item) if e else None
                if not it:
                    continue
                if k == "item.taken":
                    out.append(("credits_spent" if it.counted else "item_taken", now))
                elif d["count"] != (e.count or 0):
                    out.append(("credits_gained" if d["count"] > (e.count or 0) else "credits_spent", now))
    elif kind == "gm.fight.start":
        out += [("fight_start", now) for k, _ in events if k == "fight.started"]
    elif kind == "gm.fight.end":
        out += [("fight_won", now) for k, d in events if k == "fight.ended" and _won(state, content, d["map"])]
    elif kind in ("gm.crew.send", "gm.world.load_preset"):  # the crew arrive somewhere else: the map fades out, then in
        for k, d in events:
            to = d["map"] if k == "party.map_set" else d["state"]["party_map"] if k == "world.loaded" else None
            if to and state.party_map and to != state.party_map:
                out.append(("arrive", now + ARRIVE_LEAD))
    return [("stage.sound_played", {"id": i, "at": round(at, 3)}) for i, at in out if i in have]


def _won(state: GameState, content: Content, map_id: str) -> bool:
    """A fight the crew plainly won: one of them still up, and nobody else in it is. Anything less sure ends quietly."""
    f = state.fights.get(map_id)
    if not f:
        return False
    crew = [t for t in f.order if state.tokens[t].kind == "crew"]
    rest = [t for t in f.order if state.tokens[t].kind != "crew"]
    return any(not is_down(state, content, t) for t in crew) and bool(rest) and all(is_down(state, content, t) for t in rest)


def _music_off(state: GameState) -> Events:
    """A film has the TV's sound to itself, and what comes after it is another scene: the deck's music ends."""
    return [("stage.music_set", {"track": None})] if state.stage.music else []


def _gm_music(state: GameState, content: Content, kind: str, args: dict, now: float) -> Events:
    """The deck's music: one track at a time, looping on the TV until the GM picks another or stops it."""
    if kind == "gm.music.play":
        track = content.deck.tracks.get(_str(args, "track"))
        if not track:
            raise _invalid("unknown track")
        return [("stage.music_set", {"track": track.id, "at": round(now, 3), "fade": MUSIC_FADE})]
    if kind == "gm.music.stop":
        return _music_off(state)
    if kind == "gm.music.volume":
        v = _int(args, "volume")
        if not 0 <= v <= VOLUME_MAX:
            raise _invalid(f"volume must be 0..{VOLUME_MAX}")
        return [] if v == state.stage.volume else [("stage.volume_set", {"volume": v})]
    if kind == "gm.music.mix":  # one kind of sound's own level, under the master
        ch = _str(args, "channel")
        if ch not in MIX_CHANNELS:
            raise _invalid(f"channel must be one of {', '.join(MIX_CHANNELS)}")
        v = _int(args, "volume")
        if not 0 <= v <= VOLUME_MAX:
            raise _invalid(f"volume must be 0..{VOLUME_MAX}")
        return [] if v == state.stage.mix.get(ch, VOLUME_MAX) else [("stage.mix_set", {"channel": ch, "volume": v})]
    raise _invalid(f"unknown intent {kind!r}")


def _codex_follows(state: GameState, content: Content, events: Events) -> Events:
    """The Codex pages that open by themselves (UI review, round 5): a place when the crew first arrive on its map, and
    a thing with a page when the GM shows it on the map. It only ever opens a page, and only when one of those happens,
    so a page the GM closes by hand stays closed. Items don't: the Codex is the whole crew's, and a clue handed to one
    player is theirs alone (test_items.py), so an item's page is still opened by hand."""
    places = {m: e.id for e in content.codex.values() for m in e.maps}
    have = set(state.codex)
    want: list[str] = []

    for kind, data in events:
        if kind == "world.loaded":
            st = data["state"]
            crew_maps = [t["map"] for t in st["tokens"].values() if t["kind"] == "crew"]
            want += [places[m] for m in [st["party_map"], *crew_maps] if m in places]
            if not data.get("scene"):  # a full load brings its own Codex
                have = set(st["codex"])
        elif kind == "party.map_set" and data["map"] in places:
            want.append(places[data["map"]])
        elif kind == "token.sent" and data["map"] in places and (t := state.tokens.get(data["token"])) and t.kind == "crew":
            want.append(places[data["map"]])
        elif kind == "token.placed" and data["state"]["kind"] == "crew" and data["state"]["map"] in places:
            want.append(places[data["state"]["map"]])
        elif kind == "object.shown" and data["shown"]:
            o = next((o for o in content.maps[data["map"]].objects if o.id == data["object"]), None)
            if o and o.codex:
                want.append(o.codex)
        elif kind == "codex.set" and data["unlocked"]:
            have |= set(data["keys"])
    keys = [k for k in dict.fromkeys(want) if k not in have and k in content.codex]
    return [("codex.set", {"keys": keys, "unlocked": True})] if keys else []


def _handle(
    viewer: Viewer,
    state: GameState,
    content: Content,
    kind: str,
    args: dict,
    rng: rules.Rng | None = None,
    now: float = 0.0,
) -> Events:
    if not isinstance(args, dict):
        raise _invalid("args must be an object")
    rng = rng or random.SystemRandom()

    if viewer.char and state.stage.opening and kind != "codex.read":  # the held page is their own Codex page
        raise _forbid("the opening is on: you're let in when it ends")

    if kind == "token.move":
        token, at = check_drag(viewer, state, args)
        return [("token.moved", {"token": token, "at": list(at)})]

    if kind.startswith("roll."):
        return _roll_intent(viewer, state, content, kind, args, rng, now)

    if kind == "object.seen":
        if viewer.is_gm:
            raise _invalid("players mark what they've inspected")
        map_id, obj = _str(args, "map"), _str(args, "object")
        ms = state.maps.get(map_id)
        if map_id != viewer_map(state, viewer) or not ms or obj not in ms.shown:
            raise _invalid("there's nothing like that here")
        key = f"{map_id}/{obj}"
        return [] if key in state.seen.get(viewer.char, []) else [("object.seen", {"char": viewer.char, "key": key})]

    if kind.startswith("slots."):
        return _slots_intent(viewer, state, content, kind, args, rng, now)

    if kind == "codex.read":
        # a player opened a page: it, and the blocks they can see on it, aren't new to them any more
        if not viewer.char:
            raise _invalid("players mark what they've read")
        e = content.codex.get(_str(args, "entry"))
        if not e or (e.id not in state.codex and e.crew != viewer.char):  # your own page is always open to you
            raise _invalid("there's no page like that")
        keys = [e.id] + [f"{e.id}/{b.id}" for b in e.blocks if b.locked and f"{e.id}/{b.id}" in state.codex]
        fresh = [k for k in keys if k not in state.codex_read.get(viewer.char, [])]
        return [("codex.read", {"char": viewer.char, "keys": fresh})] if fresh else []

    if kind == "burn.use":
        if not viewer.char:
            raise _invalid("the GM burns for someone with gm.burn.use")
        return _burn(state, content, viewer.char, args.get("cut"), now)

    if kind.startswith("rush."):
        return _rush_intent(viewer, state, content, kind, args, now)

    if kind.startswith("race."):
        return _race_intent(viewer, state, content, kind, args, rng, now)

    if kind == "overview.close":
        # the player is done with it. What they answered stays on their screen
        if not viewer.char:
            raise _invalid("only the player it was sent to closes an overview")
        o = state.overviews.get(viewer.char)
        return [("overview.closed", {"char": viewer.char})] if o and o.id == args.get("id") else []

    if kind == "item.seen":
        if viewer.is_gm:
            raise _invalid("only an item's holder marks it seen")
        e = _held(state, viewer.char, _str(args, "uid"))
        return [("item.seen", {"holder": viewer.char, "uid": e.uid})] if e.new else []

    if not kind.startswith("gm."):
        raise _invalid(f"unknown intent {kind!r}")
    if not viewer.is_gm:
        raise _forbid("GM only")

    if kind == "gm.token.hide":
        token = _str(args, "token")
        if token not in state.tokens:
            raise _invalid("unknown token")
        return [("token.hidden_set", {"token": token, "hidden": bool(args.get("hidden"))})]

    if kind == "gm.token.place":
        ref, map_id = _str(args, "ref"), _str(args, "map")
        if ref not in content.npcs:
            raise _invalid("only NPCs can be placed")
        if map_id not in content.maps:
            raise _invalid("unknown map")
        token, n = ref, 2
        while token in state.tokens:
            token, n = f"{ref}-{n}", n + 1
        tok = {"kind": "npc", "ref": ref, "map": map_id, "at": list(_vec3(args.get("at"))), "hidden": bool(args.get("hidden", False))}
        return [("token.placed", {"token": token, "state": tok})]

    if kind == "gm.token.remove":
        token = _str(args, "token")
        t = state.tokens.get(token)
        if t is None:
            raise _invalid("unknown token")
        if t.kind == "crew":
            raise _invalid("crew tokens can be hidden, not removed")
        return [("token.removed", {"token": token})]

    if kind == "gm.map.mood":
        map_id, mood = _str(args, "map"), _str(args, "mood")
        m = content.maps.get(map_id)
        if not m or mood not in {x.id for x in m.moods}:
            raise _invalid("unknown map or mood")
        return [("map.mood_set", {"map": map_id, "mood": mood})]

    if kind == "gm.station.mood":
        # one press for the whole station: every map that follows it goes to its mood for that state
        st = _str(args, "state")
        if st not in {k for k, _ in STATION_STATES}:
            raise _invalid("unknown station state")
        return [
            ("map.mood_set", {"map": m.id, "mood": m.station[st]})
            for m in content.maps.values()
            if m.station and (state.maps[m.id].mood if m.id in state.maps else m.moods[0].id) != m.station[st]
        ]

    if kind == "gm.map.switch":
        map_id, sw = _str(args, "map"), _str(args, "switch")
        m = content.maps.get(map_id)
        d = m.switch(sw) if m else None
        if not d:
            raise _invalid("unknown map or switch")
        value = args.get("value")
        if isinstance(value, bool):
            value = int(value)
        top = 1 if d.type == "bool" else d.max
        if not isinstance(value, int) or not 0 <= value <= top:
            raise _invalid(f"value must be 0..{top}")
        return [("map.switch_set", {"map": map_id, "switch": sw, "value": value})]

    if kind == "gm.object.show":
        map_id, obj = _str(args, "map"), _str(args, "object")
        m = content.maps.get(map_id)
        if not m or not m.object(obj):
            raise _invalid("unknown map or object")
        shown = bool(args.get("shown"))
        if (obj in state.maps[map_id].shown) == shown:
            return []
        return [("object.shown", {"map": map_id, "object": obj, "shown": shown})]

    if kind == "gm.crew.send":
        return _send_crew(state, content, _str(args, "map"))

    if kind == "gm.token.send":
        return _send_token(state, content, _str(args, "token"), _str(args, "map"))

    if kind == "gm.vitals.set":
        char = _str(args, "char")
        if char not in content.characters:
            raise _invalid("unknown character")
        cur = state.vitals.get(char)
        top = sheet.max_health(state, content, char)
        hp = args.get("hp", cur.hp if cur else top)
        en = args.get("entropy", cur.entropy if cur else 2)
        if not isinstance(hp, int) or not isinstance(en, int) or isinstance(hp, bool) or isinstance(en, bool):
            raise _invalid("hp and entropy must be whole numbers")
        return [("vitals.set", {"char": char, "hp": max(0, min(top, hp)), "entropy": max(0, min(sheet.max_entropy(state, content, char), en))})]

    if kind == "gm.vitals.max":
        # the most health or Entropy they can have, set by hand. It's kept as the difference from their sheet and
        # their chrome, so chrome handed over later still adds to it
        char = _holder(content, args, "char")
        old = state.maxes.get(char)
        adj = {"health": old.health if old else 0, "entropy": old.entropy if old else 0}
        tops = {"health": sheet.max_health(state, content, char), "entropy": sheet.max_entropy(state, content, char)}
        for key, cap in (("health", HEALTH_CAP), ("entropy", ENTROPY_CAP)):
            if key in args:
                want = max(1, min(cap, _int(args, key)))
                adj[key] += want - tops[key]
                tops[key] = want
        if old and adj == {"health": old.health, "entropy": old.entropy} or not old and adj == {"health": 0, "entropy": 0}:
            return []
        return [("vitals.max_set", {"char": char, **adj})] + _fit(state, content, char, health=tops["health"], entropy=tops["entropy"])

    if kind == "gm.codex.unlock":
        # for the whole crew: an entry, or one locked block of it
        e = content.codex.get(_str(args, "entry"))
        if not e:
            raise _invalid("unknown Codex entry")
        key = e.id
        if args.get("block") is not None:
            b = next((b for b in e.blocks if b.id == args.get("block")), None)
            if not b or not b.locked:
                raise _invalid(f"{e.name or e.id} has no locked block {args.get('block')!r}")
            key = f"{e.id}/{b.id}"
        on = bool(args.get("unlocked", True))
        return [] if (key in state.codex) == on else [("codex.set", {"keys": [key], "unlocked": on})]

    if kind == "gm.station.show":
        map_id = _str(args, "map")
        if not content.station or map_id not in {p.map for p in content.station.places}:
            raise _invalid("that isn't a place on the Station")
        shown = bool(args.get("shown", True))
        return [] if (map_id in state.station) == shown else [("station.shown", {"map": map_id, "shown": shown})]

    if kind == "gm.burn.use":
        return _burn(state, content, _holder(content, args, "char"), args.get("cut"), now)

    if kind == "gm.npc.burn":
        return _npc_burn(state, content, args, now)

    if kind == "gm.roll.failed":
        # Peter names the number, so only he knows a roll failed. A failed skill roll shows its downside on the TV.
        r = _the_roll(viewer, state, args, gm_too=True)
        if r.char is None or r.entry is None:
            raise _invalid("only a crew roll that used a skill has a downside")
        if r.shown < len(r.dice):
            raise _invalid("the dice haven't landed yet")
        return [] if r.failed else [("roll.failed", {"roll": r.id})]

    if kind == "gm.roll.start":
        return _gm_roll(state, content, args, rng, now)

    if kind.startswith("gm.fight."):
        return _gm_fight(state, content, kind, args, rng, now)

    if kind == "gm.npc.hp":
        token = _str(args, "token")
        t = state.tokens.get(token)
        if t is None or t.kind != "npc":
            raise _invalid("only an NPC token has health here: the crew's is gm.vitals.set")
        hp = args.get("hp")
        if not isinstance(hp, int) or isinstance(hp, bool):
            raise _invalid("hp must be a whole number")
        top = content.npcs[t.ref].health
        hp = max(0, min(top, hp))
        cur = top if t.hp is None else t.hp
        return [] if hp == cur else [("npc.hp_set", {"token": token, "hp": hp})]

    if kind.startswith("gm.opening."):
        return _gm_opening(state, content, kind, args, now)

    if kind.startswith("gm.music."):  # any time, a film included: it's held silent there, and comes in when the film is over
        return _gm_music(state, content, kind, args, now)

    if kind == "gm.sound.play":  # over anything, films included: it's only a noise, and the GM's call
        sound = content.sounds.get(_str(args, "sound"))
        if not sound:
            raise _invalid("unknown sound")
        return [("stage.sound_played", {"id": sound.id, "at": round(now, 3)})]

    if kind.startswith(("gm.film.", "gm.stage.")):
        return _gm_stage(state, content, kind, args, now)

    if kind.startswith("gm.overview."):
        return _gm_overview(state, content, kind, args, rng, now)

    if kind == "gm.slots.service":
        key = _slots_key(content, args)
        out = bool(args.get("out", True))
        bank = state.slots.get(key)
        return [] if bool(bank and bank.out) == out else [("slots.service", {"key": key, "out": out})]

    if kind.startswith("gm.chrome."):
        return _gm_chrome(state, content, kind, args)

    if kind.startswith("gm.item."):
        return _gm_item(state, content, kind, args, rng)

    if kind == "gm.world.load_preset":
        preset = content.presets.get(_str(args, "preset"))
        if not preset:
            raise _invalid("unknown preset")
        data = {"preset": preset.id, "state": state_from_preset(preset, content)}
        return [("world.loaded", data | {"scene": True} if args.get("scene") is True else data), ("run.at_set", {"step": f"scene:{preset.id}"})]

    raise _invalid(f"unknown intent {kind!r}")
