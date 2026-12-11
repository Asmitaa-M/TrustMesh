import React from "react";
import { describe, expect, it, vi, beforeEach } from "vitest";
import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";

// ---- mocks: the API layer and auth are replaced so we test UI logic only ----
const apiMock = vi.fn();
vi.mock("@/lib/api", async (orig) => ({ ...(await orig<typeof import("@/lib/api")>()), api: (...a: unknown[]) => apiMock(...a), download: vi.fn() }));
const authState = { user: { id: "u", wallet_address: "0xabc", did: "did:pkh:eip155:31337:0xabc", display_name: "Alice", role: "user" }, ready: true, busy: false, error: null as string | null, mode: "demo",
  signInMetaMask: vi.fn(), signInDemo: vi.fn(), signOut: vi.fn(), refresh: vi.fn() };
vi.mock("@/lib/auth", () => ({ useAuth: () => authState, AuthProvider: ({ children }: { children: React.ReactNode }) => <>{children}</> }));

import { FeedbackProvider } from "@/components/ui";
import Trace from "@/components/Trace";
import { SignIn } from "@/components/Shell";
import Permissions from "@/app/(app)/permissions/page";
import Agents from "@/app/(app)/agents/page";
import Verify from "@/app/(app)/verify/page";
import { inr, countdown, short } from "@/lib/format";

const wrap = (ui: React.ReactElement) => render(<QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}><FeedbackProvider>{ui}</FeedbackProvider></QueryClientProvider>);
const agentsList = [{ id: "a1", name: "PersonalBookingAgent", kind: "personal_booking", capabilities: ["search_hotels", "compare_prices", "request_booking"], is_mine: true, status: "active", identity_status: "VERIFIED", chain_status: "recorded", did: "did:trustmesh:agent:a1", owner_wallet: "0xabc", registered_at: new Date().toISOString() }];

beforeEach(() => { apiMock.mockReset(); authState.error = null; });

describe("formatters", () => {
  it("formats rupees, hashes and countdowns", () => {
    expect(inr(5000)).toBe("₹5,000");
    expect(short("0x" + "a".repeat(64), 6, 4)).toBe("0xaaaa…aaaa");
    expect(countdown(new Date(Date.now() - 1000).toISOString())).toBe("expired");
    expect(countdown(new Date(Date.now() + 3 * 3600_000 + 5000).toISOString())).toMatch(/^3h/);
  });
});

describe("Trace", () => {
  const steps = [
    { n: 1, actor: "TrustMesh", to: "HotelServiceAgent", kind: "CREDENTIAL_VERIFIED", title: "Credential VERIFIED", status: "ok", ts: "10:00:00", data: { checks: [{ name: "signature", passed: true, detail: "Ed25519 signature valid" }] }, detail: "" },
    { n: 2, actor: "TrustMesh", to: "Agent", kind: "DECISION", title: "REJECTED BY POLICY ENGINE", status: "fail", detail: "Requested amount exceeds the maximum spending limit", ts: "10:00:01", data: {} },
  ];
  it("renders every step and the decision", () => {
    render(<Trace steps={steps} animate={false} />);
    expect(screen.getByText("Credential VERIFIED")).toBeInTheDocument();
    expect(screen.getByText("REJECTED BY POLICY ENGINE")).toBeInTheDocument();
    expect(screen.getByText(/exceeds the maximum spending limit/)).toBeInTheDocument();
  });
  it("expands the checks behind a verdict", async () => {
    render(<Trace steps={steps} animate={false} />);
    expect(screen.queryByText("Ed25519 signature valid")).toBeNull();
    await userEvent.click(screen.getByRole("button", { name: /show checks/i }));
    expect(screen.getByText("Ed25519 signature valid")).toBeInTheDocument();
  });
  it("handles an empty trace", () => { render(<Trace steps={[]} />); expect(screen.getByText(/no steps/i)).toBeInTheDocument(); });
});

describe("Wallet sign-in", () => {
  it("offers MetaMask and demo wallets and calls the right handlers", async () => {
    render(<SignIn />);
    await userEvent.click(screen.getByRole("button", { name: /connect metamask/i }));
    expect(authState.signInMetaMask).toHaveBeenCalledTimes(1);
    await userEvent.click(screen.getByRole("button", { name: /owner \(demo wallet 1\)/i }));
    expect(authState.signInDemo).toHaveBeenCalledWith(1);
    expect(screen.getByText(/never sees your private key or seed phrase/i)).toBeInTheDocument();
  });
  it("shows wallet errors as alerts", () => { authState.error = "MetaMask was not found in this browser."; render(<SignIn />); expect(screen.getByRole("alert")).toHaveTextContent(/MetaMask was not found/); });
});

