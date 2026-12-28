import {
  alpha,
  Alert,
  Box,
  Button,
  Card,
  CardContent,
  Grid,
  Tab,
  Tabs,
  Typography,
  useTheme,
} from "@mui/material";
import { useQuery } from "@tanstack/react-query";
import { CheckCircle2, PenLine, Plus } from "lucide-react";
import { useState } from "react";
import { Link as RouterLink, useNavigate, useSearchParams } from "react-router-dom";
import { useAnalysisRun } from "../../app/analysisStore";
import { ProvenanceBanner } from "../../components/common/Banners";
import { PageHeader } from "../../components/common/PageHeader";
import { Section } from "../../components/common/StatCard";
import { EmptyState, ErrorState, LoadingState } from "../../components/common/States";
import { getHistoryItem } from "../../services/historyService";
import type { Action, CategoryResult, Finding, HistoryItem } from "../../types/api";
import { ACTION_META, toneColor, USER_HEADLINE } from "../../utils/actions";
import { dateTime } from "../../utils/format";
import { DecisionPipeline } from "../results/DecisionPipeline";
import { CaptionHighlights, ImageWithRegions } from "../results/Evidence";
import { Comparison, PolicyRecommendation, Predictions, ThingsToCheck } from "./sections";

export function ReportPage() {
  const [params] = useSearchParams();
  const id = params.get("history");
  return id ? <SavedReport id={id} /> : <LatestReport />;
}

/** The headline a person reads first: the policy's recommendation in plain words. */
function Overall({
  action,
  children,
  facts,
  unread,
}: {
  action: Action;
  children?: React.ReactNode;
  /** The caption was written but nothing read it: never call the post "fine to share". */
  unread?: boolean;
  /** Short label/value pairs taken from the API response (never computed beyond counting). */
  facts?: { label: string; value: string }[];
}) {
  const theme = useTheme();
  const m = ACTION_META[action];
  const h =
    unread && action === "no_warning"
      ? {
          title: "No warning from the image check",
          body: "Your caption was not checked: the caption model is not trained yet. Read the caption yourself before you post.",
        }
      : USER_HEADLINE[action];
  const Icon = m.icon;
  const color = toneColor(m.tone, theme.palette.mode);
  const dark = theme.palette.mode === "dark";
  return (
    <Box
      sx={{
        mb: 3,
        borderRadius: 4,
        overflow: "hidden",
        border: `1px solid ${alpha(color, 0.45)}`,
        bgcolor: "background.paper",
        boxShadow: dark ? "none" : `0 12px 32px -18px ${alpha(color, 0.55)}`,
      }}
    >
      <Box
        role="status"
        sx={{
          display: "flex",
          gap: { xs: 1.5, sm: 2.5 },
          alignItems: "flex-start",
          p: { xs: 2, sm: 3 },
          background: `linear-gradient(135deg, ${alpha(color, dark ? 0.2 : 0.1)}, ${alpha(color, 0.02)} 70%)`,
          borderTop: `5px solid ${color}`,
        }}
      >
        <Box
          aria-hidden
          sx={{
            flexShrink: 0,
            display: "grid",
            placeItems: "center",
            width: { xs: 48, sm: 60 },
            height: { xs: 48, sm: 60 },
            borderRadius: "50%",
            bgcolor: alpha(color, dark ? 0.25 : 0.14),
            color,
          }}
        >
          <Icon size={30} />
        </Box>
        <Box sx={{ minWidth: 0 }}>
          <Typography variant="overline" sx={{ color }}>
            Recommendation: {m.label}
          </Typography>
          <Typography
            variant="h2"
            component="p"
            sx={{ fontSize: { xs: "1.35rem", sm: "1.6rem" }, letterSpacing: "-0.02em" }}
          >
            {h.title}
          </Typography>
          <Typography sx={{ mt: 0.5 }} color="text.secondary">
            {h.body}
          </Typography>
          {unread && action !== "no_warning" && (
            <Typography variant="body2" sx={{ mt: 0.5, fontWeight: 600 }}>
              Only the image was checked; your caption was not read.
            </Typography>
          )}
          {children}
        </Box>
      </Box>
      {facts && facts.length > 0 && (
        <Box
          component="dl"
          sx={{
            m: 0,
            display: "grid",
            gridTemplateColumns: { xs: "1fr 1fr", sm: `repeat(${facts.length}, 1fr)` },
            borderTop: `1px solid ${theme.palette.divider}`,
          }}
        >
          {facts.map((f, i) => (
            <Box
              key={f.label}
              sx={{
                px: { xs: 2, sm: 3 },
                py: 1.5,
                minWidth: 0,
                borderLeft: { sm: i ? `1px solid ${theme.palette.divider}` : "none" },
                borderTop: { xs: i > 1 ? `1px solid ${theme.palette.divider}` : "none", sm: "none" },
              }}
            >
              <Typography component="dt" variant="caption" color="text.secondary">
                {f.label}
              </Typography>
              <Typography component="dd" sx={{ m: 0, fontWeight: 650, wordBreak: "break-word" }}>
                {f.value}
              </Typography>
            </Box>
          ))}
        </Box>
      )}
    </Box>
  );
}

