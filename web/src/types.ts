// Mirrors server/lso/views.py: project(). Keep the two in step.
import type { Entry as RaceEntry, Look as RaceLook } from './race/sim'
import type { RushBowl, RushGame, RushServe } from './rush/sim'

export type Vec3 = [number, number, number]
export const STATS = ['body', 'reflex', 'tech', 'intel', 'cool', 'empathy'] as const
export type StatKey = (typeof STATS)[number]

export interface Me {
  seat: string
  role: 'gm' | 'player' | 'stage' // stage: the TV at the table
  char: string | null
}

export interface ListEntry {
  name: string
  kind: 'skill' | 'chrome'
  downside: string | null
  icon: string | null
  text: string // the tooltip: what it is or does
  item?: string // chrome only: which piece it is, so the GM can take it out
}

export interface CrewMember {
  id: string
  name: string
  short: string
  role: string
  portrait: string
  color: string
  stats: Record<StatKey, number>
  list: ListEntry[]
  health: number // the most health they can have
  entropy_max: number // and the most Entropy: 6, until chrome or the GM raises it
  hp: number
  entropy: number
  burn: BurnDef | null
}

/** One of a Burn's films. */
export interface BurnCut {
  id: string
  label: string
  src?: string // the TV only
  length: number
}

/** A character's signature move: 2 Entropy, no roll, and its film on the TV. Public, like the skills. */
export interface BurnDef {
  name: string
  when: string
  text: string
  icon: string
  color: string
  react: 'roll' | 'hurt' | null // its row pulses after a die lands (Recount) or one of the others is hurt (Not them)
  cuts: BurnCut[]
}

/** A Burn's film playing now. `src` only reaches the screens that play it. */
export interface BurnView {
  char: string
  name: string
  color: string
  at: number
  ends: number
  src?: string // the TV only
}

/** One of an NPC's Burns (Lucan's). GM only: players never learn it exists until its film plays on the TV. */
export interface NpcBurnDef {
  id: string
  name: string
  text: string
  length: number // seconds
}

/** An NPC's Burn playing now. Only the GM and the TV get it. */
export interface NpcBurnView {
  npc: string
  burn: string
  name: string
  at: number
  ends: number
  src?: string // the TV only
}

export type Hum = 'bar' | 'street' | 'none' | 'beat'

export interface MoodDef {
  id: string
  label: string
  base: string
  glow: string | null
  hum: Hum // how this mood's glow flickers
}

export interface SwitchDef {
  id: string
  label: string
  type: 'bool' | 'level'
  max: number
  moods: string[]
}

export interface OverlayDef {
  id: string
  src: string
  layer: 'patch'
  mood: string
  switch: string
  value: number
}

/** A small piece of art set into the map (the black hole moving in the Promenade's window), placed as its board places it. */
export interface DecalDef {
  id: string
  src: string
  box: [number, number]
  matrix: [number, number, number, number, number, number]
  img: [number, number, number, number]
  filter: string | null
  moods: string[]
  opacity: Record<string, number> // when set, its opacity in each mood (missing: hidden)
  over: boolean // drawn over the glow
  blend: string | null
  clip: string | null
  pixelated: boolean
  fade: number // seconds
}

/** The Terminal room's wall screen: two clocks and the station's events, driven by two level switches. */
export interface FeedDef {
  box: [number, number]
  matrix: [number, number, number, number, number, number]
  title: string
  minutes: string
  factor: number
  events: string
  lines: string[]
}

/** A labelled point from the map's Key board ("what's where"). GM only. */
export interface PinDef {
  k: string
  label: string
  at: Vec3
}

/** Something that moves by itself on a map: a light, steam or dust (content/maps/*.yaml `ambient:`, map/Ambient.tsx). In display px. */
export interface AmbientDef {
  kind: 'glow' | 'steam' | 'dust'
  at: [number, number] | null
  points: [number, number][]
  step: number
  size: [number, number]
  color: string
  beat: 'ember' | 'stutter' | 'slow' | 'screen' | 'blink' | 'charge' | 'candle' | 'twinkle'
  blend: 'screen' | 'tint'
  box: [number, number, number, number] | null
  count: number
  moods: string[]
}