describe("Permission form validation", () => {
  beforeEach(() => { apiMock.mockImplementation(async (p: string) => (p.startsWith("/agents") ? agentsList : [])); });
  it("blocks submission and explains each problem; sends nothing", async () => {
    wrap(<Permissions />);
    await userEvent.click(await screen.findByRole("button", { name: /grant permission/i }));
    await userEvent.click(await screen.findByRole("button", { name: /^grant permission$/i, hidden: false }).catch(() => screen.getAllByRole("button", { name: /grant permission/i }).at(-1)!));
    expect(await screen.findByText("Choose an agent.")).toBeInTheDocument();
    expect(apiMock.mock.calls.some(([p, o]) => p === "/permissions" && o?.body)).toBe(false);
  });
  it("requires a spending limit above zero for booking permissions", async () => {
    wrap(<Permissions />);
    await userEvent.click(await screen.findByRole("button", { name: /grant permission/i }));
    await userEvent.selectOptions(await screen.findByLabelText(/^agent$/i), "a1");
    await userEvent.click(screen.getByRole("checkbox", { name: /request bookings/i }));
    const spend = screen.getByLabelText(/maximum spend/i); await userEvent.clear(spend); await userEvent.type(spend, "0");
    const buttons = screen.getAllByRole("button", { name: /grant permission/i }); await userEvent.click(buttons[buttons.length - 1]);
    expect(await screen.findByText(/need a spending limit above ₹0/i)).toBeInTheDocument();
  });
  it("rejects non-numeric limits", async () => {
    wrap(<Permissions />);
    await userEvent.click(await screen.findByRole("button", { name: /grant permission/i }));
    await userEvent.selectOptions(await screen.findByLabelText(/^agent$/i), "a1");
    const spend = screen.getByLabelText(/maximum spend/i); await userEvent.clear(spend); await userEvent.type(spend, "12abc");
    const buttons = screen.getAllByRole("button", { name: /grant permission/i }); await userEvent.click(buttons[buttons.length - 1]);
    expect(await screen.findByText(/whole number of rupees/i)).toBeInTheDocument();
  });
});

describe("Agent registration validation", () => {
  it("requires a name of at least two characters", async () => {
    apiMock.mockResolvedValue([]);
    wrap(<Agents />);
    await userEvent.click(await screen.findByRole("button", { name: /register agent/i }));
    const submit = screen.getAllByRole("button", { name: /register agent/i }); await userEvent.click(submit[submit.length - 1]);
    expect(await screen.findByText(/at least 2 characters/i)).toBeInTheDocument();
    expect(apiMock.mock.calls.some(([p, o]) => p === "/agents" && o?.body)).toBe(false);
  });
  it("shows an empty state with a demo-agents shortcut", async () => {
    apiMock.mockResolvedValue([]);
    wrap(<Agents />);
    expect(await screen.findByText(/no agents match/i)).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /create demo agents/i })).toBeInTheDocument();
  });
});

describe("Credential verification page", () => {
  it("flags non-JSON input without calling the API", async () => {
    apiMock.mockResolvedValue([]);
    wrap(<Verify />);
    await userEvent.type(screen.getByLabelText(/credential json/i), "not json");
    await userEvent.click(screen.getByRole("button", { name: /verify credential/i }));
    expect(await screen.findByText(/paste a credential as a json object/i)).toBeInTheDocument();
    expect(apiMock.mock.calls.some(([p]) => p === "/credentials/verify")).toBe(false);
  });
  it("shows the verdict and each check from the server", async () => {
    apiMock.mockImplementation(async (p: string) => p === "/credentials/verify" ? { status: "INVALID_SIGNATURE", valid: false, checks: [{ name: "signature", passed: false, detail: "Ed25519 signature does not match credential contents" }], verified_at: "now", subject: null } : []);
    wrap(<Verify />);
    const ta = screen.getByLabelText(/credential json/i); await userEvent.click(ta); await userEvent.paste('{"a":1}');
    await userEvent.click(screen.getByRole("button", { name: /verify credential/i }));
    await waitFor(() => expect(screen.getByText("INVALID SIGNATURE")).toBeInTheDocument());
    expect(screen.getByText(/does not match credential contents/i)).toBeInTheDocument();
  });
  it("the tamper button edits the credential without re-signing", async () => {
    apiMock.mockResolvedValue([]);
    wrap(<Verify />);
    const ta = screen.getByLabelText(/credential json/i) as HTMLTextAreaElement; await userEvent.click(ta); await userEvent.paste('{"credentialSubject":{"capabilities":["search_hotels"]}}');
    await userEvent.click(screen.getByRole("button", { name: /tamper with it/i }));
    expect(ta.value).toContain("admin_override");
  });
});
