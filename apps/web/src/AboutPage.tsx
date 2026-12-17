import { ArrowRight, ArrowUpRight } from "lucide-react";
import { sourceName, type Catalog } from "./types";
import "./about.css";

const FREQ: Record<string, string> = { A: "annual", Q: "quarterly", M: "monthly" };
// Mirrors packages/data/releases.py FEEDS and the World Bank search; keep both in step.
const NEWS = [
  { name: "ECB", site: "ecb.europa.eu", what: "Press releases, monetary policy decisions and speeches" },
  { name: "Fed", site: "federalreserve.gov", what: "FOMC statements, economic projections and press releases" },
  { name: "BoE", site: "bankofengland.co.uk", what: "Bank Rate decisions, MPC minutes and inflation letters" },
  { name: "World Bank", site: "documents.worldbank.org", what: "Economic monitors, reports and working papers" },
];
const RULES = [
  ["Reading the numbers", "“As published” keeps the source measurement. Percent change and base-100 apply only to suitable levels; differences between rates are percentage points."],
  ["Gaps stay gaps", "Missing observations remain missing in every chart and export. Nothing is interpolated or forward-filled."],
  ["Comparing countries", "Shared-period comparisons use only years every selected country has. Observations describe economies; they do not establish causes or forecasts."],
  ["Ask shows its work", "Each answer lists its steps and cites the series behind every figure. Guided fallback is labelled when live AI is unavailable."],
];
const ASK = [
  ["Analyze series", "Reads the selected series and computes changes, averages and extremes"],
  ["Find publications", "Searches official reports that discuss the question"],
  ["Change the view", "Switches indicator, countries, years or chart type, with Undo"],
  ["Write the answer", "Answers with a source cited for each figure"],
];

/** About: what the data is, where it comes from and how to read it (D style). */
export default function AboutPage({ catalog, onExplore }: { catalog: Catalog; onExplore: (id: string) => void }) {
  const sources = [...new Set(catalog.indicators.map(item => item.source))].map(source => [source, catalog.indicators.filter(item => item.source === source)] as const);
  return <div className="about-d">
    <header className="ab-hero">
      <span className="ab-kicker"><i className="live-dot" aria-hidden="true" />Sources · {sources.length} data providers · {NEWS.length} news feeds · {catalog.indicators.length} series</span>
      <h2>Official data. <em>Inspectable</em> answers.</h2>
      <p>MacroLens reads public series from official providers and shows where every number came from. Nothing is estimated by MacroLens itself.</p>
    </header>

    <h3 className="ab-label">Data providers</h3>
    <div className="ab-sources">{sources.map(([source, items]) => {
      const counts = items.map(item => item.countries.length);
      const lo = Math.min(...counts), hi = Math.max(...counts);
      const freqs = [...new Set(items.map(item => FREQ[item.frequency] ?? item.frequency))];
      return <article key={source} className="ab-card">
        <span className="ab-name">{sourceName(source)}</span>
        <strong>{lo === hi ? hi : `${lo}–${hi}`}</strong>
        <span>countries &amp; economies</span>
        <footer><span className="monitor-badge source-wb">verified snapshot</span><span>{items.length} series · {freqs.join(", ")}</span></footer>
      </article>;
    })}</div>

    <h3 className="ab-label">Latest releases · news feeds</h3>
    <div className="ab-news">
      {NEWS.map(feed => <article key={feed.name} className="ab-card">
        <span className={`monitor-badge source-${{ ECB: "ecb", Fed: "fed", BoE: "boe", "World Bank": "wb" }[feed.name]}`}>{feed.name}</span>
        <p>{feed.what}</p>
        <span className="ab-site">{feed.site}</span>
      </article>)}
      <p className="ab-note">Only economic news is kept: rates, inflation, growth, outlooks and policy. Admin notices such as appointments, meeting dates and banknote designs are left out. Feeds refresh every 15 minutes and each headline opens on the source's own site.</p>
    </div>

    <h3 className="ab-label">How to read it</h3>
    <div className="ab-rules">{RULES.map(([title, text], index) => <article key={title} className="ab-card">
      <span className="ab-step">Rule {String(index + 1).padStart(2, "0")}</span><h4>{title}</h4><p>{text}</p>
    </article>)}</div>

    <div className="ab-row">
      <section className="ab-card ab-table">
        <h3 className="ab-label">What Ask can do</h3>
        <dl>{ASK.map(([name, text]) => <div key={name}><dt>{name}</dt><dd>{text}</dd></div>)}</dl>
      </section>
      <section className="ab-card ab-table">
        <h3 className="ab-label">Indicator catalog</h3>
        <ul className="ab-catalog">{catalog.indicators.map(item => <li key={item.id}>
          <button type="button" onClick={() => onExplore(item.id)} title={`${item.definition}\nSource code: ${item.source_code}`}>
            <span>{item.label}</span><small>{sourceName(item.source)} · {FREQ[item.frequency] ?? item.frequency} · {item.countries.length} countries</small><ArrowRight size={13} aria-hidden="true" />
          </button>
        </li>)}</ul>
      </section>
    </div>

    <p className="ab-credit">Charts: TradingView Lightweight Charts™ · Copyright (с) 2025 TradingView, Inc. <a href="https://www.tradingview.com/" target="_blank" rel="noreferrer">TradingView <ArrowUpRight size={11} aria-hidden="true" /></a></p>
  </div>;
}