/** The station's four states, the maps that follow them, and the state those maps are all in (null when a preset left them apart). */
export interface StationMood {
  states: { id: string; label: string }[]
  maps: string[]
  state: string | null
}

export interface MapView {
  id: string
  name: string
  subtitle: string
  description: string
  display: [number, number]
  origin: [number, number]
  hum: Hum
  order: number // where it comes in the GM's lists: the order the story reaches it
  moods: MoodDef[]
  switches: SwitchDef[]
  overlays: OverlayDef[]
  decals: DecalDef[]
  ambient?: AmbientDef[]
  feed: FeedDef | null
  mood: string
  values: Record<string, number>
  objects: MapObject[]
  pins?: PinDef[] // GM only
  arrive?: boolean // GM only: the crew can be sent here
}

/** Something in the world to inspect. Players get only what the GM has revealed. */
export interface MapObject {
  id: string
  name: string
  at: Vec3
  text: string
  closeup: [number, number] | null // centre of the card's close-up, in display px
  codex: string | null
  seen?: boolean // players: they've looked at it
  shown?: boolean // GM only: players can see it
  game?: SlotsCard // something to sit down and play
}

/** How a slot machine's card reads: anyone who can see it knows how full it is, and no more. */
export interface SlotsCard {
  kind: 'slots'
  seats: number
  taken: number
  pull: number // credits a pull
  out: boolean // out of service
}

/** The machine this player is sitting at. Nobody else gets this; what they've lost stays on the server. */
export interface SlotView {
  unit: number
  page: 'play' | 'wait' | 'lucky' | 'flood' | 'out'
  pulls: number
  free: boolean
  payout: number
  reels: number[]
  spin: number // counts pulls: a new number is a new pull to animate
  near: boolean
  line: string
  pull: number
  window: number // seconds of the stand window
  until: number | null // when it closes, on the server's clock
  art: Record<'lit_a' | 'lit_b' | 'dark' | 'crank_up' | 'crank_mid' | 'crank_down' | 'reel' | 'coin', string>
  audit: { paid_back: number[]; jackpot: number; window: number } | null // whoever can audit the machines
}

/** The TV only: the flood, while it's on. */
export interface FloodView {
  at: number
  ends: number
  paid: number[]
  art: Record<'lit_a' | 'lit_b' | 'crank_up' | 'coin', string>
}

export interface TokenView {
  id: string
  kind: 'crew' | 'npc'
  ref: string
  map: string
  at: Vec3
  name: string
  role: string
  portrait: string
  color: string
  mood: string
  note: string
  codex: string | null
  size?: number // NPCs: the spider mech is a double-size token
  hidden?: boolean // GM only
  gm_note?: string // GM only
  stats?: Record<StatKey, number> // GM only, NPCs: the die for each stat
  hp?: number // GM only, NPCs: their health, in or out of a fight
  health?: number // GM only, NPCs
  burns?: NpcBurnDef[] // GM only, NPCs: Lucan's Burns
}

export interface Item {
  id: string
  name: string
  icon: string
  kind: 'gear' | 'weapon' | 'tool' | 'cash' | 'key' | 'note' | 'audio'
  text: string // the tooltip; only its holder and the GM get it
  counted: boolean // credits: one entry holding an amount
  codex: string | null
  // GM only: how the pickers sort it
  shelf?: string | null // its group; chrome has none
  chrome?: 'clinic' | 'cart' | 'both' | null // chrome, and the shop that sells it ('both': the Sato brothers' gift)
  raises?: 'health' | 'entropy' | null // chrome that's held, and adds 1 to that maximum
}

/** One group in the GM's item pickers. `draw`: it has a Draw button. */
export interface Shelf {
  id: string
  name: string
  draw: boolean
}