function LatestReport() {
  const { run, setRun, setDraft } = useAnalysisRun();
  const navigate = useNavigate();
  const [reviewed, setReviewed] = useState(false);
  const [tab, setTab] = useState(0);
  if (!run)
    return (
      <>
        <PageHeader title="Privacy report" />
        <Card>
          <EmptyState
            title="No check yet"
            action={
              <Button component={RouterLink} to="/" variant="contained">
                Check a post
              </Button>
            }
          >
            Reports live only in this browser tab and disappear when you reload the page.
          </EmptyState>
        </Card>
      </>
    );
  const r = run.response;
  const withThreshold = r.categories.filter((c) => c.threshold !== null);
  const read = r.inputs_checked ?? [];
  const unread = Boolean(run.caption.trim()) && !run.demo && !read.includes("caption");
  const facts = [
    {
      label: "Checked",
      value: read.length ? read.map((x) => (x === "image" ? "image" : "caption")).join(" + ") : "nothing",
    },
    {
      label: "Above threshold",
      value: `${r.categories.filter((c) => c.above_threshold).length} of ${withThreshold.length} categories`,
    },
    { label: "Detector", value: r.caption_baseline ? `${r.detector} + caption keywords` : r.detector },
    { label: "Policy", value: r.policy_version },
  ];
  const newPost = () => {
    setRun(null);
    setDraft({ image: null, caption: "" });
    navigate("/");
  };
  return (
    <>
      <PageHeader
        title="Your privacy report"
        subtitle={`Checked ${dateTime(run.at)}. Nothing was published.`}
        actions={
          <>
            <Button component={RouterLink} to="/" variant="outlined" startIcon={<PenLine size={16} />}>
              Edit post
            </Button>
            <Button color="inherit" onClick={newPost} startIcon={<Plus size={16} />}>
              Check a new post
            </Button>
          </>
        }
      />
      <Overall action={r.action} facts={run.demo ? undefined : facts} unread={unread}>
        <Box sx={{ mt: 1.5, display: "flex", gap: 1, alignItems: "center", flexWrap: "wrap" }}>
          {reviewed ? (
            <Typography
              role="status"
              sx={{ display: "flex", gap: 0.75, alignItems: "center", fontWeight: 600 }}
            >
              <CheckCircle2 size={18} aria-hidden /> Marked as reviewed in this tab. Whether and how you post
              is up to you.
            </Typography>
          ) : (
            <>
              <Button
                variant="contained"
                onClick={() => setReviewed(true)}
                startIcon={<CheckCircle2 size={16} />}
              >
                Mark as reviewed
              </Button>
              <Typography variant="body2" color="text.secondary">
                Only a note for you in this tab: nothing is sent or saved.
              </Typography>
            </>
          )}
        </Box>
        {r.analysis_id && (
          <Typography variant="body2" color="text.secondary" sx={{ mt: 1 }}>
            Saved to My Checks (scores and recommendation only).
          </Typography>
        )}
      </Overall>
      <Box sx={{ mb: 3 }}>
        <ProvenanceBanner response={r} demo={run.demo} />
      </Box>

      <Grid container spacing={3}>
        <Grid size={{ xs: 12, md: 5 }}>
          <Section title="Your post" id="post">
            {run.imageUrl && <ImageWithRegions src={run.imageUrl} findings={r.findings} />}
            <Box sx={{ mt: 2 }}>
              <CaptionHighlights caption={run.caption} findings={r.findings} />
            </Box>
            <Typography variant="body2" color="text.secondary" sx={{ mt: 1.5 }}>
              {locationNote(r.findings)}
            </Typography>
          </Section>
        </Grid>
        <Grid size={{ xs: 12, md: 7 }}>
          <Section title="Things to check" id="found">
            <ThingsToCheck rows={r.categories} findings={r.findings} />
          </Section>
        </Grid>
      </Grid>

      <Card component="section" aria-labelledby="details-h" sx={{ mb: 3 }}>
        <Box sx={{ px: { xs: 2, sm: 2.5 }, pt: 2 }}>
          <Typography variant="h2" id="details-h">
            Details
          </Typography>
          <Typography variant="body2" color="text.secondary" sx={{ mt: 0.5 }}>
            The detector's scores and the policy's recommendation are kept apart: first what was predicted,
            then which written rule turned it into a recommendation.
          </Typography>
        </Box>
        <Tabs
          value={tab}
          onChange={(_, v: number) => setTab(v)}
          variant="scrollable"
          allowScrollButtonsMobile
          aria-label="Report details"
          sx={{ px: { xs: 1, sm: 1.5 }, borderBottom: 1, borderColor: "divider" }}
        >
          {DETAIL_TABS.map((t, i) => (
            <Tab key={t} label={t} id={`detail-tab-${i}`} aria-controls={`detail-panel-${i}`} />
          ))}
        </Tabs>
        <CardContent>
          <div role="tabpanel" id="detail-panel-0" aria-labelledby="detail-tab-0" hidden={tab !== 0}>
            {tab === 0 && (
              <>
                <Typography variant="body2" color="text.secondary" sx={{ mb: 1.5 }}>
                  Detector {r.detector}
                  {r.caption_baseline
                    ? " on the image; caption rows come from the keyword baseline (score 1 = a listed word was found)"
                    : ""}
                  . These are scores only; the recommendation comes from the written policy.
                </Typography>
                <Predictions rows={r.categories} />
              </>
            )}
          </div>
          <div role="tabpanel" id="detail-panel-1" aria-labelledby="detail-tab-1" hidden={tab !== 1}>
            {tab === 1 &&
              (r.policy_on ? (
                <PolicyRecommendation
                  rows={r.categories}
                  findings={r.findings}
                  action={r.action}
                  policyVersion={r.policy_version}
                />
              ) : (
                <Typography color="text.secondary">The policy was switched off for this check.</Typography>
              ))}
          </div>
          <div role="tabpanel" id="detail-panel-2" aria-labelledby="detail-tab-2" hidden={tab !== 2}>
            {tab === 2 &&
              (r.comparison ? (
                <Comparison views={r.comparison} />
              ) : (
                <Typography color="text.secondary">
                  {run.demo
                    ? "Not available in demonstration mode: no detector ran."
                    : "This check did not include the comparison."}
                </Typography>
              ))}
          </div>
          <div role="tabpanel" id="detail-panel-3" aria-labelledby="detail-tab-3" hidden={tab !== 3}>
            {tab === 3 && <DecisionPipeline r={r} />}
          </div>
        </CardContent>
      </Card>
    </>
  );
}

