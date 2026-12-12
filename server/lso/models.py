"""Content (read-only YAML) and game state models."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

STATS = ("body", "reflex", "tech", "intel", "cool", "empathy")
DIE_SIDES = (4, 6, 8, 10, 12, 20)
ENTROPY_MAX = 6  # the most Entropy a character starts able to hold; chrome and the GM can raise it
HEALTH_CAP = 20  # the most a maximum can be raised to: the ring draws one segment a point
ENTROPY_CAP = 12
BURN_COST = 2  # Entropy a Burn spends
RULES = 6  # the rules version a saved game is on: 1 gave each character their own health, 2 the Codex, 3 the Station,
# 4 the heist maps (the Executive tower became four separate decks; the Secure floor and the Bot bays were redrawn),
# 5 the story consolidated with the live bible (each character's letter replaced the invitation; the old man was cut),
# 6 the music credit moved from the login screen to a Codex page, unlocked for the crew

Vec3 = tuple[float, float, float]


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


# ---------------------------------------------------------------- content


class ListEntry(Strict):
    """A skill or a piece of chrome. Both sit in one list and use the same one-per-roll pick."""

    name: str
    kind: Literal["skill", "chrome"]
    downside: str | None = None
    icon: str | None = None  # path under assets/, or None for a text-only row
    text: str = ""  # the tooltip: what it is or does (chrome especially)


def _six_dice(v: dict[str, int]) -> dict[str, int]:
    """A sheet's stats: exactly the six, each one of the dice, in sheet order."""
    if set(v) != set(STATS):
        raise ValueError(f"stats must have exactly {', '.join(STATS)}")
    bad = {k: d for k, d in v.items() if d not in DIE_SIDES}
    if bad:
        raise ValueError(f"stat dice must be one of {DIE_SIDES}: {bad}")
    return {k: v[k] for k in STATS}


class BurnCut(Strict):
    """One of a Burn's films, with its sound baked in."""

    id: str
    label: str = ""  # how the sheet names it when there's a choice
    file: str
    length: float = Field(gt=0, le=10)  # seconds


class Burn(Strict):
    """A character's signature move: 2 Entropy, no roll, and its film on the TV. Peter applies what it does."""

    name: str
    when: str  # "On her turn", "Any time"
    text: str
    icon: str
    color: str  # the Burn row's sweep and flash
    react: Literal["roll", "hurt"] | None = None  # its row pulses after a die lands (Recount) or someone is hurt (Not them)
    cuts: list[BurnCut] = Field(min_length=1)

    def cut(self, cut_id: str | None) -> BurnCut | None:
        return self.cuts[0] if cut_id is None else next((c for c in self.cuts if c.id == cut_id), None)


class Character(Strict):
    id: str
    name: str  # full name, on the sheet
    short: str  # rail and token name
    role: str  # "The Thief"
    portrait: str
    hurt: str | None = None  # the portrait at two thirds of their health or less (views._face)
    down: str | None = None  # and at 0; with none, the chip just greys out
    color: str = "#ff4fa3"
    health: int = Field(ge=1, le=20)  # the most health they can have, and where they start
    stats: dict[str, int]
    entries: list[ListEntry] = Field(default_factory=list, alias="list")  # YAML key: list
    burn: Burn | None = None

    @field_validator("stats")
    @classmethod
    def _stats(cls, v: dict[str, int]) -> dict[str, int]:
        return _six_dice(v)


class NpcBurn(Strict):
    """A Burn of an NPC's (Lucan's): a film on the TV, no Entropy (Peter keeps count in his head), nothing on the laptops.
    Only the GM ever learns it exists, until it plays."""

    id: str
    name: str
    text: str
    file: str
    length: float = Field(gt=0, le=20)  # seconds


class Npc(Strict):
    id: str
    name: str
    role: str = ""
    group: str = "Others"  # where it sits in the GM's Add list
    portrait: str
    hurt: str | None = None  # as a Character's; players see it only while it's in a fight, like its health
    down: str | None = None
    color: str = "#8f88a3"
    stats: dict[str, int]  # the die for each stat; the GM rolls an NPC by stat. Never sent to players.
    mood: str = ""
    note: str = ""
    gm_note: str = ""  # never sent to players
    codex: str | None = None  # its Codex entry, once the Codex exists (M6)
    size: float = 1  # token size: the spider mech is a double-size token
    machine: bool = False  # a robot, a droid, a mech: it clanks when it's hit (the Sound deck's automatic sounds). Never sent out
    health: int = Field(ge=1, le=20)  # the enemy card's health. Players see it only as the HP ring, while it's in a fight
    burns: list[NpcBurn] = []  # GM only, never sent to players

    @field_validator("stats")
    @classmethod
    def _stats(cls, v: dict[str, int]) -> dict[str, int]:
        return _six_dice(v)


COUNT_MAX = 999_999


class Item(Strict):
    """Something a character can hold. Clues are items too: a note, an audio log."""

    id: str
    name: str
    icon: str
    kind: Literal["gear", "weapon", "tool", "cash", "key", "note", "audio"] = "gear"
    text: str = ""  # the tooltip: what it is, what it says. Only its holder and the GM ever see it.
    counted: bool = False  # credits: one entry holding an amount, instead of one entry per piece
    codex: str | None = None
    shelf: str | None = None  # its group in the GM's item pickers (shelves.yaml); chrome has none
    chrome: Literal["clinic", "cart", "both"] | None = None  # chrome, and the shop that sells it ("both": the Sato brothers' gift): handed over from the chrome menu
    raises: Literal["health", "entropy"] | None = None  # chrome that's held, and adds 1 to that maximum while it is


class Shelf(Strict):
    """One group in the GM's item pickers. `draw` gives it a Draw button: one of its items, picked at random."""

    id: str
    name: str
    draw: bool = False


Hum = Literal["bar", "street", "none", "beat"]  # how a glow flickers: the bar's 7 s, the street's 9 s, none, or Alert's pulse


class Mood(Strict):
    id: str
    label: str
    base: str
    glow: str | None = None
    hum: Hum | None = None  # this mood's own flicker, else the map's


