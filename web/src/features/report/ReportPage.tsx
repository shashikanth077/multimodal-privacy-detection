import { Alert, Box, Button, Card, CardContent, Grid, Typography, useTheme } from "@mui/material";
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
import type { Action, CategoryResult, HistoryItem } from "../../types/api";
import { ACTION_META, toneColor, USER_HEADLINE } from "../../utils/actions";
import { dateTime } from "../../utils/format";
import { DecisionPipeline } from "../results/DecisionPipeline";
import { CaptionHighlights, ImageWithRegions } from "../results/Evidence";
import { Comparison, EvidenceGroups, PolicyRecommendation, Predictions } from "./sections";

export function ReportPage() {
  const [params] = useSearchParams();
  const id = params.get("history");
  return id ? <SavedReport id={id} /> : <LatestReport />;
}

/** The headline a person reads first: the policy's recommendation in plain words. */
function Overall({ action, children }: { action: Action; children?: React.ReactNode }) {
  const theme = useTheme();
  const m = ACTION_META[action];
  const h = USER_HEADLINE[action];
  const Icon = m.icon;
  const color = toneColor(m.tone, theme.palette.mode);
  return (
    <Box
      role="status"
      sx={{
        display: "flex",
        gap: 2,
        alignItems: "flex-start",
        p: { xs: 2, sm: 2.5 },
        mb: 3,
        borderRadius: 3,
        border: `2px solid ${color}`,
        bgcolor: theme.palette.mode === "dark" ? "transparent" : `${color}0d`,
      }}
    >
      <Icon size={36} color={color} aria-hidden />
      <Box sx={{ minWidth: 0 }}>
        <Typography variant="overline" sx={{ color, fontWeight: 700 }}>
          Recommendation: {m.label}
        </Typography>
        <Typography variant="h2" component="p" sx={{ fontSize: "1.35rem" }}>
          {h.title}
        </Typography>
        <Typography sx={{ mt: 0.5 }}>{h.body}</Typography>
        {children}
      </Box>
    </Box>
  );
}

function LatestReport() {
  const { run, setRun, setDraft } = useAnalysisRun();
  const navigate = useNavigate();
  const [reviewed, setReviewed] = useState(false);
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
      <Overall action={r.action}>
        <Box sx={{ mt: 1.5, display: "flex", gap: 1, alignItems: "center", flexWrap: "wrap" }}>
          {reviewed ? (
            <Typography
              role="status"
              sx={{ display: "flex", gap: 0.75, alignItems: "center", fontWeight: 600 }}
            >
              <CheckCircle2 size={18} aria-hidden /> Marked as reviewed. Whether and how you post is up to
              you.
            </Typography>
          ) : (
            <Button size="small" variant="contained" onClick={() => setReviewed(true)}>
              I have reviewed this
            </Button>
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
        <Grid size={{ xs: 12, md: 6 }}>
          <Section title="Your post" id="post">
            {run.imageUrl && <ImageWithRegions src={run.imageUrl} findings={r.findings} />}
            <Box sx={{ mt: 2 }}>
              <CaptionHighlights caption={run.caption} findings={r.findings} />
            </Box>
            <Typography variant="body2" color="text.secondary" sx={{ mt: 1.5 }}>
              {r.findings.some((f) => f.image_region || f.caption_spans.length)
                ? "Boxes and marks show where the detector located a finding."
                : "The detector returned no locations for this post, so nothing is marked."}
            </Typography>
          </Section>
        </Grid>
        <Grid size={{ xs: 12, md: 6 }}>
          <Section title="What was found" id="found">
            <EvidenceGroups findings={r.findings} />
          </Section>
        </Grid>
      </Grid>

      <Section title="1. What the detector predicted" id="predictions">
        <Typography variant="body2" color="text.secondary" sx={{ mb: 1.5 }}>
          Detector {r.detector}. These are scores only; the recommendation comes from the written policy
          below.
        </Typography>
        <Predictions rows={r.categories} />
      </Section>

      <Section title="2. What the policy recommends" id="policy">
        {r.policy_on ? (
          <PolicyRecommendation
            rows={r.categories}
            findings={r.findings}
            action={r.action}
            policyVersion={r.policy_version}
          />
        ) : (
          <Typography color="text.secondary">The policy was switched off for this check.</Typography>
        )}
      </Section>

      <Section title="3. Image, caption and both together" id="comparison">
        {r.comparison ? (
          <Comparison views={r.comparison} />
        ) : (
          <Typography color="text.secondary">
            {run.demo
              ? "Not available in demonstration mode: no detector ran."
              : "This check did not include the comparison."}
          </Typography>
        )}
      </Section>

      <Section title="4. How the recommendation was made" id="how">
        <DecisionPipeline r={r} />
      </Section>
    </>
  );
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
