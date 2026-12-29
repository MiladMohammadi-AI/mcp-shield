import { Check, X } from "lucide-react";
import { useEffect, useState } from "react";
import { post, type Approval } from "../api";
import { dateTime, duration } from "../format";
import { useCan, useResource } from "../hooks";
import { Button, cell, Code, Empty, Facts, FindingCard, Panel, Problem, Resource, StatusTag, Table } from "../ui";

function useNow() {
  const [now, setNow] = useState(() => Date.now() / 1000);
  useEffect(() => {
    const timer = window.setInterval(() => setNow(Date.now() / 1000), 1000);
    return () => window.clearInterval(timer);
  }, []);
  return now;
}

function Request({ approval, onDone }: { approval: Approval; onDone: () => Promise<void> }) {
  const [note, setNote] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const canReview = useCan("reviewer");
  const now = useNow();
  const decide = async (decision: "approve" | "reject") => {
    setBusy(true);
    setError(null);
    try {
      await post(`/approvals/${approval.id}/${decision}`, { note });
      await onDone();
    } catch (cause) {
      setError((cause as Error).message);
      setBusy(false);
    }
  };
  return (
    <Panel
      title={approval.tool_ref}
      note={`${approval.client_id} asks as ${approval.role}`}
      actions={
        <span className="text-[13px] tabular-nums text-sev-medium">
          Expires in {duration(approval.expires_at - now)}
        </span>
      }
    >
      <div className="grid gap-5 p-4 lg:grid-cols-2">
        <div className="space-y-2">
          <h3 className="font-medium">Exact arguments</h3>
          <Code value={approval.arguments} />
          <p className="text-[13px] text-faint">
            The decision covers this call only. Any change to the arguments or to the tool needs a new request.
          </p>
        </div>
        <div className="space-y-4">
          <Facts
            items={[
              ["Why it is held", approval.reason],
              ["Policy rule", approval.policy_rule && <span className="font-mono text-[13px]">{approval.policy_rule}</span>],
              ["Requested", dateTime(approval.created_at)],
              ["Findings", approval.findings.length || "None"],
            ]}
          />
          {approval.findings.map((finding) => (
            <FindingCard key={finding.rule_id + finding.location} finding={finding} />
          ))}
          {canReview ? (
            <div className="space-y-3">
              <label className="block">
                <span className="mb-1 block text-soft">Note for the record (optional)</span>
                <input className="field w-full" maxLength={500} value={note} onChange={(event) => setNote(event.target.value)} />
              </label>
              <div className="flex gap-2">
                <Button kind="primary" disabled={busy} onClick={() => void decide("approve")}>
                  <Check size={16} aria-hidden /> Approve once
                </Button>
                <Button kind="danger" disabled={busy} onClick={() => void decide("reject")}>
                  <X size={16} aria-hidden /> Reject
                </Button>
              </div>
            </div>
          ) : (
            <p className="text-soft">You need reviewer access to decide.</p>
          )}
          {error && <Problem message={error} />}
        </div>
      </div>
    </Panel>
  );
}

export function ApprovalsPage() {
  const resource = useResource<Approval[]>("/approvals", 3000);
  return (
    <Resource resource={resource}>
      {(approvals) => {
        const pending = approvals.filter((item) => item.status === "pending");
        const history = approvals.filter((item) => item.status !== "pending");
        return (
          <>
            {pending.length === 0 && (
              <Panel>
                <Empty title="No requests are waiting">
                  Calls that need a human decision appear here. They do not run until someone approves them.
                </Empty>
              </Panel>
            )}
            {pending.map((approval) => (
              <Request key={approval.id} approval={approval} onDone={resource.reload} />
            ))}
            <Panel title="History">
              {history.length === 0 ? (
                <p className="p-4 text-soft">No request was decided yet.</p>
              ) : (
                <Table head={["Requested", "Tool", "Arguments", "Status", "Reviewer", "Note"]}>
                  {history.map((item) => (
                    <tr key={item.id} className="border-t border-line">
                      <td className={`${cell} whitespace-nowrap text-soft`}>{dateTime(item.created_at)}</td>
                      <td className={`${cell} font-mono text-[13px]`}>{item.tool_ref}</td>
                      <td className={`${cell} max-w-72 break-words font-mono text-[12.5px] text-soft`}>
                        {JSON.stringify(item.arguments)}
                      </td>
                      <td className={cell}>
                        <StatusTag status={item.status} />
                      </td>
                      <td className={cell}>{item.decided_by ?? "–"}</td>
                      <td className={`${cell} text-soft`}>{item.decision_note || "–"}</td>
                    </tr>
                  ))}
                </Table>
              )}
            </Panel>
          </>
        );
      }}
    </Resource>
  );
}
