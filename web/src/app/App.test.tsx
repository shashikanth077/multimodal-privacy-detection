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

test("the sidebar offers the composer and all eight sections", async () => {
  renderApp("/");
  const nav = screen.getByRole("navigation", { name: "Main" });
  for (const label of [
    "Create Post",
    "Dashboard",
    "Privacy Analysis",
    "Detection Results",
    "Policy Rules",
    "Model Evaluation",
    "Dataset Explorer",
    "Analysis History",
    "Settings",
  ]) {
    expect(within(nav).getByRole("link", { name: label })).toBeInTheDocument();
  }
  expect(await screen.findByTestId("api-status")).toHaveTextContent("Mock detector");
});

test("upload → analyse → detection results with reasons and all categories", async () => {
  vi.mocked(analysis.analyzePost).mockResolvedValue({ ...analyzeResponse, analysis_id: "abc" });
  const { router } = renderApp("/analyze");
  await userEvent.click(screen.getByRole("button", { name: /analyse post/i }));
  expect(await screen.findByText("Please choose an image.")).toBeInTheDocument();
  expect(analysis.analyzePost).not.toHaveBeenCalled();

  await userEvent.upload(screen.getByLabelText("Image"), pngFile());
  await userEvent.type(screen.getByLabelText("Caption"), "Back from the hospital");
  await userEvent.click(screen.getByRole("button", { name: /analyse post/i }));
  await waitFor(() => expect(router.state.location.pathname).toBe("/results"));
  const req = vi.mocked(analysis.analyzePost).mock.calls[0][0];
  expect(req.caption).toBe("Back from the hospital");
  expect(req.save_history).toBe(false); // opt-in only
  expect(await screen.findByRole("status")).toHaveTextContent("Human review");
  expect(screen.getByRole("note")).toHaveTextContent(/mock results/i);
  expect(
    within(screen.getByRole("list", { name: "Findings" })).getByText(/health condition/),
  ).toBeInTheDocument();
  expect(screen.getByRole("table", { name: /per category/ })).toHaveTextContent("M03");
  expect(screen.getByText("Saved to history (scores and action only).")).toBeInTheDocument();
});

test("API errors are shown in plain words and nothing is invented", async () => {
  vi.mocked(analysis.analyzePost).mockRejectedValue(
    new ApiError(0, "The checking service cannot be reached."),
  );
  renderApp("/analyze");
  await userEvent.upload(screen.getByLabelText("Image"), pngFile());
  await userEvent.click(screen.getByRole("button", { name: /analyse post/i }));
  expect(await screen.findByText(/cannot be reached/)).toBeInTheDocument();
  expect(screen.queryByRole("status", { name: "" })).toBeNull();
});

test("demonstration mode is labelled and never calls the API", async () => {
  renderApp("/analyze", { demoMode: true });
  await userEvent.upload(screen.getByLabelText("Image"), pngFile());
  await userEvent.click(screen.getByRole("button", { name: /analyse post/i }));
  expect(await screen.findByText(/Demonstration mode: a fixed example/)).toBeInTheDocument();
  expect(analysis.analyzePost).not.toHaveBeenCalled();
});

test("detectors the API does not serve are disabled", async () => {
  vi.mocked(model.getVersion).mockResolvedValue(
    version({ detector: "model", model: "interim-m1", variants: ["M1"] }),
  );
  renderApp("/analyze");
  await waitFor(() => expect(screen.getByTestId("api-status")).toHaveTextContent("interim-m1"));
  await userEvent.click(screen.getByRole("combobox", { name: "Detector" }));
  expect(screen.getByRole("option", { name: /M2 · caption only/ })).toHaveAttribute("aria-disabled", "true");
});

test("policy page lists rules with the five-action ladder", async () => {
  renderApp("/policy");
  const table = await screen.findByRole("table", { name: /rules of policy mock-0/i });
  expect(within(table).getAllByRole("row")).toHaveLength(3);
  expect(screen.getByText("4. Block")).toBeInTheDocument();
  expect(screen.getByText(/Policy mock-0 · status mock/)).toBeInTheDocument();
});

test("evaluation page says 'not available yet' instead of numbers", async () => {
  renderApp("/evaluation");
  expect(await screen.findByText(/Model card: not available yet/)).toBeInTheDocument();
  expect(screen.getByText(/Phase 5 \(val\): not available yet/)).toBeInTheDocument();
});

test("history page explains when history is off", async () => {
  vi.mocked(model.getVersion).mockResolvedValue(version({ history: false }));
  renderApp("/history");
  expect(await screen.findByText("History is switched off on this server")).toBeInTheDocument();
  expect(history.listHistory).not.toHaveBeenCalled();
});