export interface InvEntry {
  uid: string
  item: Item
  count: number | null // counted items only
  new: boolean // handed over and not yet looked at by its holder
}

export interface RosterNpc {
  id: string
  name: string
  role: string
  group: string
  portrait: string
  color: string
}

export type RollPhase = 'roll' | 'boom' | 'seal' | 'land' | 'nat1' | 'push'

/** A roll as this viewer may see it. Others get the dice only as they land on the roller's screen. */
export interface RollView {
  id: string
  by: string // the seat that rolled
  char: string | null // crew rolls
  token: string | null // its token on this viewer's map, if they can see it. No token and a stat: "Someone"
  stat: StatKey | null // null: the GM's "just a die", which has no stat
  sides: number
  phase: RollPhase
  open: boolean
  pushes: number
  pushed: number
  failed: boolean // the GM called it a failure, or it's a natural 1: a skill's downside shows on the TV
  sealed: boolean // this viewer never gets to know how it came out (Hidden, Someone, or God for an NPC they can't see)
  god: boolean // the whole-screen God roll
  started: number // server time, in seconds
  entry?: string | null // the skill or chrome it used
  value?: number // once landed
  count?: number // dice it took
  chain?: number // what the dice before the last one came to, when it exploded
  insult?: string | null // a natural 1, once it has landed
  tag?: string // the GM only: what their own roll shows on their banner (GOD, SECRET, HIDDEN, SOMEONE)
  // the roller and the GM only:
  dice?: number[]
  bonus?: number
  seed?: number
  handle?: string
  shown?: number
  hidden?: boolean
}

export type Camera = 'crew' | 'follow' | 'roller'

/** A film playing now. Times are the server's, in seconds. `src` only reaches the TV. */
export interface FilmView {
  at: number // it starts here
  ends: number
  src?: string
  cue?: string // GM only
  name?: string // GM only
  loop?: string // a player only: the waiting loop, which their laptop shows meanwhile
  still?: string // a player only
}

/** The opening, while it's on. Times are the server's, in seconds. The files only reach the TV. */
export interface OpeningView {
  loop_at: number
  film_at: number | null // set once the GM has pressed Play
  ends: number | null
  loop?: string
  film?: string
  audio?: string
  still?: string
}

export interface CueView {
  id: string
  name: string
  act: string // the heading it sits under
  sub: string
  ends: string
  still: string | null
  length: number | null
  ready: boolean // its film is made
  then?: string | null // a preset the film brings with it, loaded as it starts
}

/** One row of the GM's Run sheet: a film (a cue's id, or `opening`) or a scene (a preset's id). */
export interface RunStepView {
  id: string
  kind: 'film' | 'scene'
  ref: string
}

/** GM › Notes: one group of an act's don't-forget list (content/runsheet.yaml, `notes:`). */
export interface RunNotesView {
  title: string
  lines: { name: string; at: string | null; text: string }[]
}

/** The join card: only the TV and the GM get it, and only when the server has one. */
export interface JoinView {
  show: boolean // on the TV
  url: string
  fallback: string
  ssid?: string
  password?: string
}

/** Where an act can start, on the GM's Acts page. */
export interface PresetCard {
  id: string
  name: string
  act: string
  blurb: string
  card: string | null
}

/** One tab of pads on the Sound deck. */
export interface SoundCategory {
  id: string
  name: string
  sounds: { id: string; name: string }[]
}

/** The GM's Sound deck: names only. Everything on it plays on the TV. */
export interface DeckView {
  music: { id: string; name: string; fight: boolean; tracks: { id: string; name: string }[] }[] // `fight`: offered in "Who's in the fight"
  flares: { id: string; name: string; tone: 'good' | 'great' | 'bad' }[]
  pads: SoundCategory[]
}

/** The deck's music. The GM gets what's on and how loud; the TV also when its first bar is and how it comes in. */
export interface MusicView {
  track: string | null
  volume: number // 0..10
  at?: number // server time (s) of its first bar, which can be a moment ahead
  fade?: number // seconds it takes to come in
}

