import { screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { vi } from "vitest";
import * as analysis from "../../services/analysisService";
import * as history from "../../services/historyService";
import * as model from "../../services/modelService";
import { analyzeResponse, version } from "../../test/fixtures";
import { pngFile, renderApp } from "../../test/render";
import type { Action, AnalyzeResponse } from "../../types/api";

vi.mock("../../services/modelService");
vi.mock("../../services/analysisService");
vi.mock("../../services/historyService");

const CAPTION = "Back from the hospital";

beforeEach(() => {
  vi.mocked(model.getVersion).mockResolvedValue(version());
  vi.mocked(history.listHistory).mockResolvedValue({
    enabled: true,
    retention_days: 30,
    total: 0,
    items: [],
  });
});

function respond(action: Action, over: Partial<AnalyzeResponse> = {}) {
  vi.mocked(analysis.analyzePost).mockResolvedValue({ ...analyzeResponse, action, ...over });
}

async function writeAndPost() {
  const r = renderApp("/compose");
  await waitFor(() => expect(model.getVersion).toHaveBeenCalled());
  await userEvent.upload(screen.getByLabelText("Image"), pngFile());
  await userEvent.type(screen.getByLabelText("Caption"), CAPTION);
  await userEvent.click(screen.getByRole("button", { name: "Post" }));
  return r;
}

test("allow → post is simulated, nothing published", async () => {
  respond("no_warning", { findings: [] });
  await writeAndPost();
  const req = vi.mocked(analysis.analyzePost).mock.calls[0][0];
  expect(req.policy_on).toBe(true); // the user view always applies the policy
  expect(req.save_history).toBe(false);
  await userEvent.click(await screen.findByRole("button", { name: "Post" }));
  expect(await screen.findByText(/Posted \(simulated\)/, { selector: "h2" })).toBeInTheDocument();
});

test("warn → reasons first, then 'Post anyway'", async () => {
  respond("specific_warning");
  await writeAndPost();
  expect(await screen.findByRole("list", { name: "Reasons" })).toHaveTextContent("health condition");
  expect(screen.getByRole("button", { name: "Post anyway" })).toBeEnabled();
});

test("review → posting needs an explicit confirmation", async () => {
  respond("request_review");
  await writeAndPost();
  const post = await screen.findByRole("button", { name: "Post after review" });
  expect(post).toBeDisabled();
  await userEvent.click(screen.getByLabelText(/I have reviewed/));
  expect(post).toBeEnabled();
});

test("block → no way to post, only edit", async () => {
  respond("block");
  await writeAndPost();
  expect(await screen.findByText("This post cannot be posted as it is")).toBeInTheDocument();
  for (const name of ["Post", "Post anyway", "Post after review", "Post masked version"]) {
    expect(screen.queryByRole("button", { name })).toBeNull();
  }
  await userEvent.click(screen.getByRole("button", { name: "Edit post" }));
  expect(screen.getByRole("button", { name: "Post" })).toBeInTheDocument();
});

test("mask → preview hides exactly the flagged words and regions", async () => {
  respond("mask_redact", {
    findings: [
      {
        ...analyzeResponse.findings[0],
        category: "financial",
        caption_spans: [{ start: 14, end: 22 }],
        image_region: { x: 0.1, y: 0.1, w: 0.3, h: 0.3 },
      },
    ],
    categories: [
      { ...analyzeResponse.categories[1], detected: true, score: 0.9, action: "mask_redact", rule_id: "M07" },
    ],
  });
  await writeAndPost();
  await screen.findByRole("button", { name: "Post masked version" });
  expect(screen.getByTestId("post-caption")).toHaveTextContent("Back from the ████████");
  expect(screen.getAllByTestId("masked-region")).toHaveLength(1);
});

test("mask without location is reported, not faked", async () => {
  respond("mask_redact", {
    findings: [
      { ...analyzeResponse.findings[0], category: "financial", caption_spans: [], image_region: null },
    ],
    categories: [
      { ...analyzeResponse.categories[1], detected: true, score: 0.9, action: "mask_redact", rule_id: "M07" },
    ],
  });
  await writeAndPost();
  expect(await screen.findByText(/did not say where/)).toBeInTheDocument();
  expect(screen.queryByRole("button", { name: "Post masked version" })).toBeNull();
});

test("editing the caption after a check asks for a new check", async () => {
  respond("specific_warning");
  await writeAndPost();
  await screen.findByRole("button", { name: "Post anyway" });
  await userEvent.type(screen.getByLabelText("Caption"), "!");
  expect(screen.queryByRole("button", { name: "Post anyway" })).toBeNull();
  expect(screen.getByRole("button", { name: "Post" })).toBeInTheDocument();
});
