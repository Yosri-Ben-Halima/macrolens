import { useEffect, useState } from "react";
import { ArrowUpRight } from "lucide-react";
import { api } from "./api";
import type { ReleaseFeed } from "./types";

const REFRESH_MS = 10 * 60 * 1000;
const SHOWN = 5; // fits the panel beside the globe without a scroll box of its own

export function ago(iso: string, now = Date.now()) {
  const minutes = Math.max(0, Math.round((now - Date.parse(iso)) / 60000));
  if (minutes < 60) return `${minutes} min ago`;
  const hours = Math.round(minutes / 60);
  if (hours < 24) return `${hours} h ago`;
  const days = Math.round(hours / 24);
  return days === 1 ? "yesterday" : `${days} d ago`;
}

const BADGE: Record<string, string> = { ECB: "ecb", Fed: "fed", BoE: "boe", "World Bank": "wb" };

/** Latest economic releases from central banks and the World Bank; each row opens the article on the source's own site. */
export default function ReleasesPanel() {
  const [feed, setFeed] = useState<ReleaseFeed | null>(null);
  const [error, setError] = useState("");
  const [all, setAll] = useState(false);
  useEffect(() => {
    const controller = new AbortController();
    const load = () => api.releases(controller.signal).then(result => { setFeed(result); setError(""); }).catch(failure => {
      if (!controller.signal.aborted) setError(failure instanceof Error ? failure.message : "Releases could not load.");
    });
    void load();
    const timer = window.setInterval(() => void load(), REFRESH_MS);
    return () => { controller.abort(); window.clearInterval(timer); };
  }, []);
  const down = Object.entries(feed?.sources ?? {}).filter(([, state]) => state === "unavailable").map(([name]) => name);
  return <section className="monitor-panel monitor-releases" aria-label="Latest releases">
    <header className="monitor-head"><h2>Latest releases</h2><span><i className="live-dot" aria-hidden="true" />ECB · Fed · BoE · World Bank</span></header>
    {error && !feed && <p className="dashboard-error" role="alert">{error}</p>}
    {down.length > 0 && <p className="monitor-note">{down.join(" and ")} unavailable right now; newer items may be missing.</p>}
    {!feed && !error && <p className="monitor-note" role="status">Loading releases…</p>}
    {feed && !feed.items.length && <p className="monitor-note">No releases could be loaded. Retrying in a few minutes.</p>}
    <ul>{feed?.items.slice(0, all ? undefined : SHOWN).map(item => <li key={item.url}>
      <a href={item.url} target="_blank" rel="noopener noreferrer">
        <span className="release-meta"><span className={`monitor-badge source-${BADGE[item.source] ?? "ecb"}`}>{item.source}</span><span className="monitor-badge muted">{item.kind}</span><time dateTime={item.published_at}>{ago(item.published_at)}</time></span>
        <span className="release-title">{item.title}<ArrowUpRight size={12} aria-hidden="true" /></span>
      </a>
    </li>)}</ul>
    {feed && feed.items.length > SHOWN && <button type="button" className="releases-more" aria-expanded={all} onClick={() => setAll(!all)}>{all ? "Show fewer" : `Show all ${feed.items.length}`}</button>}
  </section>;
}
