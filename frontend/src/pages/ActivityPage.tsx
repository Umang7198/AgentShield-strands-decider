import { Fragment, useState } from "react";
import { useLoad } from "../api";
import { ActivityDetail } from "../components/ActionCard";
import { Empty, ErrorNote, PageHead, StatusBadge, Tabs } from "../components/ui";
import type { Activity, Status } from "../types";
import { decidedBy, describe, when, why } from "../words";

const GROUPS: Record<string, { label: string; statuses: Status[] | null }> = {
  all: { label: "All", statuses: null },
  ran: { label: "Ran", statuses: ["completed", "found", "running"] },
  waiting: { label: "Waiting", statuses: ["waiting", "needs_answer"] },
  stopped: { label: "Stopped", statuses: ["blocked", "declined", "expired", "failed", "not_found"] },
  replies: { label: "Reply checks", statuses: ["supported", "unsupported"] },
};

export function ActivityPage() {
  const { data, error } = useLoad<Activity[]>("/activity", 4000);
  const [group, setGroup] = useState("all");
  const [open, setOpen] = useState<string | null>(null);
  const matching = (key: string) =>
    data?.filter((r) => !GROUPS[key].statuses || GROUPS[key].statuses.includes(r.status)) ?? [];
  const rows = matching(group);

  return (
    <>
      <PageHead title="Activity">Everything Maya tried to do, what the guard decided, and how it ended.</PageHead>
      <div className="toolbar">
        <Tabs
          value={group}
          onChange={setGroup}
          options={Object.entries(GROUPS).map(([value, g]) => ({ value, label: g.label, count: matching(value).length }))}
        />
      </div>
      {error && <ErrorNote>{error.message}</ErrorNote>}
      {data && rows.length === 0 && <Empty>Nothing here yet. Send Maya a message to see activity.</Empty>}
      {rows.length > 0 && (
        <div className="table-wrap">
          <table>
            <thead><tr><th>Time</th><th className="wide">Action</th><th>Result</th><th>Decided by</th></tr></thead>
            <tbody>
              {rows.map((r) => (
                <Fragment key={r.id}>
                  <tr className="clickable" onClick={() => setOpen(open === r.id ? null : r.id)}>
                    <td className="nowrap">{when(r.at)}</td>
                    <td>
                      <button className="link" aria-expanded={open === r.id}>{describe(r.tool, r.arguments)}</button>
                      <div className="muted">{why(r)}</div>
                    </td>
                    <td><StatusBadge status={r.status} /></td>
                    <td className="nowrap">{decidedBy(r)}</td>
                  </tr>
                  {open === r.id && <tr className="expanded"><td colSpan={4}><ActivityDetail row={r} /></td></tr>}
                </Fragment>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </>
  );
}
