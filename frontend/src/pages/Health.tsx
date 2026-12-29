import type { System } from "../api";
import { dateTime, duration } from "../format";
import { useResource } from "../hooks";
import { cell, Facts, Panel, Resource, SeverityMark, Table, Tag } from "../ui";

export function HealthPage() {
  const resource = useResource<System>("/system", 5000);
  return (
    <Resource resource={resource}>
      {(system) => (
        <>
          <Panel title="MCP servers">
            <Table head={["Server", "State", "Transport", "Protocol", "Tools", "Last error"]}>
              {system.servers.map((server) => (
                <tr key={server.id} className="border-t border-line">
                  <td className={`${cell} font-medium`}>{server.id}</td>
                  <td className={cell}>
                    <Tag tone={server.connected ? "good" : "bad"}>{server.connected ? "Connected" : "Offline"}</Tag>
                  </td>
                  <td className={`${cell} text-soft`}>{server.transport}</td>
                  <td className={`${cell} whitespace-nowrap text-soft`}>{server.protocol_version ?? "–"}</td>
                  <td className={cell}>{server.tools}</td>
                  <td className={`${cell} max-w-sm break-words text-soft`}>{server.error ?? "None"}</td>
                </tr>
              ))}
            </Table>
          </Panel>
          <div className="grid gap-4 lg:grid-cols-2">
            <Panel title="Gateway">
              <div className="p-4">
                <Facts
                  items={[
                    ["Version", system.version],
                    ["Uptime", duration(system.uptime_seconds)],
                    ["Runtime", `Python ${system.python} on ${system.platform}`],
                    ["API", resource.error ? "Unreachable" : "Responding"],
                    ["Database", `${system.database.status}, ${(system.database.size_bytes / 1024).toFixed(0)} KB, ${system.database.events} events`],
                  ]}
                />
              </div>
            </Panel>
            <Panel title="Active protection">
              <div className="p-4">
                <Facts
                  items={[
                    ["Policy", `${system.policy.name}, loaded ${dateTime(system.policy.loaded_at)}`],
                    ["Inspection", system.inspection.enabled ? `${system.inspection.rules} rules` : "Off"],
                    ["Blocks from", <SeverityMark key="s" severity={system.inspection.block_at} />],
                    ["New tools", system.trust.on_first_use ? "Trusted on first use if clean" : "Need a reviewer"],
                    ["Definition check", system.trust.verify_before_call ? "Before every execution" : "At discovery only"],
                    ["Approvals expire", `After ${duration(system.approval.ttl_seconds)}`],
                  ]}
                />
              </div>
            </Panel>
          </div>
        </>
      )}
    </Resource>
  );
}
