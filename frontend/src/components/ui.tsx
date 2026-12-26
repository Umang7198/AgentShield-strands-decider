import type { ReactNode } from "react";
import type { Score, Status } from "../types";
import { STATUS, scoreLabel, type Tone } from "../words";

export function Badge({ tone, children }: { tone: Tone; children: ReactNode }) {
  return <span className={`badge ${tone}`}>{children}</span>;
}

export function StatusBadge({ status }: { status: Status }) {
  const { label, tone } = STATUS[status];
  return <Badge tone={tone}>{label}</Badge>;
}

export function PageHead({ title, children }: { title: string; children?: ReactNode }) {
  return (
    <header className="page-head">
      <h1>{title}</h1>
      {children && <p>{children}</p>}
    </header>
  );
}

export function Tabs<T extends string>({ value, options, onChange }: {
  value: T;
  options: { value: T; label: string; count?: number }[];
  onChange: (value: T) => void;
}) {
  return (
    <div className="tabs" role="tablist">
      {options.map((o) => (
        <button key={o.value} role="tab" aria-selected={o.value === value} onClick={() => onChange(o.value)}>
          {o.label}
          {o.count !== undefined && <span className="count">{o.count}</span>}
        </button>
      ))}
    </div>
  );
}

export function Scores({ scores }: { scores: Score[] }) {
  return (
    <ul className="scores">
      {scores.map((s, i) => (
        <li key={i}>
          <span>{scoreLabel(s)}</span>
          <meter min={0} max={1} value={s.p_ok} aria-label={scoreLabel(s)} />
          <b>{Math.round(s.p_ok * 100)}%</b>
        </li>
      ))}
    </ul>
  );
}

export const Empty = ({ children }: { children: ReactNode }) => <p className="empty">{children}</p>;
export const ErrorNote = ({ children }: { children: ReactNode }) => (
  <p className="error" role="alert">{children}</p>
);