const DETAIL_TABS = [
  "1 · Detector predictions",
  "2 · Policy recommendation",
  "3 · Image vs caption",
  "4 · How it was decided",
];

/** Say only what the API located: boxes on the image, marked words in the caption, or nothing. */
function locationNote(findings: Finding[]): string {
  const boxes = findings.some((f) => f.image_region);
  const words = findings.some((f) => f.caption_spans.length);
  if (boxes && words)
    return "Boxes on the image and marked words in the caption show where a finding was located.";
  if (boxes) return "Boxes on the image show where a finding was located.";
  if (words)
    return "Marked words in the caption are the ones that matched. The image check gives no locations, so nothing is drawn on the image.";
  return "The detector returned no locations for this post, so nothing is marked.";
}

function fromHistory(item: HistoryItem): CategoryResult[] {
  return item.categories.map((c) => ({
    ...c,
    risk: c.risk as CategoryResult["risk"],
    detected: c.score > 0,
    evidence: null,
    above_threshold: c.threshold !== null && c.score > 0 && c.score >= c.threshold,
  }));
}

function SavedReport({ id }: { id: string }) {
  const q = useQuery({ queryKey: ["history-item", id], queryFn: () => getHistoryItem(id) });
  return (
    <>
      <PageHeader
        title="Saved check"
        subtitle="My Checks keeps metadata only: no image, no caption and no evidence, so only scores and the recommendation are shown."
        actions={
          <Button component={RouterLink} to="/checks" color="inherit">
            Back to My Checks
          </Button>
        }
      />
      {q.isLoading && <LoadingState />}
      {q.isError && <ErrorState error={q.error} onRetry={() => q.refetch()} />}
      {q.data && (
        <>
          <Overall action={q.data.action}>
            <Typography variant="body2" color="text.secondary" sx={{ mt: 1 }}>
              Saved {dateTime(q.data.created_at)} · detector {q.data.detector} ·{" "}
              {q.data.mock ? "mock detector" : q.data.model} · policy {q.data.policy_version}
            </Typography>
          </Overall>
          {q.data.mock && (
            <Alert severity="warning" sx={{ mb: 3 }}>
              Saved from the mock detector: placeholder scores, not a model output.
            </Alert>
          )}
          <Section title="1. What the detector predicted" id="predictions">
            <Predictions rows={fromHistory(q.data)} />
          </Section>
          <Section title="2. What the policy recommended" id="policy">
            <PolicyRecommendation
              rows={fromHistory(q.data)}
              findings={[]}
              action={q.data.action}
              policyVersion={q.data.policy_version}
            />
            <Typography variant="body2" color="text.secondary" sx={{ mt: 1 }}>
              Reasons are not stored; the rule id points to the reason in the policy.
            </Typography>
          </Section>
          <Card>
            <CardContent>
              <Typography variant="body2" color="text.secondary">
                The image/caption comparison is not saved.
              </Typography>
            </CardContent>
          </Card>
        </>
      )}
    </>
  );
}
