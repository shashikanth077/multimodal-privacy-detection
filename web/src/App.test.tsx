import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { afterEach, vi } from "vitest";
import { App } from "./App";
import type { AnalyzeResponse } from "./api/types";

afterEach(() => vi.restoreAllMocks());

const RESPONSE: AnalyzeResponse = {
  action: "request_review", policy_on: true, policy_version: "mock-0", detector: "M4", mock: true,
  findings: [
    { category: "health", score: 0.85, evidence: "both", image_region: { x: 0.1, y: 0.2, w: 0.3, h: 0.25 },
      caption_spans: [{ start: 14, end: 22 }], rule_id: "M03",
      reason: "The post may reveal a health condition. Please review before posting." },
    { category: "financial", score: 0.55, evidence: "caption", image_region: null,
      caption_spans: [], rule_id: null, reason: null },
  ],
};

function setup() {
  const qc = new QueryClient({ defaultOptions: { mutations: { retry: 0 } } });
  render(<QueryClientProvider client={qc}><App /></QueryClientProvider>);
  return userEvent.setup();
}
const png = () => new File([new Uint8Array([137, 80, 78, 71])], "post.png", { type: "image/png" });

test("shows the research-prototype note and keeps research settings closed", () => {
  setup();
  expect(screen.getByRole("note")).toHaveTextContent(/research prototype/i);
  expect(screen.getByText("Research settings").closest("details")).not.toHaveAttribute("open");
});

test("asks for an image before sending anything", async () => {
  const fetchSpy = vi.spyOn(globalThis, "fetch");
  const user = setup();
  await user.click(screen.getByRole("button", { name: /check my post/i }));
  expect(screen.getByRole("alert")).toHaveTextContent(/choose an image/i);
  expect(fetchSpy).not.toHaveBeenCalled();
});

test("rejects unsupported files in the browser", async () => {
  setup();
  // user-event drops files that do not match `accept`; a drag-and-drop or "all files" pick can still
  // deliver them, so fire the change event directly.
  fireEvent.change(screen.getByLabelText("Image"), { target: { files: [new File(["%PDF"], "a.pdf", { type: "application/pdf" })] } });
  expect(screen.getByRole("alert")).toHaveTextContent(/JPEG, PNG or WebP/);
});

test("sends the post and shows action, reason, evidence and highlights", async () => {
  const fetchSpy = vi.spyOn(globalThis, "fetch").mockResolvedValue(new Response(JSON.stringify(RESPONSE)));
  const user = setup();
  await user.upload(screen.getByLabelText("Image"), png());
  await user.type(screen.getByLabelText("Caption"), "Back from the hospital again");
  await user.click(screen.getByRole("button", { name: /check my post/i }));

  const status = await screen.findByRole("status");
  expect(status).toHaveTextContent("✋");
  expect(status).toHaveTextContent("Please review"); // icon + word, not colour alone
  const body = fetchSpy.mock.calls[0][1]!.body as FormData;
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
  const fetchSpy = vi.spyOn(globalThis, "fetch").mockResolvedValue(new Response(JSON.stringify(
    { ...RESPONSE, action: "specific_warning", policy_on: false, policy_version: "off", detector: "M2" })));
  const user = setup();
  await user.upload(screen.getByLabelText("Image"), png());
  await user.click(screen.getByText("Research settings"));
  await user.selectOptions(screen.getByLabelText("Detector"), "M2");
  await user.click(screen.getByLabelText(/apply the written policy/i));
  await user.click(screen.getByRole("button", { name: /check my post/i }));
  await screen.findByRole("status");
  const body = fetchSpy.mock.calls[0][1]!.body as FormData;
  expect(body.get("variant")).toBe("M2");
  expect(body.get("policy_on")).toBe("false");
  expect(screen.getByText(/model only/)).toBeInTheDocument();
});

test("explains API errors in plain words", async () => {
  vi.spyOn(globalThis, "fetch").mockResolvedValue(new Response("{}", { status: 413 }));
  const user = setup();
  await user.upload(screen.getByLabelText("Image"), png());
  await user.click(screen.getByRole("button", { name: /check my post/i }));
  expect(await screen.findByText(/too large/i)).toBeInTheDocument();
});

test("explains an unreachable service", async () => {
  vi.spyOn(globalThis, "fetch").mockRejectedValue(new TypeError("network"));
  const user = setup();
  await user.upload(screen.getByLabelText("Image"), png());
  await user.click(screen.getByRole("button", { name: /check my post/i }));
  expect(await screen.findByText(/cannot be reached/i)).toBeInTheDocument();
});