class Switch(Strict):
    id: str
    label: str
    type: Literal["bool", "level"] = "bool"
    max: int = 1
    moods: list[str] = []  # moods it applies to; empty = all


class Overlay(Strict):
    """A full-frame layer shown when the map is in `mood` and switch `switch` equals `value`."""

    id: str
    src: str
    layer: Literal["patch"] = "patch"
    mood: str
    switch: str
    value: int = 1


class MapObject(Strict):
    """Something in the world a player can inspect, such as a mural. Players see it once the GM reveals it."""

    id: str
    name: str
    at: Vec3  # where its marker sits
    text: str
    closeup: tuple[float, float] | None = None  # centre of the card's close-up, in the map's display px (art framing, not a position)
    codex: str | None = None
    game: Literal["slots"] | None = None  # something you can sit down and play, from its card


class Ambient(Strict):
    """Something on a map that moves by itself: a light breathing or flickering, steam, dust in the air (the UI review
    canvas, "Round 2: ambient map"). Placed by hand on the art, in display px like a decal. A `glow` sits at `at`, or one
    at each of `points`, each starting `step` seconds after the one before (0 with the twinkle beat: at random)."""

    kind: Literal["glow", "steam", "dust"]
    at: tuple[float, float] | None = None
    points: list[tuple[float, float]] = []
    step: float = 0
    size: tuple[float, float] = (120, 120)
    color: str = "255,176,64"  # r,g,b
    beat: Literal["ember", "stutter", "slow", "screen", "blink", "charge", "candle", "twinkle"] = "slow"
    blend: Literal["screen", "tint"] = "screen"  # tint: painted over, for light surfaces a screen blend can't brighten
    box: tuple[float, float, float, float] | None = None  # dust: left, top, right, bottom
    count: int = 24  # dust: how many specks
    moods: list[str] = []  # only in these moods; empty means all

    @model_validator(mode="after")
    def _shape(self) -> "Ambient":
        if self.kind == "dust" and not self.box:
            raise ValueError("dust needs a box")
        if self.kind != "dust" and not self.at and not self.points:
            raise ValueError(f"{self.kind} needs at or points")
        return self


class Decal(Strict):
    """A small piece of art set into the map, such as the moving black hole in the Promenade's window. Drawn as the
    board draws it: a clipped box of `box` px, placed by a CSS matrix, holding the image at `img` (left, top, w, h).
    These are art framing in display px, not positions."""

    id: str
    src: str
    box: tuple[float, float]
    matrix: tuple[float, float, float, float, float, float]
    img: tuple[float, float, float, float]
    filter: str | None = None
    moods: list[str] = []  # moods it shows in; empty = all
    opacity: dict[str, float] = {}  # or its opacity in each mood (missing moods: hidden), as the Terminal room's face
    over: bool = False  # drawn over the glow, not under it
    blend: str | None = None  # a CSS mix-blend-mode
    clip: str | None = None  # a CSS clip-path on the image
    pixelated: bool = False
    fade: float = 0.7  # seconds it takes to fade between moods


class Feed(Strict):
    """The Terminal room's wall screen: the two clocks and the station's events, set into the wall by a CSS matrix
    (display px). Two level switches drive it: minutes down here, and how many of the events have happened."""

    box: tuple[float, float]
    matrix: tuple[float, float, float, float, float, float]
    title: str
    minutes: str  # switch: crew minutes at the core
    factor: float  # station minutes per crew minute
    events: str  # switch: how many lines of `lines` show
    lines: list[str]


class Pin(Strict):
    """A labelled point from the map's Key board ("what's where"). Only the GM sees pins."""

    k: str  # the Key's number or letter
    label: str
    at: Vec3


# The station's four states. One GM control sets every map that follows the station (a map's `station:`) together.
STATION_STATES: list[tuple[str, str]] = [("day", "Day"), ("night", "Night"), ("alert", "Alert"), ("takeover", "Occupied")]


class MapDef(Strict):
    id: str
    name: str
    subtitle: str = ""
    description: str = ""  # alt text for the map art
    display: tuple[int, int]  # world div size in px (art drawn at 2x)
    origin: tuple[float, float]  # proj(X,Y,Z) = [((X-Y)*30+ox)*2, ((X+Y)*15 - Z*36 + oy)*2]
    order: int = 100  # where it comes in the GM's lists: the order the story reaches it
    hum: Hum = "bar"  # how its glow flickers, as on its board
    moods: list[Mood]
    switches: list[Switch] = []
    overlays: list[Overlay] = []
    decals: list[Decal] = []
    ambient: list[Ambient] = []
    station: dict[str, str] = {}  # for a map that follows the station: which of its moods each station state means
    feed: Feed | None = None
    objects: list[MapObject] = []
    pins: list[Pin] = []
    arrive: list[Vec3] = []  # where the crew land when the GM sends them here, in crew order
    arrive_from: dict[str, list[Vec3]] = {}  # the same, when they come from that map: the door between the two

    @model_validator(mode="after")
    def _refs(self) -> "MapDef":
        ids = [o.id for o in self.objects]
        if len(ids) != len(set(ids)):
            raise ValueError("object ids must be unique on a map")
        mood_ids = {m.id for m in self.moods}
        sw = {s.id: s for s in self.switches}
        for s in self.switches:
            if unknown := set(s.moods) - mood_ids:
                raise ValueError(f"switch {s.id} names unknown moods {unknown}")
        for o in self.overlays:
            if o.mood not in mood_ids:
                raise ValueError(f"overlay {o.id} names unknown mood {o.mood}")
            if o.switch not in sw:
                raise ValueError(f"overlay {o.id} names unknown switch {o.switch}")
        if self.station:
            if set(self.station) != {k for k, _ in STATION_STATES}:
                raise ValueError(f"station must name each of {[k for k, _ in STATION_STATES]}")
            if unknown := set(self.station.values()) - mood_ids:
                raise ValueError(f"station names unknown moods {unknown}")
        for a in self.ambient:
            if unknown := set(a.moods) - mood_ids:
                raise ValueError(f"an ambient {a.kind} names unknown moods {unknown}")
        for d in self.decals:
            if unknown := (set(d.moods) | set(d.opacity)) - mood_ids:
                raise ValueError(f"decal {d.id} names unknown moods {unknown}")
        if self.feed:
            for k in (self.feed.minutes, self.feed.events):
                if not sw.get(k) or sw[k].type != "level":
                    raise ValueError(f"the feed needs a level switch {k!r}")
            if sw[self.feed.events].max > len(self.feed.lines):
                raise ValueError("the feed's events switch goes past its lines")
        return self

    def switch(self, switch_id: str) -> Switch | None:
        return next((s for s in self.switches if s.id == switch_id), None)

    def object(self, object_id: str) -> MapObject | None:
        return next((o for o in self.objects if o.id == object_id), None)


