import { useEffect, useLayoutEffect, useRef, useState } from 'react'
import { proj } from '../lib/proj'
import { hpRing, plainRing, ring } from '../lib/ring'
import { fighterIn, turnNow } from '../fight/fights'
import { useLanding } from '../fight/Strip'
import { TvFights } from '../fight/TvFights'
import { ChipFx } from '../fx/ChipFx'
import { MapLayers } from '../map/MapLayers'
import { serverClock } from '../net/clock'
import { Banners, usePlates } from '../roll/Banner'
import { RollStage } from '../roll/RollStage'
import { RollSound } from '../roll/sound'
import { RingPortrait } from '../shell/RingPortrait'
import { TvFlood } from '../slots/TvFlood'
import { TvRush } from '../rush/Rush'
import { TvRace } from '../race/RaceTv'
import { useGame } from '../store/game'
import type { MapView, TokenView, Vec3, View } from '../types'
import { Downside } from './Downside'
import { BurnFilms, FilmPlayer } from './Film'
import { JoinCard } from './JoinCard'
import { ArrivalShade, useArrival, useArrivalLabel } from '../map/arrival'
import { TvOpening } from './Opening'
import { TvMusic } from './TvMusic'
import { TvSounds } from './TvSounds'
import { useAwake } from './useAwake'

/**
 * The TV at the table (the Stage seat). Full screen: the party's map with only what everyone may see, no crew
 * rail; a roll takes the whole screen as a big banner or as God's turn (Round 17); films and rolls make their sound here.
 * Its camera is set from the GM tab. It needs one click before the browser lets it go full screen and play sound.
 * Moving the mouse shows the cursor and a way to log out, for a few seconds; the GM tab's preview has neither.
 */
