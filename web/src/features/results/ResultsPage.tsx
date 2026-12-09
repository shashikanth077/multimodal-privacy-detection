import { Alert, Box, Button, Card, CardContent, Grid, List, ListItem, Typography } from "@mui/material";
import { useQuery } from "@tanstack/react-query";
import { ScanSearch } from "lucide-react";
import { Link as RouterLink, useSearchParams } from "react-router-dom";
import { useAnalysisRun } from "../../app/analysisStore";
import { DecisionBanner } from "../../components/common/ActionBadge";
import { ProvenanceBanner } from "../../components/common/Banners";
import { PageHeader } from "../../components/common/PageHeader";
import { Section } from "../../components/common/StatCard";
import { EmptyState, ErrorState, LoadingState } from "../../components/common/States";
import { CategoryTable } from "../../components/tables/CategoryTable";
import { getHistoryItem } from "../../services/historyService";
import { EVIDENCE_LABEL } from "../../utils/actions";
import { categoryLabel, dateTime, riskWord } from "../../utils/format";
import { DecisionPipeline } from "./DecisionPipeline";
import { CaptionHighlights, ImageWithRegions } from "./Evidence";

export function ResultsPage() {
  const [params] = useSearchParams();
  const historyId = params.get("history");
  return historyId ? <HistoryResult id={historyId} /> : <LatestResult />;
}

function LatestResult() {
  const { run, setRun } = useAnalysisRun();
  if (!run)
    return (
      <>
        <PageHeader title="Check details" />
        <Card>
          <EmptyState
            title="No result yet"
            action={
              <Button
                component={RouterLink}
                to="/research/check"
                variant="contained"
                startIcon={<ScanSearch size={16} />}
              >
                Analyse a post
              </Button>
            }
          >
            Results live only in this browser tab. Reloading the page clears them; saved history keeps
            metadata only.
          </EmptyState>
        </Card>
      </>
    );
  const r = run.response;
  const reasons = r.findings.filter((f) => f.reason);
  return (
    <>
      <PageHeader
        title="Check details"
        subtitle={`${run.fileName} · ${dateTime(run.at)} · detector ${r.detector} · policy ${r.policy_on ? r.policy_version : "off (baseline)"}`}
        actions={
          <>
            <Button component={RouterLink} to="/research/check" variant="contained">
              Check another post
            </Button>
            <Button color="inherit" onClick={() => setRun(null)}>
              Clear result
            </Button>
          </>
        }
      />
      <Box sx={{ display: "grid", gap: 2, mb: 3 }}>
        <ProvenanceBanner response={r} demo={run.demo} />
        <DecisionBanner action={r.action}>
          {r.analysis_id && (
            <Typography variant="body2" color="text.secondary" sx={{ mt: 1 }}>
              Saved to history (scores and action only).
            </Typography>
          )}
        </DecisionBanner>
      </Box>

      <Section title="Why" id="why">
        {reasons.length ? (
          <List aria-label="Findings" disablePadding>
            {reasons.map((f) => (
              <ListItem key={f.category} divider sx={{ display: "block", px: 0 }}>
                <Typography sx={{ fontWeight: 600 }}>{f.reason}</Typography>
                <Typography variant="body2" color="text.secondary">
                  {categoryLabel(f.category)} · {riskWord(f.score)} ({f.score.toFixed(2)}) · seen in{" "}
                  {EVIDENCE_LABEL[f.evidence]} · rule <span className="mono">{f.rule_id}</span>
                </Typography>
              </ListItem>
            ))}
          </List>
        ) : (
          <Typography color="text.secondary">
            {r.policy_on
              ? "No rule of the policy fired for this post."
              : "Policy switched off: the model-only baseline gives no reasons, only scores."}
          </Typography>
        )}
      </Section>

      <Section title="How the decision was made" id="pipeline">
        <DecisionPipeline r={r} />
      </Section>

      <Section title="All categories" id="categories">
        <CategoryTable rows={r.categories} caption="Scores, thresholds and actions per category" />
        <Typography variant="body2" color="text.secondary" sx={{ mt: 1.5 }}>
          The black tick marks the lowest threshold at which a rule of the policy can act on that category.
          The action comes from the policy engine: a rule may also require a modality or an uncertain band.
        </Typography>
      </Section>

      <Grid container spacing={3}>
        <Grid size={{ xs: 12, md: 6 }}>
          <Section title="Image" id="image">
            {run.imageUrl ? (
              <ImageWithRegions src={run.imageUrl} findings={r.findings} />
            ) : (
              <Typography>No preview.</Typography>
            )}
          </Section>
        </Grid>
        <Grid size={{ xs: 12, md: 6 }}>
          <Section title="Caption" id="caption">
            <CaptionHighlights caption={run.caption} findings={r.findings} />
          </Section>
        </Grid>
      </Grid>
    </>
  );
}

function HistoryResult({ id }: { id: string }) {
  const q = useQuery({ queryKey: ["history-item", id], queryFn: () => getHistoryItem(id) });
  return (
    <>
      <PageHeader
        title="Check details"
        subtitle="A saved analysis. History keeps metadata only: no image, no caption, no evidence spans."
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
          <Box sx={{ display: "grid", gap: 2, mb: 3 }}>
            {q.data.mock && (
              <Alert severity="warning">Saved from the mock detector: not a model output.</Alert>
            )}
            <DecisionBanner action={q.data.action} />
          </Box>
          <Section title="How the decision was made" id="pipeline">
            <DecisionPipeline
              r={{
                ...q.data,
                categories: q.data.categories.map((c) => ({
                  ...c,
                  risk: c.risk as "low" | "high",
                  detected: c.score > 0,
                  evidence: null,
                  above_threshold: c.threshold !== null && c.score >= c.threshold && c.score > 0,
                })),
              }}
            />
          </Section>
          <Section title="All categories" id="categories">
            <Typography variant="body2" color="text.secondary" sx={{ mb: 1 }}>
              Saved {dateTime(q.data.created_at)} · {q.data.detector} · {q.data.mock ? "mock" : q.data.model}{" "}
              · policy {q.data.policy_on ? q.data.policy_version : "off"}
            </Typography>
            <CardContent sx={{ p: 0 }}>
              <CategoryTable
                rows={q.data.categories.map((c) => ({ ...c, detected: c.score > 0, evidence: null }))}
                caption="Saved scores, thresholds and actions"
              />
            </CardContent>
          </Section>
        </>
      )}
    </>
  );
}