/** The deck's mix: each kind of sound's own level (0..10), under the master `MusicView.volume`. */
export type MixChannel = 'music' | 'films' | 'effects' | 'rolls' | 'minigames'

export interface SoundPlayed {
  id: string
  at: number // server time, in seconds
}

export interface StageView {
  camera: Camera
  follow: string | null
  zoom?: number // the TV and the GM: the GM's nudge to the shot, in steps
  pan?: [number, number]
  look?: { zoom: number; chips: number } // the TV and the GM: the GM's standing zoom and chip size, in percent
  film: FilmView | null
  opening?: OpeningView | null // the TV and the GM
  opening_film?: { name: string; sub: string; still: string; length: number } // GM only
  run?: { acts: { act: string; steps: RunStepView[]; notes: RunNotesView[] }[]; at: string | null } // GM only: the Run sheet with each act's don't-forget list, and the row last pressed
  held?: { loop: string; still: string; rolling?: boolean } // a player only: the opening is on. Their own Codex page, then once Play is pressed (rolling) the waiting loop
  burn: BurnView | null
  npc_burn?: NpcBurnView // the GM and the TV only: an NPC's Burn playing now
  npc_burn_films?: string[] // the TV only: every NPC Burn film, fetched ahead
  tv?: boolean // GM only: the TV is connected
  cues?: CueView[] // GM only
  films?: string[] // the TV only: every film, fetched ahead
  deck?: DeckView // GM only
  music?: MusicView // the GM and the TV
  mix?: Record<MixChannel, number> // the GM and the TV
  music_files?: Record<string, { src: string; loop_from: number }> // the TV only: every track by id
  sound_files?: Record<string, string> // the TV only: every sound by id, fetched ahead
  sounds?: SoundPlayed[] // the TV only: the last few sounds, each to play at its `at`
  flood?: FloodView // the TV only
  join?: JoinView
}

/** Someone in a fight (M8). An NPC's health is sent only here, while it's in a fight. */
export interface Fighter {
  token: string
  kind: 'crew' | 'npc'
  ref: string
  name: string
  portrait: string
  color: string
  hp: number
  health: number
  ini?: number // the Reflex total, shown only while the dice land
  joined?: number // server time (s) this fighter's dice were rolled
}

/**
 * A fight on one map, fighters in turn order. The GM gets every fight, a player the one on their map, the TV every
 * fight.
 */
export interface FightView {
  map: string
  name: string
  fighters: Fighter[]
  round?: number
  now?: string | null // whose turn: a token id (null when that token is hidden from this viewer)
  rolled?: string[] // the order the GM picked them in, which the strip shows while the dice land
  started?: number // server time (s)
}

export interface View {
  me: Me
  party_map: string
  crew: CrewMember[]
  maps: Record<string, MapView>
  tokens: Record<string, TokenView>
  inventory: Record<string, InvEntry[]>
  rolls: RollView[]
  stage: StageView
  codex: CodexView | null
  station: StationView | null
  fights: FightView[]
  roster?: RosterNpc[] // GM only
  presets?: PresetCard[] // GM only
  items?: Item[] // GM only: the catalogue, for giving
  shelves?: Shelf[] // GM only: the groups it's sorted into
  overview: OverviewView | null // the overview open on this player's screen; never anyone else's
  slots: SlotView | null // the slot machine this player is sitting at
  rush: RushView | null // Sarge's rush: the cook's and the TV's, nobody else's
  race: RacePrepView | RaceTvView | null // Bot bay racing: a racer's own prep, or the TV's whole race; nobody else's
  overviews?: { games: { id: string; name: string; one?: boolean }[]; open: Record<string, { kind: string; id: string }> } // GM only
  station_mood?: StationMood // GM only: the one Day / Night / Alert / Occupied control and the maps that follow it
  map_groups?: MapGroup[] // GM only: how the map picker lays out the station
  bench?: BenchView // GM only, and only in the sandbox
}