export function Tv({ onLogout }: { onLogout?: () => void }) {
  const view = useGame((s) => s.view)
  const preview = useGame((s) => s.preview) // the GM tab's small preview of the TV: no click, no sound
  const [started, setStarted] = useState(!!preview)
  const plates = usePlates()
  const focus = plates[plates.length - 1]?.r.token ?? null // the token whose roll is on the screen
  const world = useRef<HTMLDivElement>(null)
  const sound = useRef<RollSound | null>(null)
  useEffect(() => () => sound.current?.close(), [])
  const k = useScale()
  const awake = useAwake()
  const arrival = useArrival(view?.party_map ?? '')
  const label = useArrivalLabel(arrival.phase, arrival.shown)
  const held = useRef<{ map: MapView; tokens: TokenView[] } | null>(null)
  if (!view) return <div className="app-tv app-wait">Docking…</div>
  // while the old map fades out it's still the one drawn (from the first render with the new view, before the fade starts)
  const leaving = arrival.shown !== view.party_map && held.current?.map.id === arrival.shown ? held.current : null
  const map = leaving ? leaving.map : view.maps[view.party_map]
  const tokens = leaving ? leaving.tokens : Object.values(view.tokens).filter((t) => map && t.map === map.id)
  if (!leaving && map) held.current = { map, tokens }
  const mood = map?.moods.find((m) => m.id === map.mood)

  const start = () => {
    void document.documentElement.requestFullscreen?.().catch(() => undefined)
    sound.current = new RollSound()
    sound.current.unlock()
    setStarted(true) // this click also lets the films play their sound
  }

  return (
    <div className={'app-tv' + (awake ? ' awake' : '')} style={{ '--k': k } as React.CSSProperties}>
      <div ref={world} className="app-rollworld tvw arr-box">
        {map ? <TvMap map={map} tokens={tokens} view={view} focus={focus} /> : <div className="app-wait">Somewhere the map doesn't reach.</div>}
        <ArrivalShade phase={arrival.phase} />
        {map && (
          <div className={'app-tvplace' + (arrival.phase === 'in' ? ' arr-raise' : '')}>
            <div ref={label} className={'arr-label' + (arrival.phase === 'in' ? ' arr-in' : '')}>
              <div className="r4-place">{map.name}</div>
              {mood && <div className="r12-tvmood">{mood.label}</div>}
            </div>
          </div>
        )}
        <TvFights view={view} sound={started ? sound.current : null} />
        {view.stage.join?.show && <JoinCard join={view.stage.join} boxed />}
      </div>
      <TvFlood />
      <TvRush sound={started ? sound.current : null} />
      <TvRace sound={started ? sound.current : null} />
      <Banners where="tv" />
      <RollStage world={world} tv sound={started ? sound.current : null} />
      <Downside />
      {(view.stage.films ?? []).map((src) => (
        <FilmPlayer key={src} src={src} film={view.stage.film} sound={!preview} />
      ))}
      <BurnFilms />
      <TvOpening sound={started ? sound.current : null} />
      <TvSounds sound={started ? sound.current : null} />
      <TvMusic sound={started ? sound.current : null} />
      {!started && (
        <div className="app-tvstart">
          <button type="button" className="app-tvgo" onClick={start}>
            <span className="r4-place">The TV</span>
            <span>Click anywhere to start. It goes full screen, and films and rolls play their sound here.</span>
          </button>
          {onLogout && (
            <button type="button" className="r4-btn app-tvout" onClick={onLogout}>
              Not the TV? Log out
            </button>
          )}
        </div>
      )}
      {started && onLogout && (
        <button type="button" className="r4-btn app-tvexit" onClick={onLogout}>
          Log out of the TV
        </button>
      )}
    </div>
  )
}

/** Round 12 drew the TV at 1440 x 810: the labels keep those proportions on any screen. */
function useScale() {
  const read = () => Math.min(window.innerWidth / 1440, window.innerHeight / 810) || 1
  const [k, setK] = useState(read)
  useEffect(() => {
    const on = () => setK(read())
    window.addEventListener('resize', on)
    return () => window.removeEventListener('resize', on)
  }, [])
  return k
}

interface Cam {
  px: number
  py: number
  zoom: number
}

const PAD_X = 240 // world px kept around what the camera frames
const PAD_TOP = 300 // a token stands about 100 px tall above its foot
const PAD_BOTTOM = 160
const ROW_H = 110 // the turn order's rows, at the 1440 x 810 they were drawn at (see fight.css)
const ROW_GAP = 8
const ROW_FOOT = 18
const UNDER_BANNER = 0.28 // the share of the screen a roller's token sits below the middle, clear of the banner
const CREW_MAX = 1.25
const ONE_SPAN = 480 // how many world px tall the shot of one person is, on any size of screen: just their surroundings
const ZOOM_STEP = 1.25 // the GM's nudges: each step of zoom, and each step of pan as a share of the screen
const PAN_STEP = 0.1

interface Nudge {
  zoom: number
  pan: [number, number]
  look: number // the GM's standing zoom (GM › Run), as a factor
}

/**
 * Frame some points on the map (world px): as close as `max` allows while every point fits, never further out
 * than the whole map, and kept on the art where the map is bigger than the screen. `lower` moves them down the
 * screen by that much, under the banner. `bottom` is what the turn order covers along the bottom edge: the points
 * fit above it, and the art still runs under it. `nudge` is the GM's zoom and pan on top of the shot.
 */
function frame(size: [number, number], map: MapView, pts: [number, number][], max: number, lower = 0, bottom = 0, nudge?: Nudge): Cam {
  const [w, h] = size
  const clear = h - bottom
  const [W, H] = map.display
  const all = Math.min(w / W, h / H)
  const xs = pts.map((p) => p[0])
  const ys = pts.map((p) => p[1])
  const x0 = pts.length ? Math.min(...xs) - PAD_X : 0
  const x1 = pts.length ? Math.max(...xs) + PAD_X : W
  const y0 = pts.length ? Math.min(...ys) - PAD_TOP : 0
  const y1 = pts.length ? Math.max(...ys) + PAD_BOTTOM : H
  const shot = pts.length ? Math.min(max, w / (x1 - x0), clear / (y1 - y0)) : all
  const zoom = Math.max(all, shot * (nudge?.look ?? 1) * ZOOM_STEP ** (nudge?.zoom ?? 0))
  const cx = (x0 + x1) / 2 + ((nudge?.pan[0] ?? 0) * PAN_STEP * w) / zoom
  const cy = (y0 + y1) / 2 + ((nudge?.pan[1] ?? 0) * PAN_STEP * h) / zoom
  const keep = (p: number, view: number, world: number) => (world * zoom >= view ? Math.min(0, Math.max(view - world * zoom, p)) : (view - world * zoom) / 2)
  return {
    zoom,
    px: keep(w / 2 - cx * zoom, w, W),
    py: keep(clear / 2 + lower - cy * zoom, h, H),
  }
}

function TvMap({ map, tokens, view, focus }: { map: MapView; tokens: TokenView[]; view: View; focus: string | null }) {
  const box = useRef<HTMLDivElement>(null)
  const [size, setSize] = useState<[number, number]>([0, 0])
  const remote = useGame((s) => s.remote)
  const [W, H] = map.display
  const fight = view.fights?.find((f) => f.map === map.id)
  useLanding(fight) // re-render when the dice have landed: that's when the turn shows on the board
  const turn = turnNow(fight, serverClock.now() / 1000)

  useLayoutEffect(() => {
    const el = box.current
    if (!el) return
    const ro = new ResizeObserver(([e]) => setSize([e.contentRect.width, e.contentRect.height]))
    ro.observe(el)
    return () => ro.disconnect()
  }, [])

  const where = (t: TokenView): Vec3 => remote[t.id]?.at ?? t.at
  const at = (t: TokenView) => proj(map.origin, where(t))
  const crew = tokens.filter((t) => t.kind === 'crew')
  const { camera, follow } = view.stage
  const followed = crew.find((t) => t.ref === follow) ?? tokens.find((t) => t.id === follow)
  const rolling = camera === 'roller' && focus ? tokens.find((t) => t.id === focus) : undefined
  const rows = view.fights?.length ?? 0
  const bottom = rows ? (Math.min(size[0] / 1440, size[1] / 810) || 1) * (ROW_FOOT + rows * ROW_H + (rows - 1) * ROW_GAP) : 0
  // with a fight on, everyone in it stays in the shot, clear of the turn order
  const party = tokens.filter((t) => t.kind === 'crew' || fighterIn(fight, t.id))
  const close = size[1] / ONE_SPAN
  const nudge: Nudge = { zoom: view.stage.zoom ?? 0, pan: view.stage.pan ?? [0, 0], look: (view.stage.look?.zoom ?? 100) / 100 }
  const chips = (view.stage.look?.chips ?? 100) / 100
  const cam = !size[0]
    ? null
    : rolling
      ? frame(size, map, [at(rolling)], close, size[1] * UNDER_BANNER, bottom) // the cut to a roller stays the plain close-up
      : camera === 'follow' && followed
        ? frame(size, map, [at(followed)], close, 0, bottom, nudge)
        : frame(size, map, party.map(at), CREW_MAX, 0, bottom, nudge)

  return (
    <div ref={box} className="app-mapbox app-tvmap">
      {cam && (
        <div className="app-world app-tvworld" style={{ width: W, height: H, transform: `translate(${cam.px}px, ${cam.py}px) scale(${cam.zoom})` }}>
          <MapLayers map={map} />
          {tokens.map((t) => {
            const [x, y] = at(t)
            const c = t.kind === 'crew' ? view.crew.find((m) => m.id === t.ref) : undefined
            const fighter = c ? undefined : fighterIn(fight, t.id)
            const r = c ? ring(c.hp, c.entropy, 64, 9, c.health, c.entropy_max) : fighter ? hpRing(fighter.hp, fighter.health, t.color, 64, 5) : plainRing(t.color, 64, 5)
            return (
              <span key={t.id} className={'r3-tok app-fixedtok' + (turn === t.id ? ' app-tokturn' : '')} role="img" aria-label={t.name + (turn === t.id ? ', their turn' : '')} style={{ left: x, top: y, zIndex: Math.round(y), transform: (t.size ?? 1) * chips !== 1 ? `scale(${(t.size ?? 1) * chips})` : undefined }}>
                <span style={{ position: 'absolute', left: '50%', bottom: 0, width: 34, height: 16, marginLeft: -17, borderRadius: '50%', boxSizing: 'border-box', border: `1.5px solid ${t.color}`, background: 'rgba(0,0,0,.35)' }} />
                <span style={{ position: 'absolute', left: '50%', bottom: 8, width: 1.5, height: 36, marginLeft: -0.75, background: t.color }} />
                <span className="app-tokhead">
                  {turn === t.id && <span className="app-tokglow" />}
                  <ChipFx id={c ? `c:${c.id}` : `t:${t.id}`} down={c ? c.hp <= 0 : !!fighter && fighter.hp <= 0} style={{ position: 'absolute', left: 0, top: 0, width: 64, height: 64 }}>
                    <RingPortrait src={t.portrait} ring={r} size={64} />
                  </ChipFx>
                </span>
              </span>
            )
          })}
          {map.objects.map((o) => {
            const [x, y] = proj(map.origin, o.at)
            return (
              <span key={o.id} className="app-mk seen" role="img" aria-label={o.name} style={{ left: x, top: y, zIndex: Math.round(y) }}>
                <svg width="22" height="22" viewBox="0 0 22 22" aria-hidden="true">
                  <path d="M11 1.5 L20.5 11 L11 20.5 L1.5 11 Z" fill="rgba(0,0,0,.6)" stroke="#ffffff" strokeWidth="1.8" />
                  <circle cx="11" cy="11" r="2.1" fill="#ffffff" />
                </svg>
              </span>
            )
          })}
        </div>
      )}
    </div>
  )
}
