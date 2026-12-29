import { CircleCheck, CirclePause, CircleX, Inbox, RefreshCw, TriangleAlert, X } from "lucide-react";
import { useEffect, useRef, type ButtonHTMLAttributes, type ReactNode } from "react";
import type { ApprovalStatus, Decision, Finding, Severity, ToolStatus } from "./api";
import { pretty, sentence } from "./format";
import type { Loaded } from "./hooks";

export function Panel(props: { title?: string; note?: string; actions?: ReactNode; children: ReactNode; className?: string }) {
  return (
    <section className={`min-w-0 rounded-lg border border-line bg-panel ${props.className ?? ""}`}>
      {props.title && (
        <header className="flex flex-wrap items-center justify-between gap-x-4 gap-y-2 border-b border-line px-4 py-3">
          <div>
            <h2 className="font-semibold">{props.title}</h2>
            {props.note && <p className="text-[13px] text-faint">{props.note}</p>}
          </div>
          {props.actions}
        </header>
      )}
      {props.children}
    </section>
  );
}

const BUTTON = {
  primary: "bg-brand text-ground hover:bg-[#5bd6f0]",
  plain: "border border-line bg-raised text-ink hover:border-faint",
  danger: "border border-deny/60 text-sev-critical hover:bg-deny/15",
};

export function Button({
  kind = "plain",
  className = "",
  ...rest
}: ButtonHTMLAttributes<HTMLButtonElement> & { kind?: keyof typeof BUTTON }) {
  return (
    <button
      type="button"
      className={`inline-flex h-9 shrink-0 items-center justify-center gap-2 rounded-md px-3 font-medium transition-colors disabled:opacity-45 ${BUTTON[kind]} ${className}`}
      {...rest}
    />
  );
}

const DECISION = {
  allow: { label: "Allowed", icon: CircleCheck, tone: "text-[#6fc0f2]" },
  deny: { label: "Blocked", icon: CircleX, tone: "text-sev-critical" },
  require_approval: { label: "Held", icon: CirclePause, tone: "text-sev-medium" },
};

export function DecisionMark({ decision, large }: { decision: Decision; large?: boolean }) {
  const { label, icon: Icon, tone } = DECISION[decision];
  return (
    <span className={`inline-flex items-center gap-1.5 whitespace-nowrap font-medium ${tone} ${large ? "text-xl" : ""}`}>
      <Icon size={large ? 24 : 15} aria-hidden />
      {label}
    </span>
  );
}

const TONE = {
  good: "border-allow/50 text-[#8fcdf5]",
  warn: "border-hold/60 text-sev-medium",
  bad: "border-deny/60 text-sev-critical",
  calm: "border-line text-soft",
};
const STATUS: Record<ToolStatus | ApprovalStatus, keyof typeof TONE> = {
  available: "good",
  blocked: "bad",
  changed: "warn",
  untrusted: "warn",
  pending: "warn",
  approved: "good",
  rejected: "bad",
  expired: "calm",
  consumed: "calm",
};

export function Tag({ tone = "calm", children }: { tone?: keyof typeof TONE; children: ReactNode }) {
  return (
    <span className={`inline-block whitespace-nowrap rounded border px-1.5 py-px text-xs font-medium ${TONE[tone]}`}>
      {children}
    </span>
  );
}

export function StatusTag({ status }: { status: ToolStatus | ApprovalStatus }) {
  return <Tag tone={STATUS[status]}>{status === "consumed" ? "Used" : sentence(status)}</Tag>;
}

export const SEVERITIES: Severity[] = ["critical", "high", "medium", "low", "informational"];
const LEVEL: Record<Severity, number> = { critical: 4, high: 3, medium: 2, low: 1, informational: 0 };

/** Severity as bars plus text, so that it never depends on color alone. */
export function SeverityMark({ severity }: { severity: Severity }) {
  return (
    <span className="inline-flex items-center gap-1.5 whitespace-nowrap" style={{ color: `var(--color-sev-${severity})` }}>
      <span className="flex items-end gap-0.5" aria-hidden>
        {[1, 2, 3, 4].map((step) => (
          <span
            key={step}
            className="w-[3px] rounded-[1px] bg-current"
            style={{ height: 3 + step * 2, opacity: step <= LEVEL[severity] ? 1 : 0.25 }}
          />
        ))}
      </span>
      {sentence(severity)}
    </span>
  );
}

export function Code({ value, className = "" }: { value: unknown; className?: string }) {
  return (
    <pre
      tabIndex={0}
      className={`max-h-80 overflow-auto whitespace-pre-wrap break-words rounded-md border border-line bg-ground p-3 font-mono text-[12.5px] leading-relaxed text-soft ${className}`}
    >
      {typeof value === "string" ? value : pretty(value)}
    </pre>
  );
}

