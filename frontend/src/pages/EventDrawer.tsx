import type { AuditEvent } from "../api";
import { dateTime, ms, sentence, time } from "../format";
import { useResource } from "../hooks";
import { Code, DecisionMark, Drawer, Facts, Resource } from "../ui";

export function EventDrawer({ eventId, onClose }: { eventId: string; onClose: () => void }) {
  const resource = useResource<{ event: AuditEvent; related: AuditEvent[] }>(`/audit/${eventId}`);
  return (
    <Drawer title="Event details" onClose={onClose}>
      <Resource resource={resource}>
        {({ event, related }) => (
          <>
            <Facts
              items={[
                ["Event", sentence(event.type)],
                ["Time", dateTime(event.ts)],
                ["Decision", event.decision && <DecisionMark decision={event.decision} />],
                ["Reason", event.reason && sentence(event.reason)],
                ["Tool", event.tool_ref && <span className="font-mono text-[13px]">{event.tool_ref}</span>],
                ["Client", event.client_id && `${event.client_id} (${event.role})`],
                ["Reviewer", event.actor],
                ["Execution", event.execution && sentence(event.execution)],
                ["Latency", event.latency_ms !== null && ms(event.latency_ms)],
                ["Approval", event.approval_id && <span className="font-mono text-[13px]">{event.approval_id}</span>],
                ["Correlation", <span key="id" className="font-mono text-[13px]">{event.correlation_id}</span>],
              ]}
            />
            <div>
              <h3 className="mb-2 font-semibold">Stored details</h3>
              <Code value={event.details} />
            </div>
            {related.length > 1 && (
              <div>
                <h3 className="mb-2 font-semibold">Same request</h3>
                <ol className="space-y-1.5 border-l border-line pl-4">
                  {related.map((item) => (
                    <li key={item.event_id} className={item.event_id === event.event_id ? "font-medium" : "text-soft"}>
                      <span className="mr-3 tabular-nums">{time(item.ts)}</span>
                      {sentence(item.type)}
                    </li>
                  ))}
                </ol>
              </div>
            )}
          </>
        )}
      </Resource>
    </Drawer>
  );
}
