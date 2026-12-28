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

const openTab = (name: RegExp) => userEvent.click(screen.getByRole("tab", { name }));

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
  // summary first: one card per category above its threshold, with the policy's reason
  expect(screen.getByRole("list", { name: "Things to check" })).toHaveTextContent("health condition");
  await openTab(/Policy recommendation/);
  const rules = screen.getByRole("table", { name: "Policy rules that matched" });
  expect(rules).toHaveTextContent("M03");
  expect(rules).toHaveTextContent("health condition");
  await openTab(/Image vs caption/);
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
  await screen.findByRole("tab", { name: /Image vs caption/ });
  await openTab(/Image vs caption/);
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
  await screen.findByRole("tab", { name: /Image vs caption/ });
  await openTab(/Image vs caption/);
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
  await openTab(/Image vs caption/);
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

test("datasets page shows the five-category label state from the API, never the test split", async () => {
  vi.mocked(evaluation.getDatasets).mockResolvedValue({
    datasets: [],
    label_inventory: null,
    labels: {
      available: true,
      schema_version: "post-labels-v2",
      taxonomy: [
        { id: "C3", name: "Health", tier: "high" },
        { id: "C5", name: "Minors", tier: "high" },
      ],
      mapping: { valid: true, rows: 35, mapped: 9, excluded: 26 },
      finevip_targets: {
        val: {
          items: 10,
          positives: { Health: 4 },
          items_without_any_target: 3,
          of_which_public: 1,
          of_which_only_labels_outside_the_taxonomy: 2,
        },
      },
      finevip_targets_note: "test split not counted",
      prism_eligibility: { posts: 7, eligible: 7, excluded_no_image: 0, excluded_no_caption: 0 },
      annotation: {
        valid: true,
        errors: 0,
        warnings: 1,
        sheets: [{ sheet: "pilot_a_blank.csv", posts: 40, annotated: 0, annotators: [], errors: 0 }],
        leakage: { profiles_in_two_splits: 0 },
        provenance: null,
      },
      power: {
        basis: "pilot sheets before adjudication",
        min_val_positives: 20,
        assumed_recall_for_ci: 0.8,
        n_posts: 1534,
        val_posts: 230,
        pilot_posts: { pilot_a: 40, pilot_b: 40 },
        categories: [
          {
            id: "C3",
            name: "Health",
            tier: "high",
            prevalence: 0.15,
            prevalence_low: 0.07,
            val_expected: 34.5,
            val_pessimistic: 16.1,
            recall_ci_halfwidth_val: 0.13,
            below_min: false,
          },
          { id: "C4", name: "Financial Information", tier: "low", below_min: null },
          {
            id: "C5",
            name: "Minors",
            tier: "high",
            prevalence: 0.05,
            prevalence_low: 0.01,
            val_expected: 11.5,
            val_pessimistic: 2.3,
            recall_ci_halfwidth_val: 0.25,
            below_min: true,
          },
        ],
        flagged: ["C5"],
        flagged_high_risk: ["C5"],
        provenance: null,
      },
      progress: [
        { id: "practice", label: "Practice set (A and B, 80%)", status: "in_progress", source: "x" },
        { id: "pilot", label: "Pilot agreement (40 posts)", status: "done", source: "y" },
      ],
      mapping_rows: [
        {
          source_label: "Health Condition-H",
          decision: "map",
          target_id: "C3",
          target: "Health",
          tier: "high",
        },
        { source_label: "Public-H", decision: "exclude", target_id: null, target: null, tier: null },
      ],
      quality: {
        practice: [{ annotator: "A", share_correct: 0.9, correct: 63, decisions: 70, passed: true }],
        agreements: [
          {
            kind: "pilot",
            n_items: 40,
            below_gate: ["C4"],
            categories: [
              {
                id: "C4",
                name: "Financial Information",
                kappa: 0.4,
                alpha: 0.41,
                positive_agreement: 0.5,
                negative_agreement: 0.97,
                pabak: 0.9,
                ac1: 0.93,
                meets_gate: false,
                n_both_assessable: 40,
              },
            ],
          },
        ],
        annotators: [
          {
            annotator: "A",
            done: 40,
            sessions: 1,
            median_seconds_per_post: 25,
            fast_share: 0,
            uncertain_share: 0.05,
            warnings: [],
          },
        ],
        reasons: null,
        data_card: false,
      },
      gate: "labels-v1",
      gate_frozen: false,
      reports: ["results/p1/audit.json"],
    },
  });
  renderApp("/research/datasets");
  expect(await screen.findByText("labels-v1: in progress (not frozen)")).toBeInTheDocument();
  const table = screen.getByRole("table", { name: "Target categories and tiers" });
  expect(within(table).getByText("Minors")).toBeInTheDocument();
  expect(within(table).getByText("FineViP val positives")).toBeInTheDocument();
  // a category the report has no count for says so instead of showing 0
  expect(within(table).getByText("not available yet")).toBeInTheDocument();
  expect(screen.queryByText(/FineViP test/)).toBeNull();
  expect(screen.getByText("pilot_a_blank.csv")).toBeInTheDocument();
  // pilot power check (D-102): flagged with an icon and a word, never colour alone
  const pw = screen.getByRole("table", { name: "Projected validation positives" });
  expect(within(pw).getByText("under 20: revisit")).toBeInTheDocument();
  expect(within(pw).getByText("enough")).toBeInTheDocument();
  expect(within(pw).getByText(/no assessable pilot post/)).toBeInTheDocument();
  expect(screen.getByText(/not a thesis result/)).toBeInTheDocument();
  // label quality (D-118): practice, agreement with PABAK, gate shown with icon + word
  expect(screen.getByText("Practice A: 90% correct — passed")).toBeInTheDocument();
  const ag = screen.getByRole("table", { name: "Agreement pilot" });
  expect(within(ag).getByText("below 0.60")).toBeInTheDocument();
  expect(within(ag).getByText("0.90")).toBeInTheDocument();
  expect(screen.getByText(/Data card: not available yet/)).toBeInTheDocument();
  const steps = screen.getByRole("list", { name: "Phase 1 progress" });
  expect(steps).toHaveTextContent("in progress");
  expect(steps).toHaveTextContent("done");
  const map = screen.getByRole("table", { name: "FineViP labels mapped to thesis categories" });
  expect(map).toHaveTextContent("C3 Health");
  expect(map).toHaveTextContent("excluded");
});

test("My Checks explains when it is switched off", async () => {
  vi.mocked(model.getVersion).mockResolvedValue(version({ history: false }));
  renderApp("/checks");
  expect(await screen.findByText("My Checks is switched off on this server")).toBeInTheDocument();
  expect(history.listHistory).not.toHaveBeenCalled();
});
