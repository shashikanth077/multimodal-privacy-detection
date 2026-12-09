import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { afterEach, vi } from "vitest";
import { App } from "./App";
import type { AnalyzeResponse, Policy, VersionInfo } from "./api/types";

afterEach(() => vi.restoreAllMocks());

const RESPONSE: AnalyzeResponse = {
  action: "request_review", policy_on: true, policy_version: "mock-0", detector: "M4", mock: true, model: null,
  findings: [
    { category: "health", score: 0.85, evidence: "both", image_region: { x: 0.1, y: 0.2, w: 0.3, h: 0.25 },
      caption_spans: [{ start: 14, end: 22 }], rule_id: "M03",
      reason: "The post may reveal a health condition. Please review before posting." },
    { category: "financial", score: 0.55, evidence: "caption", image_region: null,
      caption_spans: [], rule_id: null, reason: null },
  ],
};

const MOCK_VERSION: VersionInfo = {
  app_version: "0.1.0", git_sha: "abc", environment: "test", policy_version: "mock-0",
  detector: "mock", model: null, variants: ["M1", "M2", "M3", "M4"],
};

// Routes fetch by URL: /version answers the capabilities, /analyze the given result.
function mockApi(analyzeResult: () => Promise<Response>, version: VersionInfo = MOCK_VERSION) {
  return vi.spyOn(globalThis, "fetch").mockImplementation((input) =>
    String(input).endsWith("/version")
      ? Promise.resolve(new Response(JSON.stringify(version)))
      : analyzeResult());
}
const analyzeBody = (spy: ReturnType<typeof mockApi>) =>
  spy.mock.calls.find((c) => String(c[0]).endsWith("/analyze"))![1]!.body as FormData;

function setup() {
  const qc = new QueryClient({ defaultOptions: { mutations: { retry: 0 } } });
  render(<QueryClientProvider client={qc}><App /></QueryClientProvider>);
  return userEvent.setup();
}
const png = () => new File([new Uint8Array([137, 80, 78, 71])], "post.png", { type: "image/png" });

test("shows the research-prototype note and keeps research settings closed", () => {
  mockApi(() => Promise.reject(new Error("unused")));
  setup();
  expect(screen.getByRole("note")).toHaveTextContent(/research prototype/i);
  expect(screen.getByText("Research settings").closest("details")).not.toHaveAttribute("open");
});

test("asks for an image before sending anything", async () => {
  const fetchSpy = mockApi(() => Promise.reject(new Error("should not be called")));
  const user = setup();
  await user.click(screen.getByRole("button", { name: /check my post/i }));
  expect(screen.getByRole("alert")).toHaveTextContent(/choose an image/i);
  expect(fetchSpy.mock.calls.filter((c) => String(c[0]).endsWith("/analyze"))).toHaveLength(0);
});

test("rejects unsupported files in the browser", async () => {
  setup();
  // user-event drops files that do not match `accept`; a drag-and-drop or "all files" pick can still
  // deliver them, so fire the change event directly.
  fireEvent.change(screen.getByLabelText("Image"), { target: { files: [new File(["%PDF"], "a.pdf", { type: "application/pdf" })] } });
  expect(screen.getByRole("alert")).toHaveTextContent(/JPEG, PNG or WebP/);
});

test("sends the post and shows action, reason, evidence and highlights", async () => {
  const fetchSpy = mockApi(() => Promise.resolve(new Response(JSON.stringify(RESPONSE))));
  const user = setup();
  await user.upload(screen.getByLabelText("Image"), png());
  await user.type(screen.getByLabelText("Caption"), "Back from the hospital again");
  await user.click(screen.getByRole("button", { name: /check my post/i }));

  const status = await screen.findByRole("status");
  expect(status).toHaveTextContent("✋");
  expect(status).toHaveTextContent("Please review"); // icon + word, not colour alone
  const body = analyzeBody(fetchSpy);
  expect(body.get("caption")).toBe("Back from the hospital again");
  expect(body.get("variant")).toBe("M4");
  expect(body.get("policy_on")).toBe("true");

  const cards = within(screen.getByRole("list", { name: "Findings" })).getAllByRole("listitem");
  expect(cards[0].textContent!.indexOf("health condition")).toBeLessThan(cards[0].textContent!.indexOf("high confidence"));
  expect(within(cards[0]).getByText("high confidence")).toHaveAttribute("title", "score 0.85");
  expect(cards[0].querySelector("mark")).toHaveTextContent(/^hospital$/);
  expect(cards[1]).toHaveTextContent("medium confidence");
  const region = screen.getByTestId("region");
  expect(region).toHaveStyle({ left: "10%", top: "20%", width: "30%", height: "25%" });
  expect(screen.getByText(/mock results/i)).toBeInTheDocument();
  await waitFor(() => expect(screen.getByRole("heading", { level: 2 })).toHaveFocus());
});

