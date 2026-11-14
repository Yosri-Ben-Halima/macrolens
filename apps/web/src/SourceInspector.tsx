import { useEffect, useId, useRef } from "react";
import { ArrowUpRight, X } from "lucide-react";
import type { Evidence, Series } from "./types";
import { safeUrl, unitFor } from "./types";
export default function SourceInspector({
  series,
  evidence,
  close,
}: {
  series: Series | null;
  evidence: Evidence | null;
  close: () => void;
}) {
  const ref = useRef<HTMLDialogElement>(null);
  const headingId = useId();
  useEffect(() => {
    const dialog = ref.current;
    // The dialog unmounts rather than closing natively, so restore focus to its opener ourselves.
    const opener = document.activeElement instanceof HTMLElement ? document.activeElement : null;
    dialog?.showModal();
    return () => {
      dialog?.close();
      if (opener?.isConnected) opener.focus();
    };
  }, []);
  const payload = evidence?.data;
  const data =
    payload?.series ??
    (payload?.indicator && payload?.observations
      ? (payload as Series)
      : evidence
        ? null
        : series);
  return (
    <dialog
      ref={ref}
      className="inspector"
      aria-labelledby={headingId}
      onCancel={close}
      onClick={(e) => {
        if (e.target === e.currentTarget) close();
      }}
    >
      <div className="dialog-heading">
        <h2 id={headingId}>Sources & calculations</h2>
        <button
          className="icon-button"
          onClick={close}
          aria-label="Close sources"
        >
          <X size={20} />
        </button>
      </div>
      <p className="muted">
        {evidence ? `Evidence ${evidence.evidence_id}` : data?.indicator.label}{" "}
        · {data ? unitFor(data) : "Executed tool evidence"}
      </p>
      {data?.lineage.map((l) => (
        <section className="source-block" key={`${l.country}-${l.source_code}`}>
          <h3>
            {l.country} · {l.source}
          </h3>
          <dl>
            <dt>Source series</dt>
            <dd>{l.source_code}</dd>
            <dt>Delivery</dt>
            <dd>
              {l.data_mode}
              {l.is_fallback
                ? " · provider unavailable, bundled snapshot used"
                : ""}
            </dd>
            <dt>Retrieved</dt>
            <dd>
              {l.retrieved_at
                ? new Date(l.retrieved_at).toLocaleString()
                : "Not reported"}
            </dd>
            <dt>Last observation</dt>
            <dd>
              {data.coverage[l.country]?.last_observed_period ??
                "No observed value"}
            </dd>
            <dt>Snapshot</dt>
            <dd>{l.snapshot_version ?? "Not applicable"}</dd>
          </dl>
          {safeUrl(l.source_url) && (
            <a href={safeUrl(l.source_url)} target="_blank" rel="noreferrer">
              View original source <ArrowUpRight size={13} />
            </a>
          )}
        </section>
      ))}
      {data?.calculation && (
        <section className="source-block">
          <h3>Executed calculation</h3>
          <p>{data.calculation.method}</p>
          <code>{data.calculation.formula}</code>
          <details>
            <summary>Exact inputs and periods</summary>
            <pre>{JSON.stringify(data.calculation.inputs, null, 2)}</pre>
          </details>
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
      {evidence && (
        <details>
          <summary>Inspect complete evidence</summary>
          <pre>{JSON.stringify(evidence, null, 2)}</pre>
        </details>
      )}
      {!data && !evidence && (
        <p>No result selected. Load an indicator to inspect its source.</p>
      )}
      <p className="small muted">
        Observation periods describe the economy. Retrieval time describes when
        the provider was accessed. Annual and monthly series are kept distinct.
      </p>
    </dialog>
  );
}