class CueToken(Strict):
    """An NPC a cue puts on the map behind its film (placed, or moved there if it's already somewhere)."""

    id: str | None = None  # the token; defaults to the NPC's id
    ref: str
    at: Vec3
    hidden: bool = False


class CueSets(Strict):
    """What a cue sets behind its film, so play resumes in the right place when it ends."""

    map: str
    mood: str | None = None
    switches: dict[str, int] = {}
    tokens: list[CueToken] = []
    party: bool = True  # also make it the map the party looks at


class Cutscene(Strict):
    """One film, started by the GM and played to the end with no controls. A cue with no file isn't made yet."""

    id: str
    name: str
    act: str  # the heading it sits under in the GM's list
    sub: str = ""  # "36 s, ends act 3"
    ends: str = ""  # where play resumes, for the GM
    file: str | None = None  # the video under assets/, with its sound baked in
    length: float | None = None  # seconds; required with a file
    still: str | None = None  # the GM's thumbnail; never sent to players
    sets: CueSets | None = None
    then: str | None = None  # a preset this film brings with it: loaded as the film starts, in place of `sets`

    @model_validator(mode="after")
    def _made(self) -> "Cutscene":
        if self.file and not (self.length and self.length > 0):
            raise ValueError(f"cutscene {self.id} has a file, so it needs its length in seconds")
        return self


class Opening(Strict):
    """The campaign's opening: a waiting loop, then the film, with the sound of both in one separate file."""

    name: str
    sub: str = ""
    loop: str  # the picture loop, no sound
    film: str  # played muted: its sound is in `audio`
    audio: str  # the music loop, then the film's sound, back to back
    still: str  # the loop's first frame: its poster, and the GM's thumbnail
    length: float = Field(gt=0)  # the film, in seconds
    beat: float = Field(gt=0)  # seconds between the music's beats: the film starts on one
    resets_to: str  # the preset the GM's Reset the game puts everything back to


CodexSec = Literal["chars", "items", "world", "lore", "rules"]
CODEX_SECTIONS: tuple[str, ...] = ("chars", "items", "world", "lore", "rules")


class CodexTile(Strict):
    """A piece of art in a section's row on the Codex landing, or in its strip: px from the art's left edge and from
    the row's middle, and its drawn width. Art framing, not positions."""

    src: str
    l: float  # noqa: E741 - the board's name
    t: float
    w: float


class CodexSection(Strict):
    id: CodexSec
    name: str
    short: str  # in the strip's section links
    tiles: list[CodexTile]
    strip: list[CodexTile] = []  # the section page's strip, when it differs from the landing row


# How a picture sits on its card and page, as the Codex boards place it (Cdx3Main's art()): the source's width in
# px, the x to centre on, the source y at the card's top, the card's whole-number zoom, and See also's zoom.
ART_KINDS = {
    "bust": {"px": 96, "cx": 48, "y0": 0, "k": 5.4, "km": 2, "pos": "50% 10%"},  # a 96 px portrait
    "icon": {"px": 48, "cx": 24, "y0": -14, "k": 6, "km": 2, "pos": "50% 50%"},  # a 48 px item or rules icon
    "crop": {"y0": 0, "k": 2, "km": 1, "pos": "50% 50%"},  # a piece of a map or a big picture: set px and cx
}


class CodexArt(Strict):
    src: str
    kind: Literal["bust", "icon", "crop"] = "crop"
    px: float | None = None
    cx: float | None = None
    y0: float | None = None
    my: float | None = None  # See also's top, when it differs from the card's
    k: float | None = None
    km: float | None = None
    pos: str | None = None  # the page's object-position
    z: float = 1  # the page's zoom on a crop

    @model_validator(mode="after")
    def _sized(self) -> "CodexArt":
        if self.kind == "crop" and (self.px is None or self.cx is None):
            raise ValueError(f"a crop of {self.src} needs px (its width) and cx (where to centre)")
        return self

    def placed(self) -> dict:
        d = {**ART_KINDS[self.kind], **{k: v for k, v in self.model_dump().items() if v is not None}}
        d.setdefault("my", d["y0"])
        return d


class CodexBlock(Strict):
    """A section of a page. A `locked` one stays hidden until the GM unlocks it, so a page grows: the saint, then
    the man, then the truth."""

    id: str
    h: str
    text: str
    locked: bool = False


class CodexRow(Strict):
    icon: str | None = None
    n: str
    d: str = ""


class CodexShot(Strict):
    src: str
    cap: str
    pos: str = "50% 50%"  # object-position, as the board's shots


class CodexPart(Strict):
    """One paragraph of a private brief: a short run-in lead ("Why you came.") and its text."""

    h: str
    text: str


class CodexEntry(Strict):
    """One Codex page. `crew`, `npc` or `item` ties it to that sheet: a crew page shows its stats, health, skills and
    Burn, an NPC's its mood. Text is draft, for Peter to edit."""

    id: str
    sec: CodexSec
    name: str = ""  # defaults to the sheet's name
    role: str = ""  # the line under the name on its card
    label: str = ""  # the small line over the page's name
    sub: str = ""
    art: CodexArt
    crew: str | None = None
    npc: str | None = None
    item: str | None = None
    maps: list[str] = []  # a place's page: it opens for the crew when they first arrive on any of these maps
    lead: str = ""
    quote: str = ""
    blocks: list[CodexBlock] = []
    rows_label: str = ""
    rows: list[CodexRow] = []
    facts: list[tuple[str, str]] = []
    see: list[str] = []
    shots_label: str = ""
    shots: list[CodexShot] = []
    private: list[CodexPart] = []  # a crew page only: that character's brief, sent to that player and the GM alone

    @model_validator(mode="after")
    def _one_sheet(self) -> "CodexEntry":
        if sum(x is not None for x in (self.crew, self.npc, self.item)) > 1:
            raise ValueError(f"codex entry {self.id} ties to more than one sheet")
        ids = [b.id for b in self.blocks]
        if len(ids) != len(set(ids)):
            raise ValueError(f"codex entry {self.id}: block ids must be unique")
        return self