test("research settings change the detector and switch the policy off", async () => {
  const fetchSpy = mockApi(() => Promise.resolve(new Response(JSON.stringify(
    { ...RESPONSE, action: "specific_warning", policy_on: false, policy_version: "off", detector: "M2" }))));
  const user = setup();
  await user.upload(screen.getByLabelText("Image"), png());
  await user.click(screen.getByText("Research settings"));
  await user.selectOptions(screen.getByLabelText("Detector"), "M2");
  await user.click(screen.getByLabelText(/apply the written policy/i));
  await user.click(screen.getByRole("button", { name: /check my post/i }));
  await screen.findByRole("status");
  const body = analyzeBody(fetchSpy);
  expect(body.get("variant")).toBe("M2");
  expect(body.get("policy_on")).toBe("false");
  expect(screen.getByText(/model only/)).toBeInTheDocument();
});

test("explains API errors in plain words", async () => {
  mockApi(() => Promise.resolve(new Response("{}", { status: 413 })));
  const user = setup();
  await user.upload(screen.getByLabelText("Image"), png());
  await user.click(screen.getByRole("button", { name: /check my post/i }));
  expect(await screen.findByText(/too large/i)).toBeInTheDocument();
});

test("explains an unreachable service", async () => {
  mockApi(() => Promise.reject(new TypeError("network")));
  const user = setup();
  await user.upload(screen.getByLabelText("Image"), png());
  await user.click(screen.getByRole("button", { name: /check my post/i }));
  expect(await screen.findByText(/cannot be reached/i)).toBeInTheDocument();
});

const INTERIM: VersionInfo = { ...MOCK_VERSION, detector: "model", model: "interim-m1-clip-b32-v0.1",
  policy_version: "interim-0.1", variants: ["M1"] };

test("with the interim model only M1 can be chosen, others say why", async () => {
  const fetchSpy = mockApi(() => Promise.resolve(new Response(JSON.stringify({
    ...RESPONSE, action: "specific_warning", detector: "M1", mock: false,
    model: "interim-m1-clip-b32-v0.1", policy_version: "interim-0.1",
    findings: [{ category: "Minors", score: 0.83, evidence: "image", image_region: null,
      caption_spans: [], rule_id: "I21", reason: "The photo may show a child. Please review before posting." }],
  }))), INTERIM);
  const user = setup();
  await user.click(screen.getByText("Research settings"));
  const select = screen.getByLabelText("Detector") as HTMLSelectElement;
  await waitFor(() => expect(select.value).toBe("M1"));
  expect(screen.getByRole("option", { name: /M4 · early fusion \(needs the thesis labels\)/ })).toBeDisabled();
  await user.upload(screen.getByLabelText("Image"), png());
  await user.click(screen.getByRole("button", { name: /check my post/i }));
  await screen.findByRole("status");
  expect(analyzeBody(fetchSpy).get("variant")).toBe("M1");
  expect(screen.getByText(/model interim-m1-clip-b32-v0.1 \(interim/)).toBeInTheDocument();
  expect(screen.queryByText(/mock results/)).not.toBeInTheDocument();
});

test("explains an unavailable detector (409)", async () => {
  mockApi(() => Promise.resolve(new Response("{}", { status: 409 })));
  const user = setup();
  await user.upload(screen.getByLabelText("Image"), png());
  await user.click(screen.getByRole("button", { name: /check my post/i }));
  expect(await screen.findByText(/not available yet/i)).toBeInTheDocument();
});

const POLICY: Policy = {
  version: "mock-0", status: "mock", categories: { health: "high", financial: "low" },
  baseline: { warn_at_least: 0.5 },
  rules: [
    { id: "M03", category: "health", risk: "high", action: "request_review", source: "placeholder (mock)",
      reason: "The post may reveal a health condition. Please review before posting.",
      when: { score_at_least: 0.5, score_below: null, evidence: ["image", "caption", "both"], disagreement_at_least: null } },
    { id: "M06", category: "financial", risk: "low", action: "specific_warning", source: "placeholder (mock)",
      reason: "The post may reveal financial information.",
      when: { score_at_least: 0.6, score_below: null, evidence: ["caption"], disagreement_at_least: null } },
  ],
};

test("the Policy screen shows the served rules with icon and word, read from /policy", async () => {
  const spy = vi.spyOn(globalThis, "fetch").mockImplementation((input) =>
    Promise.resolve(new Response(JSON.stringify(String(input).endsWith("/policy") ? POLICY : MOCK_VERSION))));
  const user = setup();
  await user.click(screen.getByRole("button", { name: "Policy" }));
  expect(screen.getByRole("button", { name: "Policy" })).toHaveAttribute("aria-pressed", "true");
  const table = await screen.findByRole("table", { name: /rules of policy mock-0/i });
  const rows = within(table).getAllByRole("row");
  expect(rows).toHaveLength(3);
  expect(rows[1]).toHaveTextContent("✋ Please review");
  expect(rows[2]).toHaveTextContent("found in the caption");
  expect(screen.getByText(/placeholder rules for the demo/i)).toBeInTheDocument();
  expect(spy.mock.calls.some((c) => String(c[0]).endsWith("/policy"))).toBe(true);
  await user.click(screen.getByRole("button", { name: "Check a post" }));
  expect(screen.getByLabelText("Caption", { exact: true })).toBeInTheDocument();
});
