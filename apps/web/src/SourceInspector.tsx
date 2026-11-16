import { ArrowUpRight } from "lucide-react";
import Modal from "./Modal";
import type { Evidence, Lineage, Series } from "./types";
import { safeUrl, transformLabels, unitFor } from "./types";

const providerName = (source: string) =>
  source === "world_bank" ? "World Bank" : source === "ecb" ? "ECB" : source;

function delivery(lines: Lineage[]) {
  if (lines.some(line => line.is_fallback)) return "Bundled snapshot (provider unavailable)";
  if (lines.every(line => line.data_mode === "snapshot")) return "Verified snapshot";
  if (lines.some(line => line.data_mode === "snapshot")) return "Live and snapshot";
  return "Live from provider";
}

/** One entry per provider series: countries sharing a source are listed together instead of repeating the block. */
function groupSources(lines: Lineage[]) {
  const groups = new Map<string, { source: string; code: string; url: string; countries: string[]; retrieved: string[]; fallback: boolean; snapshot?: string }>();
  for (const line of lines) {
    const key = `${line.source}|${line.source_code}`;
    const group = groups.get(key) ?? { source: line.source, code: line.source_code, url: line.source_url, countries: [], retrieved: [], fallback: false, snapshot: line.snapshot_version };
    group.countries.push(line.country);
    if (line.retrieved_at) group.retrieved.push(line.retrieved_at);
    group.fallback ||= line.is_fallback;
    groups.set(key, group);
  }
  return [...groups.values()];
}

/**
 * Sources & calculations: an overview of what is plotted and where it comes from. Values and tables live in the
 * plot's "Data & comparison" view; only Ask evidence keeps its exact inputs, folded, so answers stay auditable.
 */
export default function SourceInspector({
  series,
  evidence,
  close,
  countryName = code => code,
}: {
  series: Series | null;
  evidence: Evidence | null;
  close: () => void;
  countryName?: (code: string) => string;
}) {
  const payload = evidence?.data;
  const data =
    payload?.series ??
    (payload?.indicator && payload?.observations
      ? (payload as Series)
      : evidence
        ? null
        : series);
  // Plots and Overview cards open this with their own series; anything else is evidence behind an Ask answer.
  const fromAsk = !!evidence && evidence.evidence_id !== "plot" && evidence.evidence_id !== "overview";
  const observed = data?.observations.filter(row => row.value != null).map(row => row.period).sort() ?? [];
  const names = (codes: string[]) => codes.map(countryName).join(", ");
  return (
    <Modal title="Sources & calculations" close={close} closeLabel="Close sources"
      subtitle={fromAsk ? `Evidence ${evidence.evidence_id}` : undefined}>
      {data && (
        <section className="source-block source-overview">
          <h3>Overview</h3>
          <dl>
            <dt>Indicator</dt>
            <dd>{data.indicator.label}</dd>
            <dt>Unit</dt>
            <dd>{unitFor(data)}</dd>
            <dt>Frequency</dt>
            <dd>{data.indicator.frequency === "M" ? "Monthly" : "Annual"}</dd>
            <dt>Transformation</dt>
            <dd>{transformLabels[data.transform] ?? data.transform}</dd>
            <dt>Countries</dt>
            <dd>{names(data.countries) || "None"}</dd>
            <dt>Observed period</dt>
            <dd>{observed.length ? `${observed[0]} – ${observed.at(-1)}` : "No observed value"}</dd>
            <dt>Delivery</dt>
            <dd>{delivery(data.lineage)}</dd>
          </dl>
        </section>
      )}
      {data && groupSources(data.lineage).map(group => (
        <section className="source-block" key={`${group.source}-${group.code}`}>
          <h3>{providerName(group.source)} · {group.code}</h3>
          <dl>
            <dt>Countries</dt>
            <dd>{names(group.countries)}</dd>
            <dt>Retrieved</dt>
            <dd>{group.retrieved.length ? new Date(group.retrieved.sort().at(-1)!).toLocaleString() : "Not reported"}</dd>
            {group.fallback && <><dt>Note</dt><dd>Provider unavailable; bundled snapshot {group.snapshot ?? ""} used</dd></>}
          </dl>
          {safeUrl(group.url) && (
            <a href={safeUrl(group.url)} target="_blank" rel="noreferrer">
              View original source <ArrowUpRight size={13} />
            </a>
          )}
        </section>
      ))}
      {data?.calculation && (
        <section className="source-block">
          <h3>Executed calculation</h3>
          {data.calculation.method && <p>{data.calculation.method}</p>}
          {data.calculation.formula && <code>{data.calculation.formula}</code>}
          {fromAsk && data.calculation.inputs != null && (
            <details>
              <summary>Exact inputs and periods</summary>
              <pre>{JSON.stringify(data.calculation.inputs, null, 2)}</pre>
            </details>
          )}
        </section>
      )}
      {payload?.publications?.map((publication) => (
        <section className="source-block" key={publication.url}>
          <h3>{publication.title}</h3>
          <p className="small muted">{publication.source} · Published {publication.published_at}</p>
          <p>{publication.abstract}{publication.abstract_truncated ? "… (abstract excerpt)" : ""}</p>
          <a href={safeUrl(publication.url)} target="_blank" rel="noreferrer">Read original report <ArrowUpRight size={13} /></a>
        </section>
      ))}
      {payload?.limitation && <p className="small notice">{payload.limitation}</p>}
      {fromAsk && (
        <details>
          <summary>Inspect complete evidence</summary>
          <pre>{JSON.stringify(evidence, null, 2)}</pre>
        </details>
      )}
      {!data && !evidence && (
        <p>No result selected. Load an indicator to inspect its source.</p>
      )}
      <p className="small muted">
        Observation periods describe the economy; retrieval time is when the provider was accessed.
      </p>
    </Modal>
  );
}
