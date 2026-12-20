import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { vi } from "vitest";
import * as analysis from "../services/analysisService";
import * as evaluation from "../services/evaluationService";
import * as history from "../services/historyService";
import * as model from "../services/modelService";
import * as policyService from "../services/policyService";
import { ApiError } from "../services/apiClient";
import { analyzeResponse, policy, version } from "../test/fixtures";
import type { AnalyzeResponse, ModalityView } from "../types/api";
import { pngFile, renderApp } from "../test/render";

vi.mock("../services/modelService");
vi.mock("../services/policyService");
vi.mock("../services/analysisService");
vi.mock("../services/historyService");
vi.mock("../services/evaluationService");

beforeEach(() => {
  vi.mocked(model.getVersion).mockResolvedValue(version());
  vi.mocked(policyService.getPolicy).mockResolvedValue(policy);
  vi.mocked(history.listHistory).mockResolvedValue({
    enabled: true,
    retention_days: 30,
    total: 0,
    items: [],
  });
  vi.mocked(evaluation.getResults).mockResolvedValue({
    served_model: { available: false, reason: "the API serves the mock detector (no model)" },
    evaluation: {
      val: {
        available: false,
        split: "val",
        reason: "no run",
        command: "uv run python -m ppc.evaluation.run --split val",
      },
      test: {
        available: false,
        split: "test",
        reason: "no run",
        command: "uv run python -m ppc.evaluation.run --split test",
      },
    },
  });
  vi.mocked(evaluation.getDatasets).mockResolvedValue({ datasets: [], label_inventory: null });
});

const view = (v: ModalityView["view"], over: Partial<ModalityView> = {}): ModalityView => ({
  view: v,
  detector: v === "image" ? "M1" : v === "caption" ? "M2" : "M4",
  available: true,
  reason: null,
  action: "no_warning",
  findings: [],
  categories: [],
  ...over,
});

async function checkPost(path = "/", settings = {}) {
  const r = renderApp(path, settings);
  await waitFor(() => expect(model.getVersion).toHaveBeenCalled());
  await userEvent.upload(screen.getByLabelText("Image"), pngFile());
  await userEvent.type(screen.getByLabelText("Caption"), "Back from the hospital");
  await userEvent.click(screen.getByRole("button", { name: "Check My Post" }));
  return r;
}

test("the user area has three places and a separate research link", async () => {
  renderApp("/");
  const nav = screen.getAllByRole("navigation", { name: "Main" })[0];
  for (const label of ["Check a post", "My Checks", "How It Works"])
    expect(within(nav).getByRole("link", { name: label })).toBeInTheDocument();
  expect(screen.getByRole("link", { name: /Research & Models/ })).toHaveAttribute("href", "/research");
  expect(
    screen.getByRole("heading", { level: 1, name: "Before you share, check what you reveal." }),
  ).toBeInTheDocument();
  expect(screen.getByText(/This app does not publish/)).toBeInTheDocument();
});

test("check → report keeps predictions apart from the policy recommendation", async () => {
  const comparison = [
    view("image", {
      categories: [{ ...analyzeResponse.categories[0], score: 0.1, above_threshold: false, rule_id: null }],
    }),
    view("caption", { action: "request_review", categories: analyzeResponse.categories }),
    view("combined", { action: "request_review", categories: analyzeResponse.categories }),
  ];
  vi.mocked(analysis.analyzePost).mockResolvedValue({ ...analyzeResponse, comparison, analysis_id: "abc" });
  const { router } = await checkPost();
  await waitFor(() => expect(router.state.location.pathname).toBe("/report"));
  const req = vi.mocked(analysis.analyzePost).mock.calls[0][0];
  expect(req).toMatchObject({ variant: "M4", policy_on: true, compare: true, save_history: false });

  expect(await screen.findByText("Please review before sharing")).toBeInTheDocument();
  expect(screen.getByText(/Recommendation: Request for review/)).toBeInTheDocument();
  expect(screen.getByRole("table", { name: "Detector predictions per category" })).toHaveTextContent(
    "Health",
  );
  const rules = screen.getByRole("table", { name: "Policy rules that matched" });
  expect(rules).toHaveTextContent("M03");
  expect(rules).toHaveTextContent("health condition");
  expect(screen.getByTestId("view-image")).toHaveTextContent("No warning");
  expect(screen.getByTestId("view-caption")).toHaveTextContent("Request for review");
  expect(screen.getByText(/disagree on Health/)).toBeInTheDocument();
  expect(screen.getByText(/Saved to My Checks/)).toBeInTheDocument();

  await userEvent.click(screen.getByRole("link", { name: "Edit post" }));
  expect(await screen.findByLabelText("Caption")).toHaveValue("Back from the hospital");
});

test("unavailable views say why and no disagreement is claimed", async () => {
  const comparison = [
    view("image", { categories: analyzeResponse.categories, action: "request_review" }),
    view("caption", { available: false, action: null, reason: "not served until labels-v1" }),
    view("combined", { available: false, action: null, reason: "not served until labels-v1" }),
  ];
  vi.mocked(analysis.analyzePost).mockResolvedValue({
    ...analyzeResponse,
    detector: "M1",
    comparison,
  } as AnalyzeResponse);
  vi.mocked(model.getVersion).mockResolvedValue(
    version({ detector: "model", model: "interim-m1", variants: ["M1"] }),
  );
  await checkPost();
  expect(await screen.findByTestId("view-caption")).toHaveTextContent("Not trained yet");
  expect(screen.getByTestId("view-combined")).toHaveTextContent(/M3 \(late fusion\) and M4/);
  expect(vi.mocked(analysis.analyzePost).mock.calls[0][0].variant).toBe("M1");
  expect(screen.getByText(/cannot be compared here/)).toBeInTheDocument();
  expect(screen.queryByText(/disagree on/)).toBeNull();
});