class StationTag(Strict):
    x: float
    y: float
    text: str
    dark: str | None = None  # what it reads until the place is shown (the core)


class StationPlace(Strict):
    """One place on the Station's cross-section: a map, its label and blurb, the overlay that lights it once the crew
    has been there, and the boxes you hover. Positions are display px on the 1100 x 840 picture (art framing)."""

    map: str
    name: str
    dark_name: str | None = None
    where: str
    blurb: str
    lit: str
    tags: list[StationTag]
    chip: tuple[float, float]
    hots: list[tuple[float, float, float, float]] = Field(min_length=1)


class StationLabel(Strict):
    x: float
    y: float
    text: str


class Station(Strict):
    art: str
    hole: str
    labels: list[StationLabel] = []
    places: list[StationPlace]

    @model_validator(mode="after")
    def _once(self) -> "Station":
        ids = [p.map for p in self.places]
        if len(ids) != len(set(ids)):
            raise ValueError("a map shows on the Station once")
        return self


class SurveyOption(Strict):
    id: str
    label: str
    points: int = 0  # bad points this answer adds
    sends: bool = False  # this answer alone gets you sent in, whatever the total


class SurveyQuestion(Strict):
    """One page of a survey. `stars` scores by `stars_points`; `one` and `many` by their options; `text` by `flag`."""

    id: str
    kind: Literal["stars", "one", "many", "text"]
    text: str
    header: str = ""  # the page's top line; a question without one is numbered ("QUESTION 2 / 5")
    hint: str = ""
    options: list[SurveyOption] = []
    stars_points: list[int] = []  # one star .. five stars
    flag: list[str] = []  # text: words that cost `points`; a trailing * matches any ending ("wait*")
    points: int = 0  # text: what a flagged word costs

    @model_validator(mode="after")
    def _shape(self) -> "SurveyQuestion":
        if self.kind == "stars" and len(self.stars_points) != 5:
            raise ValueError(f"question {self.id}: stars needs five stars_points, one star first")
        if self.kind in ("one", "many") and len(self.options) < 2:
            raise ValueError(f"question {self.id}: needs at least two options")
        if self.kind == "text" and not self.flag:
            raise ValueError(f"question {self.id}: a text question needs its flag words")
        return self


class SurveyEnding(Strict):
    """A last page: what the device says, and the line left on the map once it's closed."""

    title: list[str]  # big lines
    line: str = ""
    text: str = ""
    status: str = ""  # a blinking line by the button
    button: str
    toast: str


class SurveyIntro(Strict):
    header: str
    title: list[str]
    stat: str = ""  # a figure under the title, e.g. STATION SATISFACTION 99.97%
    value: str = ""
    text: str
    begin: str = "BEGIN"
    decline: str = ""  # a way to walk away; leave it out if there's none


class Survey(Strict):
    intro: SurveyIntro
    questions: list[SurveyQuestion]
    limit: int  # sent in with more bad points than this
    busy: str = "SUBMITTING"
    busy_text: str = ""
    fine: SurveyEnding
    sent: SurveyEnding
    later: SurveyEnding | None = None  # the decline's page; needed with intro.decline


class GolfGreen(Strict):
    """The mini-golf green. The game plays out on the player's screen; these are its switches."""

    header: str
    well: Literal["off", "gentle", "strong"] = "gentle"  # how hard the green pulls toward the cup
    sweeper: bool = True  # the groundskeeping bot
    turnstile: bool = True
    curve: bool = True  # dragging sideways bends the putt


class Overview(Strict):
    """A little game the GM sends to players' screens, over the map: a survey on a device's live screen, or a green.
    The verdict shows on the player's own screen only; nothing comes back to the GM."""

    id: str
    name: str
    device: str | None = None  # a survey's art, drawn at 3x over a 900 x 900 box; the screen shows through its face
    screen: tuple[int, int, int, int] | None = None  # where the screen sits in that box: left, top, width, height
    mask: str | None = None  # the screen's shape, an alpha mask stretched over it
    tint: Literal["amber", "violet", "paper"] = "amber"
    burns: bool = False  # cigar burns on the glass
    survey: Survey | None = None
    golf: GolfGreen | None = None
    rush: bool = False  # Sarge's rush (content/rush.yaml): one cook at a time, and the TV shows it
    race: Literal["race", "final"] | None = None  # Bot bay racing (content/race.yaml): a race, or the final against CSAT-1

    @model_validator(mode="after")
    def _one_game(self) -> "Overview":
        if sum(map(bool, (self.survey, self.golf, self.rush, self.race))) != 1:
            raise ValueError(f"overview {self.id}: needs a survey, a green, the rush or a race, just one")
        if self.survey:
            if not self.device or not self.screen:
                raise ValueError(f"overview {self.id}: a survey needs its device and screen")
            if bool(self.survey.intro.decline) != bool(self.survey.later):
                raise ValueError(f"overview {self.id}: intro.decline and the later page go together")
        return self


class SlotsArt(Strict):
    lit_a: str
    lit_b: str
    dark: str
    crank_up: str
    crank_mid: str
    crank_down: str
    reel: str
    coin: str



class RushEvery(Strict):
    calm: float
    rush: float
    after: float


class RushPatience(Strict):
    calm: float
    rush: float


class RushGran(Strict):
    at: float
    patience: float
    noodle: str
    broth: str
    toppings: list[str]


class RushCsat(Strict):
    at: float
    patience: float


class RushWho(Strict):
    who: str
    text: str


class RushTicketText(Strict):
    number: str
    broth: str
    gran: RushWho
    csat: RushWho


