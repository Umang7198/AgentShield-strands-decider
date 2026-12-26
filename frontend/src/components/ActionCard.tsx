import type { Activity } from "../types";
import { STATUS, decidedBy, describe, why } from "../words";
import { Scores, StatusBadge } from "./ui";

/** One action inside the conversation. */
export function ActionCard({ row }: { row: Activity }) {
  return (
    <details className={`action ${STATUS[row.status].tone}`}>
      <summary>
        <span className="action-title">{describe(row.tool, row.arguments)}</span>
        <StatusBadge status={row.status} />
        <span className="action-why">{why(row)}</span>
      </summary>
      <ActivityDetail row={row} />
    </details>
  );
}

export function ActivityDetail({ row }: { row: Activity }) {
  return (
    <div className="detail">
      <dl>
        <dt>Decided by</dt>
        <dd>{decidedBy(row)}{row.rule_id && <> · <code>{row.rule_id}</code></>}</dd>
        <dt>Risk</dt>
        <dd>{row.risk}</dd>
        <dt>Guard time</dt>
        <dd>{Math.round(row.guard_ms)} ms</dd>
        <dt>Guard's reason</dt>
        <dd>{row.reason}</dd>
        {row.passages.length > 0 && (
          <>
            <dt>Passages</dt>
            <dd>{row.passages.map((id) => <code key={id}>{id}</code>)}</dd>
          </>
        )}
        {row.kind !== "claim" && (
          <>
            <dt>Tool call</dt>
            <dd><code>{row.tool}({JSON.stringify(row.arguments)})</code></dd>
          </>
        )}
      </dl>
      {row.scores.length > 0 && (
        <>
          <h4>Decider scores</h4>
          <Scores scores={row.scores} />
        </>
      )}
      {row.trace_id && (
        <p><a href={`/api/traces/${row.trace_id}`} target="_blank" rel="noreferrer">Open trace in Langfuse</a></p>
      )}
    </div>
  );
}