/** One heading in the GM's map picker. `under` tucks a map beneath the one above it. */
export interface MapGroup {
  title: string
  maps: { id: string; under: number }[]
}

export type BenchDice = 'random' | 'one' | 'boom' | 'boom2'

export interface BenchMoment {
  id: number
  name: string
  at: number // server time, in seconds
}

/** The sandbox's Bench. The real table has none of this. */
export interface BenchView {
  dice: BenchDice
  tv: boolean
  scenarios: { id: string; name: string; note: string }[]
  start: BenchMoment[]
  kept: BenchMoment[]
  history: BenchMoment[]
}

/** A survey answer, or the device's page. Scores in bad points; more than `limit` gets you sent in. */
export interface SurveyOption {
  id: string
  label: string
  points: number
  sends: boolean // this answer alone sends you in
}

export interface SurveyQuestion {
  id: string
  kind: 'stars' | 'one' | 'many' | 'text'
  text: string
  header: string
  hint: string
  options: SurveyOption[]
  stars_points: number[] // one star .. five stars
  flag: string[] // text: words that cost `points`; "wait*" matches any ending
  points: number
}

export interface SurveyEnding {
  title: string[]
  line: string
  text: string
  status: string
  button: string
  toast: string
}

export interface Survey {
  intro: { header: string; title: string[]; stat: string; value: string; text: string; begin: string; decline: string }
  questions: SurveyQuestion[]
  limit: number
  busy: string
  busy_text: string
  fine: SurveyEnding
  sent: SurveyEnding
  later: SurveyEnding | null
}

/** Mini-golf's switches. The game plays out on the player's screen. */
export interface GolfGreen {
  header: string
  well: 'off' | 'gentle' | 'strong' // how hard the green pulls toward the cup
  sweeper: boolean
  turnstile: boolean
  curve: boolean
}

interface OverviewBase {
  id: string // this sending
  kind: string
  name: string
  mask: string | null
  tint: 'amber' | 'violet' | 'paper'
  burns: boolean
}

/** A survey on a device over the map, with a live screen in its face. */
export interface SurveyOverview extends OverviewBase {
  device: string
  screen: [number, number, number, number] // left, top, width, height in the device's 900 x 900 box
  survey: Survey
  golf: null
  rush?: false
  race?: null
}

export interface GolfOverview extends OverviewBase {
  device: null
  screen: null
  survey: null
  golf: GolfGreen
  rush?: false
  race?: null
}

/** Sarge's rush: the shift itself is `View.rush`, which the TV gets too. */
export interface RushOverview extends OverviewBase {
  device: null
  screen: null
  survey: null
  golf: null
  rush: true
  race?: null
}

/** Bot bay racing: the prep is `View.race`. */
export interface RaceOverview extends OverviewBase {
  device: null
  screen: null
  survey: null
  golf: null
  rush?: false
  race: 'race' | 'final'
}

/** An overview the GM sent to this player. */
export type OverviewView = SurveyOverview | GolfOverview | RushOverview | RaceOverview

/** Bot bay racing, for a racer: their own bot as they prep it. The line their fuel said, never what it does. */
export interface RacePrepView {
  id: string
  final: boolean
  color: string
  look: RaceLook
  name: string
  num: string
  die: number // their Tech die, which the tune rolls
  tune: { dice: number[]; total: number; name: string; bad: boolean } | null
  fuel: { item: string; name: string; line: string } | null // item "none": burned nothing
  done: boolean // revved: the TV has it from here
  rev: string | null
  revs: { name: string; below: number | null }[]
  names: Record<string, string> // item id -> its name on the fuel screen
  none: string
}

/** Bot bay racing, for the TV: the whole grid and the seed, so it runs the race itself (race/sim.ts). */
export interface RaceTvView {
  id: string
  final: boolean
  seed: number
  start: number | null // server time (s) the lights come on; null while they prep
  laps: number
  intro: number // the final: CSAT-1 rolls in this long before the lights
  hold: number // the result stays this long
  entries: RaceEntry[]
  map: string
  csat: string
  sound: { volume: number; music_volume: number; files: Record<string, string>; music: Record<'grid' | 'race' | 'final', { src: string; length: number }> }
}