class RushLines(Strict):
    idle: str
    title: str
    clock_in: str
    serve: str
    start: str
    rush: str
    call: str
    call_gran: str
    call_csat: str
    empty: str
    usual: str
    not_usual: str
    droid_served: str
    droid_left: str
    cease: str
    ok: list[str] = Field(min_length=1)
    bad: list[str] = Field(min_length=1)
    gone: list[str] = Field(min_length=1)


class RushRank(Strict):
    min: int
    rank: str
    line: str
    sound: str


class RushArt(Strict):
    sarge: str
    sarge_red: str
    bowl: str


class RushSong(Strict):
    file: str
    bars: int
    bpm: float

    @property
    def length(self) -> float:
        """Seconds: the file is exactly one loop, bars of 4/4."""
        return self.bars * 4 * 60 / self.bpm


class RushMusic(Strict):
    shift: RushSong
    rush: RushSong


class RushSound(Strict):
    dir: str
    effects: list[str]
    barks: list[str] = Field(min_length=1)
    volume: float
    bark: float
    bark_ok: float
    bark_delay: float
    rank_delay: float
    music_volume: float
    music: RushMusic

    def names(self, ranks: list[RushRank]) -> list[str]:
        return [*self.effects, *self.barks, *(r.sound for r in ranks), self.music.shift.file, self.music.rush.file]

    def file(self, name: str) -> str:
        return f"{self.dir}/{name}.flac"


class RushGame(Strict):
    """Sarge's rush (content/rush.yaml): one player cooks, and the TV shows it live. Every number is the prototype's."""

    shift: float
    rush: tuple[float, float]
    last: float
    gap: float
    tick: float
    first: float
    every: RushEvery
    patience: RushPatience
    easy: float
    two: float
    three: float
    red: float
    hold: float
    noodles: list[tuple[str, str]]
    broths: list[tuple[str, str]]
    toppings: list[tuple[str, str]]
    gran: RushGran
    csat: RushCsat
    ticket: RushTicketText
    lines: RushLines
    ranks: list[RushRank] = Field(min_length=1)
    art: RushArt
    sound: RushSound

    @model_validator(mode="after")
    def _usual_is_on_the_menu(self) -> "RushGame":
        g = self.gran
        if g.noodle not in self.ids("noodles") or g.broth not in self.ids("broths") or not set(g.toppings) <= set(self.ids("toppings")):
            raise ValueError("gran's usual has to be on the menu")
        if [r.min for r in self.ranks] != sorted((r.min for r in self.ranks), reverse=True):
            raise ValueError("ranks go best first")
        return self

    def ids(self, shelf: str) -> list[str]:
        return [x[0] for x in getattr(self, shelf)]

    def layers(self) -> dict[str, str]:
        """What goes into the bowl, drawn over it: b-<broth>, n-<noodle>, t-<topping>."""
        art = self.art.bowl.rsplit("/", 1)[0]
        return {f"{p}-{i}": f"{art}/{p}-{i}.png" for p, shelf in (("b", "broths"), ("n", "noodles"), ("t", "toppings")) for i in self.ids(shelf)}

    def bins(self) -> dict[str, str]:
        art = self.art.bowl.rsplit("/", 1)[0]
        return {i: f"{art}/bin-{i}.png" for shelf in ("noodles", "broths", "toppings") for i in self.ids(shelf)}


LOOK_PARTS = {"spoiler": 5, "stripes": 5, "wheels": 4, "topper": 4, "face": 5, "paint": 4, "lights": 3}  # how many of each (draw.js)


class RaceLook(Strict):
    """A bot's parts, each a place in its list on the prep screen."""

    spoiler: int = 0
    stripes: int = 0
    wheels: int = 0
    topper: int = 0
    face: int = 0
    paint: int = 0
    lights: int = 0

    @model_validator(mode="after")
    def _in_range(self) -> "RaceLook":
        for k, n in LOOK_PARTS.items():
            if not 0 <= getattr(self, k) < n:
                raise ValueError(f"{k} is 0 to {n - 1}")
        return self


class RaceLaps(Strict):
    race: int
    final: int


class RaceCrewBot(Strict):
    name: str
    num: str
    color: str


class RaceTune(Strict):
    name: str
    grip: float
    from_: int = Field(0, alias="from")  # the lowest total that gets it


class RaceRev(Strict):
    name: str
    launch: float
    below: float | None = None  # the needle under this; the last band has none


class RaceHouse(Strict):
    name: str
    color: str
    look: RaceLook


class RaceStats(Strict):
    grip: float
    fuel: float
    launch: float


class RaceChamp(RaceStats):
    name: str
    color: str
    portrait: str


class RaceEffect(Strict):
    fuel: float = 1.0
    grip: float = 0.0
    chaos: bool = False
    stink: bool = False


class RaceFuel(Strict):
    name: str
    line: str
    fx: str = "none"


class RaceSong(Strict):
    file: str
    bars: int
    bpm: float

    @property
    def length(self) -> float:
        """Seconds: the file is exactly one loop, bars of 4/4."""
        return self.bars * 4 * 60 / self.bpm


class RaceMusic(Strict):
    grid: RaceSong
    race: RaceSong
    final: RaceSong


class RaceSound(Strict):
    dir: str
    volume: float
    music_volume: float
    music: RaceMusic
    effects: list[str]
    soundboard: dict[str, str]  # a cue -> the soundboard sound it plays

    def file(self, name: str) -> str:
        return f"{self.dir}/{name}.flac"

    def files(self) -> list[str]:
        return [self.file(n) for n in self.effects] + [self.file(s.file) for s in (self.music.grid, self.music.race, self.music.final)]


