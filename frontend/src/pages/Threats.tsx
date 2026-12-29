import { useMemo, useState } from "react";
import type { Finding, Severity } from "../api";
import { sentence } from "../format";
import { useResource } from "../hooks";
import { cell, Drawer, Empty, FindingCard, Panel, Resource, Row, SEVERITIES, SeverityMark, StatusTag, Table } from "../ui";

interface Rule {
  id: string;
  title: string;
  category: string;
  severity: Severity;
  strength: string;
  explanation: string;
}

export function ThreatsPage() {
  const findings = useResource<Finding[]>("/findings", 10000);
  const rules = useResource<Rule[]>("/rules");
  const [search, setSearch] = useState("");
  const [severity, setSeverity] = useState<Severity | "">("");
  const [selected, setSelected] = useState<Finding | null>(null);
  const titles = useMemo(() => new Map(rules.data?.map((rule) => [rule.id, rule.title])), [rules.data]);
  return (
    <>
      <Resource resource={findings}>
        {(all) => {
          const needle = search.toLowerCase();
          const shown = all
            .filter((item) => !severity || item.severity === severity)
            .filter((item) =>
              `${item.rule_id} ${titles.get(item.rule_id) ?? ""} ${item.server}/${item.tool} ${item.evidence} ${item.category}`
                .toLowerCase()
                .includes(needle),
            )
            .sort((a, b) => SEVERITIES.indexOf(a.severity) - SEVERITIES.indexOf(b.severity));
          return (
            <>
              <div className="grid grid-cols-2 gap-px overflow-hidden rounded-lg border border-line bg-line sm:grid-cols-5">
                {SEVERITIES.map((item) => (
                  <button
                    key={item}
                    type="button"
                    aria-pressed={severity === item}
                    onClick={() => setSeverity(severity === item ? "" : item)}
                    className={`px-4 py-3 text-left max-sm:last:col-span-2 transition-colors hover:bg-raised ${severity === item ? "bg-raised" : "bg-panel"}`}
                  >
                    <span className="block text-2xl font-semibold">{all.filter((entry) => entry.severity === item).length}</span>
                    <SeverityMark severity={item} />
                  </button>
                ))}
              </div>
              <Panel
                title="Findings in tool metadata"
                note="Pattern rules find known phrasings. A clean result does not prove that a tool is safe."
                actions={
                  <input
                    type="search"
                    aria-label="Search findings"
                    placeholder="Search tool, rule or evidence"
                    className="field w-64 max-w-full"
                    value={search}
                    onChange={(event) => setSearch(event.target.value)}
                  />
                }
              >
                {shown.length === 0 ? (
                  <Empty title={all.length ? "No finding matches the filters" : "No findings"}>
                    {all.length ? "Clear the search or choose another severity." : "No rule matched any discovered tool."}
                  </Empty>
                ) : (
                  <Table head={["Severity", "Rule", "Tool", "Evidence", "Tool status", ""]}>
                    {shown.map((item) => (
                      <Row
                        key={`${item.server}/${item.tool}/${item.rule_id}/${item.location}`}
                        label={`Open ${item.rule_id} on ${item.tool}`}
                        onOpen={() => setSelected(item)}
                      >
                        <td className={cell}>
                          <SeverityMark severity={item.severity} />
                        </td>
                        <td className={cell}>
                          <span className="block whitespace-nowrap">{titles.get(item.rule_id) ?? item.rule_id}</span>
                          <span className="font-mono text-xs text-faint">{item.rule_id}</span>
                        </td>
                        <td className={`${cell} font-mono text-[13px]`}>
                          {item.server}/{item.tool}
                        </td>
                        <td className={`${cell} max-w-sm`}>
                          <span className="line-clamp-2 break-words text-soft">{item.evidence}</span>
                        </td>
                        <td className={cell}>{item.tool_status && <StatusTag status={item.tool_status} />}</td>
                      </Row>
                    ))}
                  </Table>
                )}
              </Panel>
            </>
          );
        }}
      </Resource>
      {rules.data && (
        <Panel title={`Active rules (${rules.data.length})`} className="mt-4">
          <Table head={["Rule", "Category", "Severity", "Strength", "What it reports"]}>
            {rules.data.map((rule) => (
              <tr key={rule.id} className="border-t border-line">
                <td className={cell}>
                  <span className="block whitespace-nowrap">{rule.title}</span>
                  <span className="font-mono text-xs text-faint">{rule.id}</span>
                </td>
                <td className={`${cell} text-soft`}>{sentence(rule.category)}</td>
                <td className={cell}>
                  <SeverityMark severity={rule.severity} />
                </td>
                <td className={`${cell} text-soft`}>{sentence(rule.strength)}</td>
                <td className={`${cell} min-w-64 text-soft`}>{rule.explanation}</td>
              </tr>
            ))}
          </Table>
        </Panel>
      )}
      {selected && (
        <Drawer title={`${selected.server}/${selected.tool}`} onClose={() => setSelected(null)}>
          <FindingCard finding={selected} />
        </Drawer>
      )}
    </>
  );
}