test("an unread caption is never called fine to share (D-095)", async () => {
  vi.mocked(analysis.analyzePost).mockResolvedValue({
    ...analyzeResponse,
    action: "no_warning",
    detector: "M1",
    inputs_checked: ["image"],
    findings: [],
  } as AnalyzeResponse);
  vi.mocked(model.getVersion).mockResolvedValue(
    version({ detector: "model", model: "interim-m1", variants: ["M1"] }),
  );
  await checkPost();
  expect(await screen.findByText("No warning from the image check")).toBeInTheDocument();
  expect(screen.getByText(/Your caption was not checked/)).toBeInTheDocument();
  expect(screen.queryByText("Looks fine to share")).toBeNull();
});

test("the caption keyword baseline is labelled as a word list, not M2", async () => {
  vi.mocked(analysis.analyzePost).mockResolvedValue({
    ...analyzeResponse,
    detector: "M1",
    model: "interim-m1",
    mock: false,
    inputs_checked: ["image", "caption"],
    caption_baseline: "caption-keywords kw-1",
    comparison: [
      view("image", { categories: analyzeResponse.categories }),
      view("caption", { detector: "KW", action: "specific_warning", categories: analyzeResponse.categories }),
      view("combined", { available: false, action: null, reason: "not served until labels-v1" }),
    ],
  } as AnalyzeResponse);
  vi.mocked(model.getVersion).mockResolvedValue(
    version({ detector: "model", model: "interim-m1", variants: ["M1"] }),
  );
  await checkPost();
  const cap = await screen.findByTestId("view-caption");
  expect(cap).toHaveTextContent("keyword baseline");
  expect(cap).toHaveTextContent(/not a trained model/);
  expect(screen.getByText(/caption was read by a keyword baseline/)).toBeInTheDocument();
});

test("a check sent before /version answers waits for it and never guesses M4", async () => {
  // Cold start: /version is still pending when the user presses Check My Post.
  let answer: (v: ReturnType<typeof version>) => void = () => {};
  vi.mocked(model.getVersion).mockReturnValue(new Promise((r) => (answer = r)));
  vi.mocked(analysis.analyzePost).mockResolvedValue({
    ...analyzeResponse,
    detector: "M1",
  } as AnalyzeResponse);
  await checkPost();
  expect(analysis.analyzePost).not.toHaveBeenCalled();
  answer(version({ detector: "model", model: "interim-m1", variants: ["M1"] }));
  await waitFor(() => expect(analysis.analyzePost).toHaveBeenCalled());
  expect(vi.mocked(analysis.analyzePost).mock.calls[0][0].variant).toBe("M1");
});

test("API errors are shown in plain words and no report is invented", async () => {
  vi.mocked(analysis.analyzePost).mockRejectedValue(
    new ApiError(0, "The checking service cannot be reached."),
  );
  const { router } = await checkPost();
  expect(await screen.findByText(/cannot be reached/)).toBeInTheDocument();
  expect(router.state.location.pathname).toBe("/");
});

test("demonstration mode is labelled and never calls the API", async () => {
  await checkPost("/", { demoMode: true });
  expect(await screen.findByText(/Demonstration mode: a fixed example/)).toBeInTheDocument();
  expect(screen.getByText(/Not available in demonstration mode/)).toBeInTheDocument();
  expect(analysis.analyzePost).not.toHaveBeenCalled();
});

test("research check: detectors the API does not serve are disabled", async () => {
  vi.mocked(model.getVersion).mockResolvedValue(
    version({ detector: "model", model: "interim-m1", variants: ["M1"] }),
  );
  renderApp("/research/check");
  await waitFor(() => expect(screen.getByTestId("api-status")).toHaveTextContent("interim-m1"));
  await userEvent.click(screen.getByRole("combobox", { name: "Detector" }));
  expect(screen.getByRole("option", { name: /M2 · caption only/ })).toHaveAttribute("aria-disabled", "true");
});

test("research area: models, and a policy ladder with the three thesis actions only", async () => {
  renderApp("/research");
  expect(await screen.findByRole("table", { name: "Detectors" })).toHaveTextContent("Early fusion");
  expect(await screen.findByText(/Model card: not available yet/)).toBeInTheDocument();

  renderApp("/research/policy");
  const table = await screen.findByRole("table", { name: /rules of policy mock-0/i });
  expect(within(table).getAllByRole("row")).toHaveLength(3);
  expect(screen.queryByText(/Block/)).toBeNull();
  expect(screen.queryByText(/Mask/)).toBeNull();
});

test("evaluation page says 'not available yet' instead of numbers", async () => {
  renderApp("/research/evaluation");
  expect(await screen.findByText(/Phase 5 \(val\): not available yet/)).toBeInTheDocument();
});

test("My Checks explains when it is switched off", async () => {
  vi.mocked(model.getVersion).mockResolvedValue(version({ history: false }));
  renderApp("/checks");
  expect(await screen.findByText("My Checks is switched off on this server")).toBeInTheDocument();
  expect(history.listHistory).not.toHaveBeenCalled();
});