export function Empty({ title, children }: { title: string; children?: ReactNode }) {
  return (
    <div className="flex flex-col items-center gap-1 px-6 py-12 text-center">
      <Inbox className="mb-2 text-faint" size={26} aria-hidden />
      <p className="font-medium">{title}</p>
      {children && <p className="max-w-md text-soft">{children}</p>}
    </div>
  );
}

export function Problem({ message, onRetry }: { message: string; onRetry?: () => void }) {
  return (
    <div role="alert" className="flex flex-wrap items-center gap-3 rounded-lg border border-deny/60 bg-deny/10 px-4 py-3">
      <TriangleAlert className="text-sev-critical" size={18} aria-hidden />
      <p className="min-w-0 flex-1 break-words">{message}</p>
      {onRetry && (
        <Button onClick={onRetry}>
          <RefreshCw size={14} aria-hidden /> Try again
        </Button>
      )}
    </div>
  );
}

/** Shows the loading and error states of a resource and renders its data when present. */
export function Resource<T>({ resource, children }: { resource: Loaded<T>; children: (data: T) => ReactNode }) {
  const { data, error, reload } = resource;
  return (
    <div className="space-y-4">
      {error && <Problem message={error} onRetry={() => void reload()} />}
      {data !== null && <div className="enter space-y-4">{children(data)}</div>}
      {data === null && !error && (
        <div role="status" aria-label="Loading" className="space-y-4">
          <div className="h-24 animate-pulse rounded-lg bg-panel" />
          <div className="h-72 animate-pulse rounded-lg bg-panel" />
        </div>
      )}
    </div>
  );
}

export function Drawer({ title, onClose, children }: { title: string; onClose: () => void; children: ReactNode }) {
  const ref = useRef<HTMLDialogElement>(null);
  useEffect(() => {
    const dialog = ref.current;
    dialog?.showModal();
    return () => dialog?.close();
  }, []);
  return (
    <dialog
      ref={ref}
      aria-label={title}
      onCancel={(event) => {
        event.preventDefault();
        onClose();
      }}
      onClick={(event) => event.target === ref.current && onClose()}
      className="drawer m-0 ml-auto h-dvh max-h-none w-full max-w-xl border-l border-line bg-panel p-0 text-ink backdrop:bg-black/55"
    >
      <div className="flex min-h-full flex-col">
        <header className="sticky top-0 flex items-center justify-between gap-3 border-b border-line bg-panel px-5 py-3.5">
          <h2 className="min-w-0 break-words text-base font-semibold">{title}</h2>
          <button type="button" aria-label="Close" onClick={onClose} className="rounded p-1.5 text-soft hover:text-ink">
            <X size={18} />
          </button>
        </header>
        <div className="space-y-5 p-5">{children}</div>
      </div>
    </dialog>
  );
}

export function Facts({ items }: { items: [string, ReactNode][] }) {
  return (
    <dl className="grid grid-cols-[minmax(110px,auto)_1fr] gap-x-5 gap-y-1.5">
      {items.map(([name, value]) => (
        <div key={name} className="contents">
          <dt className="text-faint">{name}</dt>
          <dd className="min-w-0 break-words">{value ?? "–"}</dd>
        </div>
      ))}
    </dl>
  );
}

export function FindingCard({ finding }: { finding: Finding }) {
  return (
    <article className="space-y-2 rounded-md border border-line p-3.5">
      <header className="flex flex-wrap items-center gap-x-3 gap-y-1">
        <span className="font-mono text-[13px]">{finding.rule_id}</span>
        <SeverityMark severity={finding.severity} />
        <span className="text-faint">{sentence(finding.strength)} rule</span>
      </header>
      <p>{finding.explanation}</p>
      <Code value={finding.evidence} />
      <p className="text-[13px] text-faint">Found in {finding.location}</p>
      <p className="text-soft">{finding.recommendation}</p>
    </article>
  );
}

export function Row({ onOpen, label, children }: { onOpen: () => void; label: string; children: ReactNode }) {
  return (
    <tr className="cursor-pointer border-t border-line transition-colors hover:bg-raised/60" onClick={onOpen}>
      {children}
      <td className="w-10 pr-3 text-right">
        <button
          type="button"
          aria-label={label}
          className="rounded px-1.5 text-faint hover:text-ink"
          onClick={(event) => {
            event.stopPropagation();
            onOpen();
          }}
        >
          ›
        </button>
      </td>
    </tr>
  );
}

export function Table({ head, children }: { head: string[]; children: ReactNode }) {
  return (
    <div className="overflow-x-auto">
      <table className="w-full text-left">
        <thead className="text-[13px] text-faint">
          <tr>
            {head.map((name, index) => (
              <th key={name || index} scope="col" className="whitespace-nowrap px-4 py-2.5 font-medium">
                {name}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>{children}</tbody>
      </table>
    </div>
  );
}
export const cell = "px-4 py-2.5 align-middle";
