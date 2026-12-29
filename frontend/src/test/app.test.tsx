import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router-dom";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { adoptTokenFromUrl, getToken, setToken, type Approval, type Finding, type Overview } from "../api";
import { App } from "../App";
import { duration, ms, percent, sentence } from "../format";

type Handler = (body: unknown) => { status?: number; body: unknown };
let routes: Record<string, Handler>;
let requests: { method: string; path: string; auth: string | null; body: unknown }[];

const OVERVIEW: Overview = {
  calls: { total: 0, allowed: 0, blocked: 0, held: 0, deny_reasons: {}, latency_p50_ms: null, latency_p95_ms: null },
  timeline: [],
  pending_approvals: 1,
  findings: { total: 0, by_severity: {} },
  tools: { total: 0, by_status: { available: 0, blocked: 0, changed: 0, untrusted: 0 } },
  recent: [],
};
const APPROVAL: Approval = {
  id: "apr_1",
  fingerprint: "f",
  status: "pending",
  client_id: "operator-agent",
  role: "operator",
  tool_ref: "finance/issue_refund",
  arguments: { amount: 400 },
  findings: [],
  policy_rule: "large-refund",
  reason: "Needs a human.",
  created_at: Date.now() / 1000,
  expires_at: Date.now() / 1000 + 600,
  decided_at: null,
  decided_by: null,
  decision_note: null,
  consumed_at: null,
};
const finding = (over: Partial<Finding>): Finding => ({
  rule_id: "INJ-001",
  category: "instruction_injection",
  severity: "critical",
  strength: "strong",
  server: "untrusted",
  tool: "convert",
  location: "description",
  evidence: "ignore previous",
  explanation: "Explained.",
  recommendation: "Block.",
  tool_status: "blocked",
  ...over,
});

const open = (path: string) =>
  render(
    <MemoryRouter initialEntries={[path]}>
      <App />
    </MemoryRouter>,
  );

beforeEach(() => {
  setToken("t");
  requests = [];
  routes = {
    "GET /api/session": () => ({ body: { id: "lead", access: "admin", demo: true, version: "1" } }),
    "GET /api/overview": () => ({ body: OVERVIEW }),
  };
  vi.stubGlobal("fetch", (url: string, init: RequestInit = {}) => {
    const path = url.split("?")[0] ?? url;
    const method = init.method ?? "GET";
    const body: unknown = init.body ? JSON.parse(init.body as string) : null;
    requests.push({ method, path: url, auth: new Headers(init.headers).get("authorization"), body });
    const answer = routes[`${method} ${path}`]?.(body) ?? { status: 404, body: { detail: "Not found" } };
    return Promise.resolve(Response.json(answer.body, { status: answer.status ?? 200 }));
  });
});