/** Sarge's rush, for the cook and the TV: each plays the shift out from the seed and the serves (rush/sim.ts). */
export interface RushView {
  id: string
  seed: number
  start: number | null // server time (s) the cook clocked in
  serves: RushServe[]
  bowl: RushBowl // on the pass, as the cook builds it
  tally: { out: number; wrong: number; lost: number; score: number; rank: string } | null
  game: RushGame
  art: { sarge: string; sarge_red: string; bowl: string; layers: Record<string, string>; bins: Record<string, string> }
  sound?: RushSoundView // the TV only
}

export interface RushSoundView {
  files: Record<string, string>
  effects: string[]
  barks: string[]
  volume: number
  bark: number
  bark_ok: number
  bark_delay: number
  rank_delay: number
  music_volume: number
  music: Record<'shift' | 'rush', { file: string; length: number }>
}

export type CodexSec = 'chars' | 'items' | 'world' | 'lore' | 'rules'

/** How a picture sits on its card and page, as the Codex boards place it. */
export interface CodexArt {
  src: string
  kind: 'bust' | 'icon' | 'crop'
  px: number // the source's width
  cx: number // the x to centre on
  y0: number // the source y at the card's top
  my: number // See also's top
  k: number // the card's zoom
  km: number // See also's zoom
  pos: string // the page's object-position
  z: number // the page's zoom
}

export interface CodexTile {
  src: string
  l: number
  t: number
  w: number
}

export interface CodexSectionView {
  id: CodexSec
  name: string
  short: string
  tiles: CodexTile[]
  strip: CodexTile[]
  count: number
  new: number
}

export interface CodexEntryView {
  id: string
  sec: CodexSec
  name: string
  role: string
  label: string
  sub: string
  art: CodexArt
  lead: string
  quote: string
  blocks: { id: string; h: string; text: string; new?: boolean; locked?: boolean; unlocked?: boolean }[]
  rows_label: string
  rows: { icon: string | null; n: string; d: string }[]
  facts: [string, string][]
  shots_label: string
  shots: { src: string; cap: string; pos: string }[]
  see: { id: string; name: string; art: CodexArt }[]
  crew: {
    id: string
    stats: Record<StatKey, number>
    health: number
    color: string
    skills: { icon: string | null; name: string; text: string; downside: string | null }[]
    burn: { name: string; when: string; text: string; icon: string } | null
  } | null
  npc: { mood: string } | null
  private: { who: string; parts: { h: string; text: string }[] } | null // a crew page's brief: only its own player, and the GM, ever get it
  new?: boolean // players: not read yet
  unlocked?: boolean // GM only
}

/** The Codex as this viewer may read it: players get only unlocked entries and blocks. The TV gets none. */
export interface CodexView {
  sections: CodexSectionView[]
  entries: CodexEntryView[]
}

/** One place on the Station's cross-section. A dark one (`lit` false) has no overlay or preview for players. */
export interface StationPlaceView {
  id: string // its map
  name: string
  where: string
  blurb: string
  tags: { x: number; y: number; text: string }[]
  chip: [number, number]
  hots: [number, number, number, number][]
  lit: boolean
  overlay: string | null
  preview: string | null
}

export interface StationView {
  art: string
  hole: string
  labels: { x: number; y: number; text: string }[]
  places: StationPlaceView[]
  crew: { char: string; map: string; hidden?: boolean }[]
}

export interface Ack {
  id: string | null
  ok: boolean
  code?: string
  error?: string
}

export type ServerFrame =
  | { t: 'view'; v: number; now?: number; view: View }
  | { t: 'drag'; token: string; at: Vec3; by: string }
  | ({ t: 'ack' } & Ack)
  | { t: 'pong'; now?: number }