class RaceGame(Strict):
    """Bot bay racing (content/race.yaml): the prep's ladders, the grid's other bots, what fuel does, and the sound."""

    map: str  # the Bot bays by day: the race is drawn over a slice of it
    laps: RaceLaps
    lead: float
    intro: float
    hold: float
    crew: dict[str, RaceCrewBot]
    look: RaceLook
    tunes: list[RaceTune] = Field(min_length=1)
    revs: list[RaceRev] = Field(min_length=1)
    house: list[RaceHouse] = Field(min_length=4)
    house_bot: RaceStats
    csat: RaceChamp
    effects: dict[str, RaceEffect]
    fallback: RaceFuel
    fuel: dict[str, RaceFuel]
    sound: RaceSound

    @model_validator(mode="after")
    def _ladders(self) -> "RaceGame":
        if [t.from_ for t in self.tunes] != sorted(t.from_ for t in self.tunes):
            raise ValueError("tunes go worst first")
        if any(r.below is None for r in self.revs[:-1]) or self.revs[-1].below is not None:
            raise ValueError("every rev band but the last has `below`")
        if "none" not in self.fuel:
            raise ValueError("fuel needs `none`, for burning nothing")
        if bad := {f.fx for f in self.fuel.values()} - set(self.effects):
            raise ValueError(f"unknown effects {sorted(bad)}")
        return self

    def tune(self, dice: list[int]) -> int:
        """Which rung of the tune ladder a roll lands on. A natural 1 is the bottom rung, whatever it adds up to."""
        total = sum(dice)
        if dice and dice[0] == 1:
            return 0
        return max(i for i, t in enumerate(self.tunes) if total >= t.from_)

    def rev(self, level: float) -> RaceRev:
        return next(r for r in self.revs if r.below is None or level < r.below)

    def fuel_of(self, item: str) -> RaceFuel:
        return self.fuel.get(item, self.fallback)


class SlotsGame(Strict):
    """The slot machines' rules (content/slots.yaml). A pull never pays; standing up pays back what you lost, by how
    many of the crew stand in the same few seconds."""

    seats: int
    pull: int
    currency: str
    window: float
    near_percent: int
    paid_back: list[int]  # percent of what you lost, by how many stood at once, short of every seat
    jackpot: int  # the flood: what each machine pays when every seat stands at once
    flood_seconds: float
    near_line: str
    miss_lines: list[str]
    out_text: str
    audit: list[str] = []
    art: SlotsArt

    @model_validator(mode="after")
    def _one_rate_per_seat(self) -> "SlotsGame":
        if len(self.paid_back) != self.seats - 1:
            raise ValueError("slots: paid_back needs one rate for each count of standing short of every seat")
        return self


class PresetToken(Strict):
    id: str | None = None
    kind: Literal["crew", "npc"]
    ref: str
    map: str
    at: Vec3
    hidden: bool = False


class PresetItem(Strict):
    item: str
    count: int = Field(ge=0, le=COUNT_MAX)


class MapState(Strict):
    mood: str
    switches: dict[str, int] = {}
    shown: list[str] = []  # objects players can see and inspect


class Vitals(Strict):
    hp: int  # 0 up to the character's health
    entropy: int = 2


class MaxAdjust(Strict):
    """What the GM added to (or took off) a character's maximums by hand, on top of their sheet and their chrome."""

    health: int = 0
    entropy: int = 0


class MapGroupEntry(Strict):
    map: str
    under: int = Field(default=0, ge=0, le=2)  # how far it's tucked under the map above it (the vault, under the Secure floor)


class MapGroup(Strict):
    """One heading in the GM's map picker, with its maps in the order they're listed."""

    title: str
    maps: list[str | MapGroupEntry]

    def entries(self) -> list[MapGroupEntry]:
        return [MapGroupEntry(map=m) if isinstance(m, str) else m for m in self.maps]


class Preset(Strict):
    """A whole-table arrangement the GM can load: positions, moods, vitals, inventories."""

    id: str
    name: str
    act: str = ""  # the heading it's under on the GM's Acts page
    blurb: str = ""  # one line under its picture there
    card: str | None = None  # its picture there
    default: bool = False
    party_map: str
    maps: dict[str, MapState] = {}
    tokens: list[PresetToken] = []
    vitals: dict[str, Vitals] = {}  # missing crew get their full health and 2 Entropy
    inventory: dict[str, list[str | PresetItem]] = {}  # holder -> item ids, or {item, count} for counted items
    codex: list[str] = []  # Codex entries unlocked for the crew ("entry"), and locked blocks ("entry/block")
    station: list[str] = []  # places lit on the Station; the party map and the crew's maps are added


class ScenarioStep(Strict):
    type: str  # a GM command, run after the world is loaded
    args: dict = {}


class Scenario(Preset):
    """A setup to test from: only the sandbox's Bench can load one."""

    note: str = ""
    after: list[ScenarioStep] = []


# ---------------------------------------------------------------- state


class TokenState(Strict):
    kind: Literal["crew", "npc"]
    ref: str
    map: str
    at: Vec3
    hidden: bool = False
    hp: int | None = None  # NPCs: health left once hurt (None: full). It stays after a fight: a hurt guard stays hurt


class Fight(Strict):
    """A fight on one map (M8). The GM picks who's in it, and everyone's Reflex, rolled once when it starts, sets the
    turn order. The app never knows the number to beat or who attacks whom."""

    order: list[str]  # token ids, first to last
    rolled: list[str] = []  # the order the GM picked them in: the strip shows them so while the dice land, then sorts
    ini: dict[str, int] = {}  # each fighter's Reflex total
    joined: dict[str, float] = {}  # server time each fighter's dice were rolled, for the landing on every screen
    turn: int = 0  # index into order
    round: int = 1
    started: float = 0.0


class InvEntry(Strict):
    uid: str
    item: str
    count: int | None = None  # counted items only
    new: bool = False  # handed over and not yet looked at by its holder


class RollState(Strict):
    """One roll, from the moment the dice are rolled (on the server) until the roller closes their roll screen.

    The roller's screen gets every die at once to play the animation; everyone else learns them as they
    land there (`shown`), so the result appears on the token and in the crew rail at the same moment.
    """

    id: str
    by: str  # the seat that rolled: a character id, or "gm"
    char: str | None = None  # crew rolls: whose Entropy a push spends
    token: str | None = None  # GM rolls: the NPC token it belongs to (None: just a die)
    handle: str  # the name in the roll screen's terminal prompt
    stat: str | None  # body..empathy: the look and colour. None: "just a die", which has no stat
    entry: str | None = None  # the skill or chrome picked, if any
    sides: int
    bonus: int = 0
    dice: list[int]
    seed: int  # the animation's randomness, so a reload paints the same scene
    insult: str | None = None  # natural 1 only
    hidden: bool = False  # GM rolls only: Secret. Players and the TV never hear of it
    sealed: bool = False  # GM rolls only: Hidden or Someone, or a Hidden "just a die". Everyone sees it happen, nobody but the GM sees how it came out
    god: bool = False  # GM rolls only: the whole-screen God roll (Round 17)
    shown: int = 0  # dice that have landed on the roller's screen
    pushes: int = 0
    pushed: int = 0  # total added by pushes
    failed: bool = False  # the GM called it a failure (a natural 1 always is): a skill's downside shows on the TV
    open: bool = True
    started: float = 0.0  # server time, for the sweeper