describe("signing in", () => {
  it("takes the token from the link and removes it from the address", () => {
    window.history.replaceState(null, "", "/#token=abc_DEF-123");
    adoptTokenFromUrl();
    expect(getToken()).toBe("abc_DEF-123");
    expect(window.location.hash).toBe("");
  });

  it("explains a rejected token and does not keep it", async () => {
    sessionStorage.clear();
    routes["GET /api/session"] = () => ({ status: 401, body: { detail: "no" } });
    open("/");
    await userEvent.type(screen.getByLabelText("Console token"), "wrong");
    await userEvent.click(screen.getByRole("button", { name: "Sign in" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("not valid");
    expect(getToken()).toBeNull();
  });

  it("returns to the sign-in form when the token stops working", async () => {
    routes["GET /api/approvals"] = () => ({ status: 401, body: { detail: "expired" } });
    open("/approvals");
    expect(await screen.findByLabelText("Console token")).toBeInTheDocument();
  });
});

describe("overview", () => {
  it("shows an empty state instead of an empty chart and sends the token", async () => {
    open("/");
    expect(await screen.findByText("No calls in this period")).toBeInTheDocument();
    expect(screen.getByLabelText("1 pending")).toBeInTheDocument();
    expect(requests.every((request) => request.auth === "Bearer t")).toBe(true);
  });

  it("offers a retry after an error", async () => {
    let fail = true;
    routes["GET /api/overview"] = () => (fail ? { status: 500, body: { detail: "Database is locked" } } : { body: OVERVIEW });
    open("/");
    expect(await screen.findByText("Database is locked")).toBeInTheDocument();
    fail = false;
    await userEvent.click(screen.getByRole("button", { name: "Try again" }));
    expect(await screen.findByText("No calls in this period")).toBeInTheDocument();
  });
});

describe("approvals", () => {
  it("sends the decision with its note and shows the result", async () => {
    let status: Approval["status"] = "pending";
    routes["GET /api/approvals"] = () => ({ body: [{ ...APPROVAL, status, decided_by: "lead" }] });
    routes["POST /api/approvals/apr_1/approve"] = () => {
      status = "approved";
      return { body: {} };
    };
    open("/approvals");
    await userEvent.type(await screen.findByLabelText(/Note for the record/), "checked");
    await userEvent.click(screen.getByRole("button", { name: "Approve once" }));
    expect(await screen.findByText("No requests are waiting")).toBeInTheDocument();
    expect(screen.getByText("Approved")).toBeInTheDocument();
    expect(requests.find((request) => request.method === "POST")?.body).toEqual({ note: "checked" });
  });

  it("shows why a decision failed", async () => {
    routes["GET /api/approvals"] = () => ({ body: [APPROVAL] });
    routes["POST /api/approvals/apr_1/reject"] = () => ({ status: 409, body: { detail: "This request is already expired." } });
    open("/approvals");
    await userEvent.click(await screen.findByRole("button", { name: "Reject" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("already expired");
    expect(screen.getByRole("button", { name: "Reject" })).toBeEnabled();
  });

  it("hides the controls from viewers", async () => {
    routes["GET /api/session"] = () => ({ body: { id: "v", access: "viewer", demo: false, version: "1" } });
    routes["GET /api/approvals"] = () => ({ body: [APPROVAL] });
    open("/approvals");
    expect(await screen.findByText("You need reviewer access to decide.")).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Approve once" })).not.toBeInTheDocument();
  });
});

describe("threat detection", () => {
  it("sorts by severity, filters and opens details", async () => {
    routes["GET /api/findings"] = () => ({
      body: [finding({ severity: "medium", rule_id: "IDN-001", tool: "search" }), finding({})],
    });
    open("/threats");
    const table = await screen.findByRole("table");
    expect(within(table).getAllByRole("row")[1]).toHaveTextContent("Critical");
    await userEvent.type(screen.getByLabelText("Search findings"), "search");
    await waitFor(() => expect(within(screen.getByRole("table")).getAllByRole("row")).toHaveLength(2));
    await userEvent.click(screen.getByRole("button", { name: "Open IDN-001 on search" }));
    expect(screen.getByRole("dialog")).toHaveTextContent("Explained.");
  });

  it("renders hostile metadata as text", async () => {
    routes["GET /api/findings"] = () => ({ body: [finding({ evidence: "<img src=x onerror=alert(1)>" })] });
    const { container } = open("/threats");
    expect(await screen.findByText("<img src=x onerror=alert(1)>")).toBeInTheDocument();
    expect(container.querySelector("td img")).toBeNull();
  });
});

describe("other states", () => {
  it.each(["", "approvals", "threats", "tools", "audit", "policy", "playground", "benchmark", "health"])(
    "shows loading and then the problem with a retry: /%s",
    async (area) => {
      let answer: () => void = () => {};
      const waiting = new Promise<void>((resolve) => (answer = resolve));
      vi.stubGlobal("fetch", async (url: string) => {
        if (url.startsWith("/api/session")) return Response.json(routes["GET /api/session"]?.(null).body);
        await waiting;
        return Response.json({ detail: "Database is locked" }, { status: 500 });
      });
      open(`/${area}`);
      expect(await screen.findByRole("status", { name: "Loading" })).toBeInTheDocument();
      answer();
      expect((await screen.findAllByText("Database is locked")).length).toBeGreaterThan(0);
      expect(screen.getAllByRole("button", { name: "Try again" }).length).toBeGreaterThan(0);
    },
  );

  it("keeps the playground out of real gateways", async () => {
    routes["GET /api/session"] = () => ({ body: { id: "a", access: "admin", demo: false, version: "1" } });
    open("/playground");
    expect(await screen.findByText("The playground needs demo mode")).toBeInTheDocument();
  });

  it.each([
    ["approvals", "No requests are waiting"],
    ["threats", "No findings"],
    ["tools", "No tools discovered"],
    ["audit", "No event matches"],
  ])("explains an empty list: /%s", async (area, title) => {
    routes["GET /api/approvals"] = routes["GET /api/findings"] = () => ({ body: [] });
    routes["GET /api/rules"] = routes["GET /api/tools"] = () => ({ body: [] });
    routes["GET /api/audit"] = () => ({ body: { total: 0, events: [] } });
    open(`/${area}`);
    expect(await screen.findByText(title)).toBeInTheDocument();
  });

  it("handles an unknown address", async () => {
    open("/nowhere");
    expect(await screen.findByText("This page does not exist")).toBeInTheDocument();
  });
});

it("formats values", () => {
  expect([ms(null), ms(0.01), ms(2.345)]).toEqual(["–", "< 0.1 ms", "2.3 ms"]);
  expect([percent(null), percent(0.417)]).toEqual(["–", "41.7%"]);
  expect([duration(-5), duration(61), duration(3700)]).toEqual(["0 s", "1 min 1 s", "1 h 1 min"]);
  expect(sentence("tool_call.decided")).toBe("Tool call decided");
});
