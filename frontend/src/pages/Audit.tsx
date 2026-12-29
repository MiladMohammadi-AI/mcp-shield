import { Download } from "lucide-react";
import { useDeferredValue, useState } from "react";
import { download, type AuditEvent } from "../api";
import { dateTime, sentence } from "../format";
import { useResource } from "../hooks";
import { Button, cell, DecisionMark, Empty, Panel, Problem, Resource, Row, Table } from "../ui";
import { EventDrawer } from "./EventDrawer";

const PAGE = 25;
const TYPES = [
  "tool_call.decided",
  "tool_call.completed",
  "approval.requested",
  "approval.approved",
  "approval.rejected",
  "approval.expired",
  "approval.consumed",
  "tool.blocked",
  "tool.changed",
  "tool.trusted",
  "server.connected",
  "server.failed",
  "policy.reloaded",
];

export function AuditPage() {
  const [search, setSearch] = useState("");
  const [type, setType] = useState("");
  const [decision, setDecision] = useState("");
  const [offset, setOffset] = useState(0);
  const [selected, setSelected] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const settled = useDeferredValue(search);

  const filters = new URLSearchParams();
  if (settled) filters.set("search", settled);
  if (type) filters.set("type", type);
  if (decision) filters.set("decision", decision);
  const resource = useResource<{ total: number; events: AuditEvent[] }>(
    `/audit?${filters}&limit=${PAGE}&offset=${offset}`,
    offset === 0 ? 5000 : 0,
  );
  const change = (setter: (value: string) => void) => (event: { target: { value: string } }) => {
    setter(event.target.value);
    setOffset(0);
  };
  const save = (format: "csv" | "json") => {
    setError(null);
    download(`/audit/export?${filters}&format=${format}`, `mcp-shield-audit.${format}`).catch((cause: Error) =>
      setError(cause.message),
    );
  };
  return (
    <>
      <div className="mb-4 flex flex-wrap gap-2">
        <input
          type="search"
          aria-label="Search events"
          placeholder="Search client, tool, reason, ID or arguments"
          className="field flex-1 basis-64"
          value={search}
          onChange={change(setSearch)}
        />
        <select aria-label="Event type" className="field" value={type} onChange={change(setType)}>
          <option value="">All events</option>
          {TYPES.map((item) => (
            <option key={item} value={item}>
              {sentence(item)}
            </option>
          ))}
        </select>
        <select aria-label="Decision" className="field" value={decision} onChange={change(setDecision)}>
          <option value="">All decisions</option>
          <option value="allow">Allowed</option>
          <option value="deny">Blocked</option>
          <option value="require_approval">Held</option>
        </select>
        <Button onClick={() => save("csv")}>
          <Download size={15} aria-hidden /> CSV
        </Button>
        <Button onClick={() => save("json")}>
          <Download size={15} aria-hidden /> JSON
        </Button>
      </div>
      {error && <Problem message={error} />}
      <Resource resource={resource}>
        {({ total, events }) => (
          <Panel>
            {events.length === 0 ? (
              <Empty title="No event matches">Change the search or the filters.</Empty>
            ) : (
              <>
                <Table head={["Time", "Event", "Client", "Tool", "Decision", "Reason", ""]}>
                  {events.map((event) => (
                    <Row key={event.event_id} label={`Open event ${event.seq}`} onOpen={() => setSelected(event.event_id)}>
                      <td className={`${cell} whitespace-nowrap tabular-nums text-soft`}>{dateTime(event.ts)}</td>
                      <td className={`${cell} whitespace-nowrap`}>{sentence(event.type)}</td>
                      <td className={`${cell} whitespace-nowrap text-soft`}>{event.client_id ?? event.actor ?? "–"}</td>
                      <td className={`${cell} whitespace-nowrap font-mono text-[13px]`}>{event.tool_ref ?? "–"}</td>
                      <td className={cell}>{event.decision ? <DecisionMark decision={event.decision} /> : "–"}</td>
                      <td className={`${cell} whitespace-nowrap text-soft`}>{event.reason ? sentence(event.reason) : "–"}</td>
                    </Row>
                  ))}
                </Table>
                <footer className="flex items-center justify-between border-t border-line px-4 py-3 text-soft">
                  <span className="tabular-nums">
                    {offset + 1}–{offset + events.length} of {total}
                  </span>
                  <span className="flex gap-2">
                    <Button disabled={offset === 0} onClick={() => setOffset(Math.max(0, offset - PAGE))}>
                      Newer
                    </Button>
                    <Button disabled={offset + PAGE >= total} onClick={() => setOffset(offset + PAGE)}>
                      Older
                    </Button>
                  </span>
                </footer>
              </>
            )}
          </Panel>
        )}
      </Resource>
      {selected && <EventDrawer eventId={selected} onClose={() => setSelected(null)} />}
    </>
  );
}