CAMERAS = ("crew", "follow", "roller")  # the TV's camera: the whole crew, one of them, or cut to whoever rolls
CAMERA_ZOOM_MAX = 4  # how many steps the GM can zoom the TV's shot each way
CAMERA_PAN_MAX = 30  # and move it, each way
# The GM's standing look for the TV, in percent: how close its shots sit (crew and follow; not the cut to a roller) and
# how big the chips stand on it. Set live from GM › Run, kept in the save, and untouched by presets.
TV_ZOOM = (60, 200, 115)  # least, most, default
TV_CHIPS = (50, 200, 100)


class Sound(Strict):
    """One clip on the GM's soundboard."""

    id: str
    name: str
    file: str  # under assets/


class SoundCategory(Strict):
    """One button on the GM's top bar, and the sounds it opens."""

    id: str
    name: str
    sounds: list[Sound] = Field(min_length=1)


class Flare(Sound):
    """One of the deck's three big buttons."""

    tone: Literal["good", "great", "bad"] = "good"  # the colour of its dot


class Track(Strict):
    """A piece of music on the deck. Its file is a FLAC that ends exactly where the loop does."""

    id: str
    name: str
    file: str  # under assets/
    length: float = Field(gt=0)  # seconds: the file's length, to the sample
    loop_from: float = Field(default=0, ge=0)  # seconds: where it goes back to. Past 0, what's before it is an opening, played once

    @model_validator(mode="after")
    def _loops(self) -> "Track":
        if self.loop_from >= self.length:
            raise ValueError(f"{self.id}: loop_from has to be inside the track")
        return self


class MusicGroup(Strict):
    """A row of tracks on the deck, under one heading."""

    id: str
    name: str
    fight: bool = False  # its tracks are offered in "Who's in the fight"
    tracks: list[Track] = Field(min_length=1)


# The moments that make a sound by themselves. commands._sound_follows decides when each one plays.
AUTO_SOUNDS = (
    "fight_start", "fight_won", "crew_hit", "crew_down", "npc_hit", "npc_down", "machine_hit", "machine_down", "healed",
    "item_found", "item_taken", "credits_gained", "credits_spent", "entropy_gained", "entropy_spent", "arrive",
)  # fmt: skip


class SoundDeck(Strict):
    """content/soundboard.yaml: everything the GM plays on the TV by hand, and the sounds that play by themselves."""

    music: list[MusicGroup] = []
    flares: list[Flare] = []
    auto: dict[str, str] = {}  # a moment (one of AUTO_SOUNDS) -> its file. A moment left out is silent
    pads: list[SoundCategory] = []

    @field_validator("auto")
    @classmethod
    def _moments(cls, v: dict[str, str]) -> dict[str, str]:
        unknown = sorted(set(v) - set(AUTO_SOUNDS))
        if unknown:
            raise ValueError(f"auto: nothing plays {unknown}; the moments are {list(AUTO_SOUNDS)}")
        return v

    @property
    def tracks(self) -> dict[str, Track]:
        return {t.id: t for g in self.music for t in g.tracks}

    def every_sound(self) -> list[Sound]:
        """Pads, flares and the automatic ones, each a clip the TV can be told to play."""
        auto = [Sound(id=k, name=k, file=f) for k, f in self.auto.items()]
        return [s for c in self.pads for s in c.sounds] + list(self.flares) + auto


VOLUME_MAX = 10  # the deck's music volume goes 0..10
VOLUME_DEFAULT = 8
# The deck's mix: one more slider per kind of sound, under the master. A channel not set is at VOLUME_MAX.
MIX_CHANNELS = ("music", "films", "effects", "rolls", "minigames")


class SoundPlayed(Strict):
    """A sound for the TV: a press on the deck, or one that plays by itself. It plays at `at` (server time), which can
    be a moment ahead. The TV plays each one it hasn't played."""

    id: str
    at: float


class MusicState(Strict):
    """The track the TV is looping. Its first bar was, or will be, at `at` (server time)."""

    track: str
    at: float
    fade: float = 1.5  # seconds it takes to come in
    fight: str | None = None  # the map whose fight brought it on: when that fight ends, `back` returns
    back: str | None = None  # what was playing before the fight, if anything


class FilmState(Strict):
    """A film playing now: every screen that plays it starts it at `at` (server time) and stops at `ends`."""

    cue: str
    at: float
    ends: float


class BurnState(Strict):
    """A Burn's film playing now, on the same screens a cutscene plays on, from `at` to `ends` (server time)."""

    char: str
    cut: str
    at: float
    ends: float


class NpcBurnState(Strict):
    """An NPC's Burn film playing now, on the TV only, from `at` to `ends` (server time)."""

    npc: str
    burn: str
    at: float
    ends: float


class OpeningState(Strict):
    """The opening is on: the TV loops and players are held on the black hole until it ends. Times are the server's."""

    loop_at: float  # the music loop's start: every position in the loop is counted from here
    film_at: float | None = None  # the film starts here, on a beat of the loop. Once it's set it can't be stopped
    ends: float | None = None


class FloodState(Strict):
    """Everyone stood at once: the machines pay out, big on the TV."""

    at: float
    ends: float
    paid: list[int]  # what each machine paid


class RunStep(Strict):
    """One row of the GM's run sheet: a film (a cue's id, or `opening`) or a scene (a preset's id)."""

    film: str | None = None
    scene: str | None = None

    @model_validator(mode="after")
    def _one(self) -> "RunStep":
        if bool(self.film) == bool(self.scene):
            raise ValueError("a run sheet step is a film or a scene")
        return self

    @property
    def id(self) -> str:
        return f"film:{self.film}" if self.film else f"scene:{self.scene}"


