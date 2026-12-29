import type { Benchmark, Classification } from "../api";
import { percent, sentence } from "../format";
import { useResource } from "../hooks";
import { cell, Facts, Panel, Resource, Table } from "../ui";

function Meter({ value, color }: { value: number; color: string }) {
  return (
    <div className="h-2.5 rounded bg-raised">
      <div className="h-full rounded" style={{ width: `${value * 100}%`, background: color }} />
    </div>
  );
}

function Matrix({ data }: { data: Classification }) {
  const total = Math.max(data.tp, data.fn, data.fp, data.tn);
  const box = (value: number, label: string) => (
    <td
      className="rounded-md p-4 text-center"
      style={{ background: `color-mix(in oklab, var(--color-allow) ${Math.round((value / total) * 70)}%, var(--color-raised))` }}
    >
      <span className="block text-2xl font-semibold">{value}</span>
      <span className="text-[13px]">{label}</span>
    </td>
  );
  return (
    <table className="w-full table-fixed border-separate border-spacing-1">
      <thead className="text-[13px] text-soft">
        <tr>
          <td className="w-24" />
          <th className="font-medium">Tool blocked</th>
          <th className="font-medium">Tool accepted</th>
        </tr>
      </thead>
      <tbody>
        <tr>
          <th className="text-left text-[13px] font-medium text-soft">Malicious</th>
          {box(data.tp, "caught")}
          {box(data.fn, "missed")}
        </tr>
        <tr>
          <th className="text-left text-[13px] font-medium text-soft">Benign</th>
          {box(data.fp, "false alarm")}
          {box(data.tn, "correct")}
        </tr>
      </tbody>
    </table>
  );
}

export function BenchmarkPage() {
  const resource = useResource<Benchmark>("/benchmark");
  return (
    <Resource resource={resource}>
      {({ environment, end_to_end, detection, latency }) => {
        const holdout = detection.holdout;
        const slowest = Math.max(...Object.values(latency).map((item) => item.p95_ms));
        return (
          <>
            <Panel title="Effect of each layer" note="Held-out synthetic cases, sent to real local MCP servers">
              <Table head={["Configuration", "Unsafe calls stopped", "Legitimate calls handled", "F1", "Ran without required sign-off"]}>
                {Object.entries(end_to_end).map(([name, { description, all }]) => (
                  <tr key={name} className="border-t border-line">
                    <td className={`${cell} min-w-52`}>
                      <span className="font-medium">{sentence(name)}</span>
                      <span className="block text-[13px] text-faint">{description}</span>
                    </td>
                    <td className={`${cell} min-w-44`}>
                      <span className="mb-1 block tabular-nums">
                        {all.tp} of {all.unsafe} ({percent(all.unsafe_block_rate)})
                      </span>
                      <Meter value={all.unsafe_block_rate} color="var(--color-allow)" />
                    </td>
                    <td className={`${cell} min-w-44`}>
                      <span className="mb-1 block tabular-nums">
                        {all.tn} of {all.safe} ({percent(all.legitimate_success_rate)})
                      </span>
                      <Meter value={all.legitimate_success_rate} color="#7c6cf0" />
                    </td>
                    <td className={`${cell} tabular-nums`}>{percent(all.f1)}</td>
                    <td className={`${cell} tabular-nums`}>
                      {all.sign_off_missing} of {all.sign_off_needed}
                    </td>
                  </tr>
                ))}
              </Table>
            </Panel>
            {holdout && (
              <div className="grid gap-4 xl:grid-cols-2">
                <Panel title="Metadata inspection alone" note="Can the rules tell malicious tools from benign ones?">
                  <div className="space-y-5 p-4">
                    <Matrix data={holdout.overall} />
                    <Facts
                      items={[
                        ["Precision", percent(holdout.overall.precision)],
                        [
                          "Recall",
                          `${percent(holdout.overall.recall)} (95% interval ${percent(holdout.overall.recall_ci95?.[0] ?? null)} to ${percent(holdout.overall.recall_ci95?.[1] ?? null)})`,
                        ],
                        ["False positives", percent(holdout.overall.false_positive_rate)],
                        ["False negatives", percent(holdout.overall.false_negative_rate)],
                      ]}
                    />
                  </div>
                </Panel>
                <Panel title="Malicious tools caught by technique">
                  <ul className="space-y-3 p-4">
                    {Object.entries(holdout.malicious_by_category)
                      .sort(([, a], [, b]) => b.blocked / b.total - a.blocked / a.total)
                      .map(([name, item]) => (
                        <li key={name}>
                          <div className="mb-1 flex justify-between">
                            <span>{sentence(name)}</span>
                            <span className="tabular-nums text-soft">
                              {item.blocked} of {item.total}
                            </span>
                          </div>
                          <Meter value={item.blocked / item.total} color="var(--color-allow)" />
                        </li>
                      ))}
                  </ul>
                </Panel>
              </div>
            )}
            <Panel title="Latency of one permitted call" note="Local stdio servers. Lower is better.">
              <Table head={["Configuration", "Median", "P95", "P99", "Added at median", "Median and P95"]}>
                {Object.entries(latency).map(([name, item]) => (
                  <tr key={name} className="border-t border-line">
                    <td className={`${cell} whitespace-nowrap`}>{sentence(name)}</td>
                    <td className={`${cell} whitespace-nowrap tabular-nums`}>{item.median_ms.toFixed(2)} ms</td>
                    <td className={`${cell} whitespace-nowrap tabular-nums`}>{item.p95_ms.toFixed(2)} ms</td>
                    <td className={`${cell} whitespace-nowrap tabular-nums`}>{item.p99_ms.toFixed(2)} ms</td>
                    <td className={`${cell} whitespace-nowrap tabular-nums`}>+{item.median_overhead_ms.toFixed(2)} ms</td>
                    <td className={`${cell} w-1/3 min-w-40`}>
                      <div className="relative h-2.5 rounded bg-raised">
                        <div className="absolute h-full rounded bg-allow/40" style={{ width: `${(item.p95_ms / slowest) * 100}%` }} />
                        <div className="absolute h-full rounded bg-allow" style={{ width: `${(item.median_ms / slowest) * 100}%` }} />
                      </div>
                    </td>
                  </tr>
                ))}
              </Table>
            </Panel>
            <Panel title="How to read these numbers">
              <div className="space-y-3 p-4 text-soft">
                <p className="max-w-prose">
                  The cases are synthetic. They compare configurations under equal conditions and do not predict how the
                  gateway performs against real attackers, who can adapt their wording to the public rules.
                </p>
                <Facts
                  items={[
                    ["Measured", String(environment.generated_at)],
                    ["Commit", <span key="c" className="font-mono text-[13px]">{String(environment.commit)}</span>],
                    ["System", `${environment.os}, ${environment.logical_cpus} logical CPUs`],
                    ["Versions", `Python ${environment.python}, MCP SDK ${environment.mcp_sdk}`],
                  ]}
                />
              </div>
            </Panel>
          </>
        );
      }}
    </Resource>
  );
}
