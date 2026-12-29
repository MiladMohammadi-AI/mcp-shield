import { RefreshCw } from "lucide-react";
import { useState } from "react";
import { post, type Tool, type ToolStatus } from "../api";
import { dateTime, sentence } from "../format";
import { useCan, useResource } from "../hooks";
import {
  Button,
  cell,
  Code,
  Drawer,
  Empty,
  Facts,
  FindingCard,
  Panel,
  Problem,
  Resource,
  Row,
  SeverityMark,
  StatusTag,
  Table,
  Tag,
} from "../ui";

function ToolDrawer({ tool, onClose, onChanged }: { tool: Tool; onClose: () => void; onChanged: () => Promise<void> }) {
  const [error, setError] = useState<string | null>(null);
  const [confirming, setConfirming] = useState(false);
  const canReview = useCan("reviewer");
  const trust = async () => {
    try {
      await post(`/tools/${tool.ref}/trust`, { fingerprint: tool.fingerprint });
      setConfirming(false);
      setError(null);
      await onChanged();
    } catch (cause) {
      setError((cause as Error).message);
    }
  };
  return (
    <Drawer title={tool.ref} onClose={onClose}>
      <Facts
        items={[
          ["Status", <StatusTag key="s" status={tool.status} />],
          ["Name for agents", <span key="n" className="font-mono text-[13px]">{tool.exposed_name}</span>],
          ["Operation class", sentence(tool.operation)],
          ["Roles", tool.roles.join(", ") || "None"],
          ["Trusted by", tool.trusted_by === "first-use" ? "First use" : tool.trusted_by],
          ["Trusted at", tool.trusted_at && dateTime(tool.trusted_at)],
          ["Fingerprint", <span key="f" className="break-all font-mono text-xs">{tool.fingerprint}</span>],
        ]}
      />
      {tool.trusted_spec && (
        <div className="space-y-2">
          <h3 className="font-semibold">Trusted version</h3>
          <Code value={tool.trusted_spec.description} />
        </div>
      )}
      <div className="space-y-2">
        <h3 className="font-semibold">{tool.trusted_spec ? "Current version" : "Description"}</h3>
        <Code value={tool.spec.description || "(empty)"} />
      </div>
      {tool.findings.length > 0 && (
        <div className="space-y-2">
          <h3 className="font-semibold">Findings</h3>
          {tool.findings.map((finding) => (
            <FindingCard key={finding.rule_id + finding.location} finding={finding} />
          ))}
        </div>
      )}
      <div className="space-y-2">
        <h3 className="font-semibold">Input schema</h3>
        <Code value={tool.spec.input_schema} />
      </div>
      {tool.status !== "available" && canReview && (
        <div className="space-y-3 rounded-md border border-hold/60 p-4">
          <p>
            Accepting this version makes the tool available to every role that the policy permits, despite its findings.
            It applies to this exact version only.
          </p>
          {confirming ? (
            <div className="flex gap-2">
              <Button kind="danger" onClick={() => void trust()}>
                Yes, accept this version
              </Button>
              <Button onClick={() => setConfirming(false)}>Keep it blocked</Button>
            </div>
          ) : (
            <Button onClick={() => setConfirming(true)}>Accept this version</Button>
          )}
        </div>
      )}
      {error && <Problem message={error} />}
    </Drawer>
  );
}

const STATUSES: ToolStatus[] = ["available", "blocked", "changed", "untrusted"];

export function ToolsPage() {
  const resource = useResource<Tool[]>("/tools", 10000);
  const [search, setSearch] = useState("");
  const [status, setStatus] = useState("");
  const [selected, setSelected] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const canReview = useCan("reviewer");
  const refresh = async () => {
    setBusy(true);
    try {
      const { errors } = await post<{ errors: Record<string, string> }>("/tools/refresh");
      setError(Object.values(errors).join(" ") || null);
      await resource.reload();
    } catch (cause) {
      setError((cause as Error).message);
    }
    setBusy(false);
  };
  const open = resource.data?.find((tool) => tool.ref === selected);
  return (
    <>
      <div className="mb-4 flex flex-wrap gap-2">
        <input
          type="search"
          aria-label="Search tools"
          placeholder="Search tools"
          className="field flex-1 basis-48"
          value={search}
          onChange={(event) => setSearch(event.target.value)}
        />
        <select aria-label="Status" className="field" value={status} onChange={(event) => setStatus(event.target.value)}>
          <option value="">All statuses</option>
          {STATUSES.map((item) => (
            <option key={item} value={item}>
              {sentence(item)}
            </option>
          ))}
        </select>
        {canReview && (
          <Button disabled={busy} onClick={() => void refresh()}>
            <RefreshCw size={15} className={busy ? "animate-spin" : ""} aria-hidden /> Discover again
          </Button>
        )}
      </div>
      {error && <Problem message={error} />}
      <Resource resource={resource}>
        {(tools) => {
          const shown = tools.filter(
            (tool) => (!status || tool.status === status) && `${tool.ref} ${tool.spec.description}`.toLowerCase().includes(search.toLowerCase()),
          );
          const servers = [...new Set(shown.map((tool) => tool.spec.server))];
          if (!servers.length)
            return (
              <Panel>
                <Empty title={tools.length ? "No tool matches the filters" : "No tools discovered"}>
                  {tools.length ? "Clear the search or choose another status." : "Check the servers under System health."}
                </Empty>
              </Panel>
            );
          return servers.map((server) => (
            <Panel key={server} title={server} note={`${shown.filter((tool) => tool.spec.server === server).length} tools`}>
              <Table head={["Tool", "Status", "Operation", "Roles", "Worst finding", ""]}>
                {shown
                  .filter((tool) => tool.spec.server === server)
                  .map((tool) => (
                    <Row key={tool.ref} label={`Open ${tool.ref}`} onOpen={() => setSelected(tool.ref)}>
                      <td className={`${cell} min-w-56`}>
                        <span className="font-mono text-[13px]">{tool.spec.name}</span>
                        <span className="line-clamp-1 text-[13px] text-faint">{tool.spec.description}</span>
                      </td>
                      <td className={cell}>
                        <StatusTag status={tool.status} />
                      </td>
                      <td className={`${cell} whitespace-nowrap text-soft`}>{sentence(tool.operation)}</td>
                      <td className={cell}>
                        <span className="flex flex-wrap gap-1">
                          {tool.roles.length ? tool.roles.map((role) => <Tag key={role}>{role}</Tag>) : <span className="text-faint">None</span>}
                        </span>
                      </td>
                      <td className={cell}>
                        {tool.findings[0] ? <SeverityMark severity={tool.findings[0].severity} /> : <span className="text-faint">None</span>}
                      </td>
                    </Row>
                  ))}
              </Table>
            </Panel>
          ));
        }}
      </Resource>
      {open && <ToolDrawer key={open.fingerprint} tool={open} onClose={() => setSelected(null)} onChanged={resource.reload} />}
    </>
  );
}