class RunNote(Strict):
    """One line of the GM's Notes page: who or what, where, and the thing not to forget."""

    name: str
    at: str | None = None
    text: str


class RunNotes(Strict):
    title: str
    lines: list[RunNote] = Field(min_length=1)


class RunAct(Strict):
    act: str
    steps: list[RunStep]
    notes: list[RunNotes] = []  # GM › Notes: the act's don't-forget list. Only the GM ever receives it


class StageState(Strict):
    """The TV: its camera, and the film or Burn playing now, if any."""

    camera: Literal["crew", "follow", "roller"] = "crew"
    follow: str | None = None  # a character, for the "follow" camera
    zoom: int = 0  # the GM's nudge to the shot, in steps closer (or further, below 0)
    pan: tuple[int, int] = (0, 0)  # and steps off its centre, across and down
    tv_zoom: int = TV_ZOOM[2]  # the GM's standing look, in percent (TV_ZOOM, TV_CHIPS)
    tv_chips: int = TV_CHIPS[2]
    film: FilmState | None = None
    opening: OpeningState | None = None
    burn: BurnState | None = None
    npc_burn: NpcBurnState | None = None  # GM and TV only
    flood: FloodState | None = None
    join: bool = True  # the join card is on the TV, if the server has one, until the GM hides it
    sounds: list[SoundPlayed] = []  # the last few sounds, for the TV
    music: MusicState | None = None  # the deck's music, for the TV
    volume: int = VOLUME_DEFAULT  # and how loud, 0..VOLUME_MAX
    mix: dict[str, int] = {}  # each kind of sound's own level under it (MIX_CHANNELS), 0..VOLUME_MAX
    run_at: str | None = None  # the run sheet row the GM last pressed (a RunStep's id): "you are here"


class SlotSeat(Strict):
    """One of the crew at a machine. `lost` is what they've put in since they sat down; only the server knows it."""

    char: str
    unit: int  # which machine, from 1
    page: Literal["play", "wait", "lucky", "flood", "out"] = "play"
    lost: int = 0
    pulls: int = 0
    free: bool = False  # the next pull is the free spin
    payout: int = 0  # the last payback
    reels: list[int] = [3, 1, 2]  # where each reel stopped
    spin: int = 0  # counts pulls, so the screen knows a new one to animate
    near: bool = False
    line: str = ""


class SlotBank(Strict):
    """A row of slot machines: who's sitting at them, and the stand window, which the first stand opens."""

    seats: list[SlotSeat] = []
    until: float | None = None  # when the open stand window closes
    out: bool = False  # out of service


class OverviewState(Strict):
    """An overview the GM sent to one player. It stays until they close it (or the GM takes it back)."""

    kind: str  # the overview's id in overviews.yaml
    id: str  # this sending, so a reload or a resend starts it fresh



class RushBowl(Strict):
    """What's in the bowl on the pass: a noodle, a broth, toppings."""

    n: str | None = None
    b: str | None = None
    t: list[str] = []


class RushServe(RushBowl):
    k: int  # the cook's own count of their serves, so their screen knows which have arrived
    at: int  # ms after clocking in


class RushState(Strict):
    """A shift at Sarge's stall. The tickets come from the seed, so the serves are all that's kept; the cook's laptop,
    the TV and the server each play the shift out from them (rush.py, web/src/rush/sim.ts)."""

    char: str  # the cook
    id: str  # the overview's sending
    seed: int
    start: float | None = None  # server time they clocked in
    serves: list[RushServe] = []
    bowl: RushBowl = Field(default_factory=RushBowl)
    tally: dict | None = None  # out, wrong, lost, score, rank: set when the shift ends


class RaceRoll(Strict):
    dice: list[int]
    rung: int  # its place on the tune ladder


class RacePrep(Strict):
    """One player's bot, as they prep it on their laptop: dress, tune, fuel, rev, in that order."""

    look: RaceLook
    name: str
    num: str
    tune: RaceRoll | None = None  # the server's Tech roll
    fuel: str | None = None  # the item id burned, or "none"; the line it says is all the player ever learns
    level: float | None = None  # where the needle was when their lights went out: they're done


class RaceState(Strict):
    """A bot bay race, or the final. The players prep; when the last one revs, the TV runs the lights and the race from
    the seed (web/src/race/sim.ts), the same race on any TV, even one that reloads halfway."""

    id: str  # the overview's sending
    final: bool
    seed: int
    preps: dict[str, RacePrep]  # character -> their bot, in the crew's order
    start: float | None = None  # server time the lights come on; set when the last one revs


class GameState(Strict):
    seq: int = 0  # seq of the last applied event
    rules: int = 0  # the rules version this game is on (RULES); boot brings an older game up to date
    party_map: str = ""  # where viewers without a token on a map look
    maps: dict[str, MapState] = {}
    tokens: dict[str, TokenState] = {}
    vitals: dict[str, Vitals] = {}
    inventory: dict[str, list[InvEntry]] = {}
    chrome: dict[str, list[str]] = {}  # character -> the chrome on their sheet as a skill: item ids, in the order installed
    maxes: dict[str, MaxAdjust] = {}  # character -> what the GM changed their maximums by, by hand
    rolls: list[RollState] = Field(default_factory=list)  # open rolls, then the most recent closed ones
    seen: dict[str, list[str]] = {}  # character -> "map/object" keys they have inspected
    stage: StageState = Field(default_factory=StageState)
    codex: list[str] = []  # unlocked for the whole crew: entry ids, and "entry/block" for a locked block
    codex_read: dict[str, list[str]] = {}  # character -> the unlocked keys they've read; the rest are new to them
    station: list[str] = []  # maps lit on the Station for the crew: they've been there, or the GM showed them
    fights: dict[str, Fight] = {}  # map id -> the fight on it: one per map, so a split party can have two
    overviews: dict[str, OverviewState] = {}  # character -> the overview open on their screen, one at a time
    slots: dict[str, SlotBank] = {}  # "map/object" -> the machines there: who's seated, and whether they still work
    rush: RushState | None = None  # Sarge's rush, while it's open on the cook's screen (and so on the TV)
    race: RaceState | None = None  # Bot bay racing: from the GM sending it until the TV's result has closed
