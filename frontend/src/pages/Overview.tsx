import { useState, type ReactNode } from "react";
import { Link } from "react-router-dom";
import { Bar, BarChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import type { AuditEvent, Overview } from "../api";
import { ms, sentence, time } from "../format";
import { useResource } from "../hooks";
import { cell, DecisionMark, Empty, Panel, Resource, SEVERITIES, SeverityMark, Table } from "../ui";
import { EventDrawer } from "./EventDrawer";

const WINDOWS = [
  { hours: 1, label: "1 hour" },
  { hours: 24, label: "24 hours" },
  { hours: 168, label: "7 days" },
];
// Red and amber are hard to tell apart for some readers, so blue always sits between them.
const SERIES = [
  { key: "deny", label: "Blocked", color: "var(--color-deny)" },
  { key: "allow", label: "Allowed", color: "var(--color-allow)" },
  { key: "require_approval", label: "Held", color: "var(--color-hold)" },
] as const;

function Stat({ label, value, note, to }: { label: string; value: ReactNode; note?: string; to?: string }) {
  const body = (
    <>
      <p className="text-[13px] text-soft">{label}</p>
      <p className="mt-0.5 text-[26px] font-semibold leading-tight tracking-tight">{value}</p>
      <p className="mt-0.5 min-h-5 text-[13px] text-faint">{note}</p>
    </>
  );
  const box = "block bg-panel px-4 py-3";
  return to ? (
    <Link to={to} className={`${box} transition-colors hover:bg-raised`}>
      {body}
    </Link>
  ) : (
    <div className={box}>{body}</div>
  );
}

export function OverviewPage() {
  const [hours, setHours] = useState(24);
  const [selected, setSelected] = useState<AuditEvent | null>(null);
  const resource = useResource<Overview>(`/overview?hours=${hours}`, 5000);
  const share = (part: number, total: number) => (total ? `${Math.round((part / total) * 100)}% of calls` : "");
  return (
    <>
      <div className="mb-4 flex flex-wrap items-center gap-2" role="group" aria-label="Time range">
        {WINDOWS.map((item) => (
          <button
            key={item.hours}
            type="button"
            aria-pressed={hours === item.hours}
            onClick={() => setHours(item.hours)}
            className={`h-8 rounded-md border px-3 text-[13px] ${
              hours === item.hours ? "border-brand text-ink" : "border-line text-soft hover:text-ink"
            }`}
          >
            {item.label}
          </button>
        ))}
        {resource.updatedAt && (
          <span className="ml-auto text-[13px] text-faint">Updated {time(resource.updatedAt / 1000)}</span>
        )}
      </div>
      <Resource resource={resource}>
        {({ calls, timeline, tools, findings, pending_approvals, recent }) => (
          <>
            <div className="grid grid-cols-2 gap-px overflow-hidden rounded-lg border border-line bg-line sm:grid-cols-4">
              <Stat label="Tool calls" value={calls.total} />
              <Stat label="Allowed" value={calls.allowed} note={share(calls.allowed, calls.total)} />
              <Stat label="Blocked" value={calls.blocked} note={share(calls.blocked, calls.total)} />
              <Stat label="Held" value={calls.held} note={share(calls.held, calls.total)} />
              <Stat label="Waiting for approval" value={pending_approvals} note="Review requests" to="/approvals" />
              <Stat label="Metadata findings" value={findings.total} note={`On ${tools.total} tools`} to="/threats" />
              <Stat
                label="Blocked tools"
                value={tools.by_status.blocked + tools.by_status.changed + tools.by_status.untrusted}
                note={`${tools.by_status.available} available`}
                to="/tools"
              />
              <Stat label="Gateway latency" value={ms(calls.latency_p50_ms)} note={`P95 ${ms(calls.latency_p95_ms)}`} />
            </div>

            <div className="grid gap-4 xl:grid-cols-[2fr_1fr]">
              <Panel
                title="Decisions over time"
                className="flex flex-col"
                actions={
                  <ul className="flex gap-4 text-[13px] text-soft">
                    {SERIES.map((series) => (
                      <li key={series.key} className="flex items-center gap-1.5">
                        <span className="size-2.5 rounded-[2px]" style={{ background: series.color }} aria-hidden />
                        {series.label}
                      </li>
                    ))}
                  </ul>
                }
              >
                {calls.total === 0 ? (
                  <Empty title="No calls in this period">Decisions appear here when an agent calls a tool.</Empty>
                ) : (
                  <div className="relative min-h-64 flex-1">
                    <div className="absolute inset-0 p-3 pr-5">
                    <ResponsiveContainer>
                      <BarChart data={timeline} barCategoryGap={3} accessibilityLayer>
                        <CartesianGrid vertical={false} stroke="var(--color-line)" />
                        <XAxis
                          dataKey="ts"
                          tickFormatter={(value: number) =>
                            hours > 24
                              ? new Date(value * 1000).toLocaleDateString("en-GB", { day: "numeric", month: "short" })
                              : time(value).slice(0, 5)
                          }
                          stroke="var(--color-line)"
                          tick={{ fill: "var(--color-faint)", fontSize: 12 }}
                          tickLine={false}
                          minTickGap={36}
                        />
                        <YAxis
                          allowDecimals={false}
                          width={32}
                          axisLine={false}
                          tickLine={false}
                          tick={{ fill: "var(--color-faint)", fontSize: 12 }}
                        />
                        <Tooltip
                          cursor={{ fill: "var(--color-raised)", opacity: 0.6 }}
                          contentStyle={{ background: "var(--color-raised)", border: "1px solid var(--color-line)", borderRadius: 6 }}
                          itemStyle={{ color: "var(--color-ink)" }}
                          labelFormatter={(value) => `From ${time(Number(value))}`}
                        />
                        {SERIES.map((series) => (
                          <Bar
                            key={series.key}
                            dataKey={series.key}
                            name={series.label}
                            stackId="calls"
                            fill={series.color}
                            stroke="var(--color-panel)"
                            strokeWidth={1}
                            isAnimationActive={false}
                          />
                        ))}
                      </BarChart>
                    </ResponsiveContainer>
                    </div>
                  </div>
                )}
              </Panel>

              <div className="space-y-4">
                <Panel title="Why calls were blocked">
                  {calls.blocked === 0 ? (
                    <p className="p-4 text-soft">Nothing was blocked in this period.</p>
                  ) : (
                    <ul className="space-y-3 p-4">
                      {Object.entries(calls.deny_reasons).map(([reason, count]) => (
                        <li key={reason}>
                          <div className="flex justify-between">
                            <span>{sentence(reason)}</span>
                            <span className="tabular-nums text-soft">{count}</span>
                          </div>
                          <div className="mt-1 h-1.5 rounded-full bg-raised">
                            <div className="h-full rounded-full bg-deny" style={{ width: `${(count / calls.blocked) * 100}%` }} />
                          </div>
                        </li>
                      ))}
                    </ul>
                  )}
                </Panel>
                <Panel title="Findings by severity">
                  <ul className="divide-y divide-line px-4 py-1">
                    {SEVERITIES.filter((item) => findings.by_severity[item]).map((item) => (
                      <li key={item} className="flex justify-between py-2">
                        <SeverityMark severity={item} />
                        <span className="tabular-nums">{findings.by_severity[item]}</span>
                      </li>
                    ))}
                    {findings.total === 0 && <li className="py-3 text-soft">No findings.</li>}
                  </ul>
                </Panel>
              </div>
            </div>

            <Panel title="Recent events" actions={<Link className="text-brand hover:underline" to="/audit">Open audit log</Link>}>
              {recent.length === 0 ? (
                <Empty title="No events yet" />
              ) : (
                <Table head={["Time", "Event", "Client", "Tool", "Decision"]}>
                  {recent.map((event) => (
                    <tr
                      key={event.event_id}
                      onClick={() => setSelected(event)}
                      className="cursor-pointer border-t border-line hover:bg-raised/60"
                    >
                      <td className={`${cell} whitespace-nowrap tabular-nums text-soft`}>{time(event.ts)}</td>
                      <td className={cell}>
                        <button type="button" className="whitespace-nowrap text-left hover:underline">
                          {sentence(event.type)}
                        </button>
                      </td>
                      <td className={`${cell} whitespace-nowrap text-soft`}>{event.client_id ?? event.actor ?? "–"}</td>
                      <td className={`${cell} whitespace-nowrap font-mono text-[13px]`}>{event.tool_ref ?? "–"}</td>
                      <td className={cell}>{event.decision ? <DecisionMark decision={event.decision} /> : "–"}</td>
                    </tr>
                  ))}
                </Table>
              )}
            </Panel>
          </>
        )}
      </Resource>
      {selected && <EventDrawer eventId={selected.event_id} onClose={() => setSelected(null)} />}
    </>
  );
}
