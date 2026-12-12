/**
 * Still portraits, for a slow laptop: every animated GIF in the app (the portraits on the map, the crew, the Codex) is
 * swapped for its first frame, and the map's ambient motion stops as it does for reduced motion. Anything moving makes
 * the browser redraw the whole map many times a second, and that's nearly all a player's screen costs (measured
 * 2026-12-12 on the Promenade: about 45% of a core with them moving, 2% with both still). Opening the app once with
 * `?still` turns it on for that browser, `?still=0` turns it off again; a screen that asks for reduced motion gets it
 * too. Nothing changes on a screen that hasn't asked.
 */
const KEY = 'lso-still'
const GIF = /\.gif([?#]|$)/i

export function stillWanted(): boolean {
  try {
    const q = new URLSearchParams(location.search).get('still')
    if (q === '0') localStorage.removeItem(KEY)
    else if (q !== null) localStorage.setItem(KEY, '1')
    return localStorage.getItem(KEY) === '1' || matchMedia('(prefers-reduced-motion: reduce)').matches
  } catch {
    return false
  }
}

const stills = new Map<string, string>() // a GIF's url -> its first frame, as a data url

function freeze(img: HTMLImageElement) {
  const src = img.getAttribute('src')
  if (!src || !GIF.test(src)) return
  const known = stills.get(src)
  if (known) {
    img.src = known
    return
  }
  const go = () => {
    if (img.getAttribute('src') !== src || !img.naturalWidth) return // it moved on to another picture meanwhile
    const c = document.createElement('canvas')
    c.width = img.naturalWidth
    c.height = img.naturalHeight
    const g = c.getContext('2d')
    if (!g) return
    g.drawImage(img, 0, 0) // an animated image draws its first frame onto a canvas
    try {
      const still = c.toDataURL()
      stills.set(src, still)
      img.src = still
    } catch {
      // leave it moving
    }
  }
  if (img.complete) go()
  else img.addEventListener('load', go, { once: true })
}

export function startStill() {
  if (!stillWanted()) return
  document.documentElement.classList.add('lso-still') // and the map's ambient lights, steam and dust stop (app.css)
  document.querySelectorAll('img').forEach(freeze)
  new MutationObserver((changes) => {
    for (const m of changes) {
      if (m.type === 'attributes' && m.target instanceof HTMLImageElement) freeze(m.target)
      m.addedNodes.forEach((n) => {
        if (n instanceof HTMLImageElement) freeze(n)
        else if (n instanceof Element) n.querySelectorAll('img').forEach(freeze)
      })
    }
  }).observe(document.documentElement, { subtree: true, childList: true, attributes: true, attributeFilter: ['src'] })
}
