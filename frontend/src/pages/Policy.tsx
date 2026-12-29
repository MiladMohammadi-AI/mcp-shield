import { Check, Minus } from "lucide-react";
import { useState } from "react";
import { post, type PolicyView, type Simulation } from "../api";
import { dateTime, sentence } from "../format";
import { useCan, useResource } from "../hooks";
import { Button, cell, DecisionMark, Panel, Problem, Resource, Table } from "../ui";

function Editor({ view, onReloaded }: { view: PolicyView; onReloaded: () => Promise<void> }) {
  const roles = Object.keys(view.policy.roles);
  const [text, setText] = useState(view.source);
  const [message, setMessage] = useState<{ ok: boolean; text: string } | null>(null);
  const [role, setRole] = useState(roles[1] ?? roles[0] ?? "");
  const [tool, setTool] = useState(view.matrix.find((row) => row.operation === "write")?.tool_ref ?? view.matrix[0]?.tool_ref ?? "");
  const [args, setArgs] = useState('{\n  "invoice_id": "INV-1001",\n  "amount": 120\n}');
  const [result, setResult] = useState<Simulation | null>(null);
  const canReload = useCan("admin");
  const edited = text !== view.source;

  const attempt = async (action: () => Promise<void>) => {
    setMessage(null);
    setResult(null);
    try {
      await action();
    } catch (cause) {
      setMessage({ ok: false, text: (cause as Error).message });
    }
  };
  const validate = () =>
    attempt(async () => {
      const answer = await post<{ valid: boolean; error?: string; roles?: string[] }>("/policy/validate", { text });
      setMessage({ ok: answer.valid, text: answer.valid ? `Valid. Roles: ${answer.roles?.join(", ")}.` : (answer.error ?? "Invalid") });
    });
  const simulate = () =>
    attempt(async () => {
      const parsed = JSON.parse(args) as unknown;
      setResult(await post<Simulation>("/policy/simulate", { role, tool_ref: tool, arguments: parsed, text: edited ? text : null }));
    });
  const reload = () =>
    attempt(async () => {
      await post("/policy/reload");
      await onReloaded();
      setMessage({ ok: true, text: "The policy file was loaded again." });
    });

  return (
    <div className="grid gap-4 xl:grid-cols-[3fr_2fr]">
      <Panel
        title="Policy file"
        note={`Loaded ${dateTime(view.loaded_at)}`}
        actions={
          <div className="flex flex-wrap gap-2">
            {edited && <Button onClick={() => setText(view.source)}>Discard draft</Button>}
            <Button onClick={() => void validate()}>Validate</Button>
            {canReload && <Button onClick={() => void reload()}>Reload from disk</Button>}
          </div>
        }
      >
        <div className="space-y-3 p-4">
          <p className="text-soft">
            Edit a draft here to test it. The gateway never saves it: only the file on disk is in force, so a stolen
            console token cannot rewrite the rules.
          </p>
          {message &&
            (message.ok ? (
              <p role="status" className="rounded-md border border-allow/60 bg-allow/10 px-3 py-2">
                {message.text}
              </p>
            ) : (
              <Problem message={message.text} />
            ))}
          <textarea
            aria-label="Policy draft"
            spellCheck={false}
            className="h-[520px] w-full resize-y rounded-md border border-line bg-ground p-3 font-mono text-[12.5px] leading-relaxed text-soft"
            value={text}
            onChange={(event) => setText(event.target.value)}
          />
        </div>
      </Panel>
      <Panel title="Test a call" note={edited ? "Uses your draft" : "Uses the running policy"}>
        <div className="space-y-3 p-4">
          <label className="block">
            <span className="mb-1 block text-soft">Role</span>
            <select className="field w-full" value={role} onChange={(event) => setRole(event.target.value)}>
              {roles.map((item) => (
                <option key={item}>{item}</option>
              ))}
            </select>
          </label>
          <label className="block">
            <span className="mb-1 block text-soft">Tool</span>
            <select className="field w-full" value={tool} onChange={(event) => setTool(event.target.value)}>
              {view.matrix.map((row) => (
                <option key={row.tool_ref}>{row.tool_ref}</option>
              ))}
            </select>
          </label>
          <label className="block">
            <span className="mb-1 block text-soft">Arguments (JSON)</span>
            <textarea
              spellCheck={false}
              className="h-28 w-full rounded-md border border-line bg-ground p-3 font-mono text-[12.5px]"
              value={args}
              onChange={(event) => setArgs(event.target.value)}
            />
          </label>
          <Button kind="primary" onClick={() => void simulate()}>
            Evaluate
          </Button>
          <p className="text-[13px] text-faint">Nothing is executed.</p>
          {result && (
            <div className="enter space-y-2 border-t border-line pt-4" role="status">
              <DecisionMark decision={result.decision} large />
              <p>{result.explanation}</p>
              <ul className="space-y-1.5 text-soft">
                {result.trace.map((step) => (
                  <li key={step.rule}>
                    <span className="font-mono text-[13px] text-ink">{step.rule}</span>:{" "}
                    {step.matched ? "matches" : step.failures.join("; ")}
                  </li>
                ))}
              </ul>
            </div>
          )}
        </div>
      </Panel>
    </div>
  );
}

export function PolicyPage() {
  const resource = useResource<PolicyView>("/policy");
  return (
    <Resource resource={resource}>
      {(view) => {
        const roles = Object.keys(view.policy.roles);
        return (
          <>
            <Editor key={view.loaded_at} view={view} onReloaded={resource.reload} />
            <Panel title="Role permissions" note="Tools that a role can call with at least some arguments. Everything else is denied.">
              <Table head={["Tool", "Operation", ...roles]}>
                {view.matrix.map((row) => (
                  <tr key={row.tool_ref} className="border-t border-line">
                    <td className={`${cell} font-mono text-[13px]`}>{row.tool_ref}</td>
                    <td className={`${cell} whitespace-nowrap text-soft`}>{sentence(row.operation)}</td>
                    {roles.map((role) => (
                      <td key={role} className={cell}>
                        {row.roles[role] ? (
                          <Check size={16} className="text-brand" aria-label="Permitted" />
                        ) : (
                          <Minus size={16} className="text-faint" aria-label="Denied" />
                        )}
                      </td>
                    ))}
                  </tr>
                ))}
              </Table>
            </Panel>
          </>
        );
      }}
    </Resource>
  );
}
