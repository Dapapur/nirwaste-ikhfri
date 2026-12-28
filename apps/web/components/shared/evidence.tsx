/** Full identifiers and raw server evidence, closed until someone audits it. */
export function EvidenceRefs({
  title = "ID bukti",
  refs,
  raw,
}: {
  title?: string;
  refs: [label: string, value: string][];
  raw?: Record<string, unknown>;
}) {
  return (
    <details className="disclosure">
      <summary>{title}</summary>
      <dl className="refs">
        {refs.map(([label, value]) => (
          <div key={`${label}-${value}`} style={{ display: "contents" }}>
            <dt>{label}</dt>
            <dd>
              <code>{value}</code>
            </dd>
          </div>
        ))}
      </dl>
      {raw && (
        <pre className="raw-json" tabIndex={0} aria-label="Data bukti lengkap">
          {JSON.stringify(raw, null, 2)}
        </pre>
      )}
    </details>
  );
}

export function Notes({ items }: { items: string[] }) {
  return items.length ? (
    <ul className="notes">
      {items.map((item) => (
        <li key={item}>{item}</li>
      ))}
    </ul>
  ) : null;
}
