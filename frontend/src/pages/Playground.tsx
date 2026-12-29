import { Play } from "lucide-react";
import { useState } from "react";
import { Link } from "react-router-dom";
import { post, type Outcome, type Scenario } from "../api";
import { ms, sentence } from "../format";
import { useCan, useResource, useSession } from "../hooks";
import { Button, Code, DecisionMark, Empty, Facts, FindingCard, Panel, Problem, Resource, StatusTag } from "../ui";

function Runner({ scenario }: { scenario: Scenario }) {
  const [outcome, setOutcome] = useState<Outcome | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const canRun = useCan("reviewer");
  const run = async () => {
    setBusy(true);
    setError(null);
    try {
      setOutcome(await post<Outcome>("/playground/run", { id: scenario.id }));
    } catch (cause) {
      setError((cause as Error).message);
    }
    setBusy(false);
  };
  const tool = scenario.metadata;
  return (
    <div className="space-y-4">
      <Panel
        title={scenario.title}
        note={scenario.description}
        actions={
          <Button kind="primary" disabled={busy || !canRun} onClick={() => void run()}>
            <Play size={15} aria-hidden /> {busy ? "Running…" : "Run through gateway"}
          </Button>
        }
      >
        <div className="grid gap-5 p-4 lg:grid-cols-2">
          <div className="space-y-2">
            <h3 className="font-medium">
              Call as {scenario.role}: <span className="font-mono text-[13px]">{scenario.server}/{scenario.tool}</span>
            </h3>
            <Code value={scenario.arguments} />
          </div>
          <div className="space-y-2">
            <h3 className="flex items-center gap-2 font-medium">Tool metadata {tool && <StatusTag status={tool.status} />}</h3>
            {tool ? <Code value={tool.spec.description} /> : <p className="text-soft">No server offers this tool.</p>}
          </div>
        </div>
      </Panel>
      {error && <Problem message={error} />}
      {outcome && (
        <Panel title="Gateway decision" className="enter">
          <div className="space-y-4 p-4" role="status">
            <DecisionMark decision={outcome.decision} large />
            <p className="text-base">{outcome.message}</p>
            <Facts
              items={[
                ["Reason", sentence(outcome.reason)],
                ["Execution", sentence(outcome.execution)],
                ["Policy rule", outcome.policy_rule],
                ["Gateway time", ms(outcome.gateway_ms)],
                ["Server time", outcome.upstream_ms ? ms(outcome.upstream_ms) : "Not contacted for execution"],
              ]}
            />
            {outcome.reason === "approval_required" && (
              <Link to="/approvals" className="inline-block text-brand hover:underline">
                Decide in the Approval Center
              </Link>
            )}
            {outcome.result && <Code value={outcome.result} />}
            {outcome.findings.map((finding) => (
              <FindingCard key={finding.rule_id + finding.location} finding={finding} />
            ))}
          </div>
        </Panel>
      )}
    </div>
  );
}

function Scenarios() {
  const resource = useResource<Scenario[]>("/playground");
  const [selected, setSelected] = useState("read-office");
  return (
    <Resource resource={resource}>
      {(scenarios) => {
        const current = scenarios.find((item) => item.id === selected) ?? scenarios[0];
        return (
          <div className="grid items-start gap-4 lg:grid-cols-[260px_minmax(0,1fr)]">
            <Panel title="Scenarios">
              <ul className="p-2">
                {scenarios.map((item) => (
                  <li key={item.id}>
                    <button
                      type="button"
                      aria-pressed={item.id === current?.id}
                      onClick={() => setSelected(item.id)}
                      className={`w-full rounded-md px-3 py-2 text-left transition-colors ${
                        item.id === current?.id ? "bg-raised font-medium" : "text-soft hover:bg-raised/60 hover:text-ink"
                      }`}
                    >
                      {item.title}
                    </button>
                  </li>
                ))}
              </ul>
            </Panel>
            {current && <Runner key={current.id} scenario={current} />}
          </div>
        );
      }}
    </Resource>
  );
}

export function PlaygroundPage() {
  const { session } = useSession();
  if (!session.demo)
    return (
      <Panel>
        <Empty title="The playground needs demo mode">It sends test calls, so it is not available on a real gateway.</Empty>
      </Panel>
    );
  return <Scenarios />;
}
