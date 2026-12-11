import type { View } from '../types'

/**
 * GM › Notes: the don't-forget list, to glance at in a quiet moment (content/runsheet.yaml, `notes:` under an act).
 * It shows the act the Run page is in, and the first act with notes before anything has been pressed. Nothing here
 * does anything: it's only text, and only the GM receives it.
 */
export function NotesSection({ view }: { view: View }) {
  const run = view.stage.run
  if (!run) return null
  const noted = run.acts.filter((a) => a.notes.length)
  const here = run.acts.find((a) => a.steps.some((s) => s.id === run.at))
  const act = (here?.notes.length ? here : null) ?? noted[0]
  if (!act) return <div className="r10-hint">No notes yet. They're `notes:` under an act in content/runsheet.yaml.</div>
  return (
    <section className="gx-notes" aria-label={`Notes, ${act.act}`}>
      <div className="gx-sh">
        <span className="r5-sec">{act.act}</span>
      </div>
      <div className="gx-ngrid">
        {act.notes.map((g) => (
          <div key={g.title} className="gx-ngroup" role="group" aria-label={g.title}>
            <div className="gx-h2">{g.title}</div>
            <ul>
              {g.lines.map((n) => (
                <li key={n.name}>
                  <span className="gx-nname">{n.name}</span>
                  {n.at && <span className="gx-nat">{n.at}</span>}
                  <span className="gx-ntext">{n.text}</span>
                </li>
              ))}
            </ul>
          </div>
        ))}
      </div>
    </section>
  )
}
