import { Suspense } from "react";
import { markContacted, signOut } from "./actions";
import { requireAdmin } from "./guard";

export default function AdminHome() {
  return (
    <Suspense fallback={<p className="muted">Loading…</p>}>
      <Dashboard />
    </Suspense>
  );
}

const DAYS = 14;

type Lead = { id: number; created_at: string; name: string; contact: string; sells: string; city: string; lang: string; source: string; notified: boolean; contacted_at: string | null };
type Event = { day: string; path: string; source: string; kind: string; count: number };

function tally(rows: Event[], key: (e: Event) => string): [string, number][] {
  const m = new Map<string, number>();
  rows.forEach((e) => m.set(key(e), (m.get(key(e)) ?? 0) + e.count));
  return [...m.entries()].sort((a, b) => b[1] - a[1]);
}

function Counts({ title, rows }: { title: string; rows: [string, number][] }) {
  return (
    <div className="card">
      <h3>{title}</h3>
      {rows.length ? (
        <table className="table">
          <tbody>
            {rows.slice(0, 12).map(([k, n]) => (
              <tr key={k}>
                <td>{k || "(direct)"}</td>
                <td style={{ textAlign: "right" }}>{n}</td>
              </tr>
            ))}
          </tbody>
        </table>
      ) : (
        <p className="muted">Nothing yet.</p>
      )}
    </div>
  );
}

/** The first day of the visit counts shown: DAYS days ago, as YYYY-MM-DD. */
function firstDay(): string {
  return new Date(Date.now() - DAYS * 86_400_000).toISOString().slice(0, 10);
}

async function Dashboard() {
  const { email, db } = await requireAdmin();
  const [{ data: leads }, { data: events }] = await Promise.all([
    db.from("leads").select("*").order("created_at", { ascending: false }).limit(100),
    db.from("events").select("*").gte("day", firstDay()).limit(10_000),
  ]);
  const ev = (events ?? []) as Event[];
  const views = ev.filter((e) => e.kind === "view");
  return (
    <>
      <div className="actions" style={{ marginTop: 0, justifyContent: "space-between" }}>
        <h1 style={{ margin: 0 }}>Help requests</h1>
        <form action={signOut}>
          <span className="small muted">{email} </span>
          <button className="btn ghost small">Sign out</button>
        </form>
      </div>
      <div style={{ overflowX: "auto", marginTop: 16 }}>
        <table className="table">
          <thead>
            <tr>
              <th>When</th><th>Name</th><th>Contact</th><th>Sells</th><th>City</th><th>From</th><th>Telegram</th><th />
            </tr>
          </thead>
          <tbody>
            {((leads ?? []) as Lead[]).map((l) => (
              <tr key={l.id} className={l.contacted_at ? "done" : ""}>
                <td>{l.created_at.slice(0, 16).replace("T", " ")}</td>
                <td>{l.name}</td>
                <td>{l.contact}</td>
                <td>{l.sells}</td>
                <td>{l.city}</td>
                <td>{l.source || "-"} · {l.lang}</td>
                <td>{l.notified ? "sent" : "not sent"}</td>
                <td>
                  <form action={markContacted} className="inline">
                    <input type="hidden" name="id" value={l.id} />
                    <input type="hidden" name="done" value={l.contacted_at ? "0" : "1"} />
                    <button className="btn ghost small">{l.contacted_at ? "Undo" : "Contacted"}</button>
                  </form>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
        {!leads?.length && <p className="muted">No requests yet.</p>}
      </div>

      <h2 style={{ marginTop: 40 }}>Visits, last {DAYS} days</h2>
      <div className="grid">
        <Counts title="Page views per day" rows={tally(views, (e) => e.day).sort((a, b) => b[0].localeCompare(a[0]))} />
        <Counts title="Most viewed pages" rows={tally(views, (e) => e.path)} />
        <Counts title="Where visitors came from (?src=)" rows={tally(views, (e) => e.source)} />
        <Counts title="Button taps" rows={tally(ev.filter((e) => e.kind !== "view"), (e) => e.kind)} />
      </div>
    </>
  );
}
