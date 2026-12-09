import { Alert, Box, Button, Card, CardActionArea, CardContent, Grid, Typography } from "@mui/material";
import {
  BarChart3,
  Database,
  History,
  type LucideIcon,
  PenSquare,
  ScanSearch,
  ShieldCheck,
} from "lucide-react";
import { Link as RouterLink } from "react-router-dom";
import { HBarChart } from "../../components/charts/HBarChart";
import { ActionBadge } from "../../components/common/ActionBadge";
import { PageHeader } from "../../components/common/PageHeader";
import { Section, StatCard } from "../../components/common/StatCard";
import { ErrorState, NotAvailable } from "../../components/common/States";
import { useHistory, usePolicy, useResults, useVersion } from "../../hooks/queries";
import { ACTIONS } from "../../types/api";
import { ACTION_META } from "../../utils/actions";
import { categoryLabel, dateTime, num } from "../../utils/format";

const LINKS: { to: string; title: string; text: string; icon: LucideIcon }[] = [
  { to: "/compose", title: "Create a post", text: "The check as a user meets it", icon: PenSquare },
  { to: "/policy", title: "Policy rules", text: "Thresholds, actions, sandbox", icon: ShieldCheck },
  { to: "/evaluation", title: "Model evaluation", text: "Committed results only", icon: BarChart3 },
  { to: "/datasets", title: "Datasets", text: "FineViP and PRISM facts", icon: Database },
];

export function DashboardPage() {
  const version = useVersion();
  const policy = usePolicy();
  const results = useResults();
  const historyOn = version.data?.history === true;
  const recent = useHistory({ limit: 100 }, historyOn);
  const items = recent.data?.items ?? [];
  const byAction = ACTIONS.map((a) => ({
    name: ACTION_META[a].label,
    count: items.filter((i) => i.action === a).length,
  }));
  const sm = results.data?.served_model;

  return (
    <>
      <PageHeader
        title="Dashboard"
        subtitle="One image + one caption → calibrated scores per privacy category → a written policy → one action. This app demonstrates the thesis; the thesis result is the M1–M4 comparison and the policy effect."
        actions={
          <>
            <Button
              component={RouterLink}
              to="/compose"
              variant="contained"
              startIcon={<PenSquare size={16} />}
            >
              Create a post
            </Button>
            <Button
              component={RouterLink}
              to="/analyze"
              variant="outlined"
              startIcon={<ScanSearch size={16} />}
            >
              Research analysis
            </Button>
          </>
        }
      />
      {version.isError && (
        <Box sx={{ mb: 3 }}>
          <ErrorState
            error={version.error}
            onRetry={() => version.refetch()}
            title="The API cannot be reached"
          />
        </Box>
      )}
      <Grid container spacing={2} sx={{ mb: 3 }}>
        <Grid size={{ xs: 12, sm: 6, lg: 3 }}>
          <StatCard
            label="Detector"
            value={version.data ? (version.data.detector === "model" ? "Model" : "Mock") : "…"}
            hint={version.data ? (version.data.model ?? "Phase 3 mock — not a model output") : undefined}
          />
        </Grid>
        <Grid size={{ xs: 12, sm: 6, lg: 3 }}>
          <StatCard
            label="Policy"
            value={policy.data?.version ?? "…"}
            hint={
              policy.data ? `status ${policy.data.status} · ${policy.data.rules.length} rules` : undefined
            }
          />
        </Grid>
        <Grid size={{ xs: 12, sm: 6, lg: 3 }}>
          <StatCard
            label="Served model · validation macro AP"
            value={sm?.available ? num(sm.val_macro_ap, 3) : "n/a"}
            hint={sm?.available ? "interim, not a thesis result" : "no model served"}
          />
        </Grid>
        <Grid size={{ xs: 12, sm: 6, lg: 3 }}>
          <StatCard
            label="Your saved analyses"
            value={historyOn ? (recent.data?.total ?? "…") : "off"}
            hint={
              historyOn
                ? `kept ${recent.data?.retention_days ?? 30} days, metadata only`
                : "history switched off on this server"
            }
          />
        </Grid>
      </Grid>

      <Grid container spacing={3}>
        <Grid size={{ xs: 12, md: 7 }}>
          <Section
            title="Your recent analyses"
            id="recent"
            actions={
              historyOn && (
                <Button component={RouterLink} to="/history" size="small" startIcon={<History size={14} />}>
                  All history
                </Button>
              )
            }
          >
            {!historyOn ? (
              <Typography color="text.secondary">History is switched off on this server.</Typography>
            ) : items.length === 0 ? (
              <Typography color="text.secondary">
                Nothing saved yet. Turn on “Save to history” when analysing.
              </Typography>
            ) : (
              <>
                <HBarChart
                  data={byAction}
                  series={[{ key: "count", label: "Analyses" }]}
                  ariaLabel="Your saved analyses by action"
                  integer
                  format={(v) => String(v)}
                />
                <Typography variant="caption" color="text.secondary">
                  Your own saved analyses (last {items.length}) — usage of the demo, not an evaluation result.
                </Typography>
                <Box component="ul" sx={{ listStyle: "none", p: 0, m: 0, mt: 2 }}>
                  {items.slice(0, 5).map((it) => (
                    <Box
                      component="li"
                      key={it.id}
                      sx={{
                        display: "flex",
                        gap: 1,
                        alignItems: "center",
                        py: 0.75,
                        borderTop: 1,
                        borderColor: "divider",
                        flexWrap: "wrap",
                      }}
                    >
                      <ActionBadge action={it.action} />
                      <Typography variant="body2" sx={{ flex: 1, minWidth: 120 }}>
                        {it.top_category ? categoryLabel(it.top_category) : "no category detected"} ·{" "}
                        {it.detector}
                      </Typography>
                      <Typography variant="caption" color="text.secondary">
                        {dateTime(it.created_at)}
                      </Typography>
                    </Box>
                  ))}
                </Box>
              </>
            )}
          </Section>
        </Grid>
        <Grid size={{ xs: 12, md: 5 }}>
          <Section title="Thesis results" id="thesis">
            {results.data?.evaluation.test.available ? (
              <Alert severity="success">
                Phase 5 test results are available on the Model Evaluation page.
              </Alert>
            ) : (
              <NotAvailable
                title="Test-set results"
                reason="The test split is used once, after the policy is frozen (policy-v1.0). Until then no thesis numbers are shown."
              />
            )}
          </Section>
          <Grid container spacing={2}>
            {LINKS.map((l) => {
              const Icon = l.icon;
              return (
                <Grid key={l.to} size={{ xs: 12, sm: 6 }}>
                  <Card sx={{ height: "100%" }}>
                    <CardActionArea component={RouterLink} to={l.to} sx={{ height: "100%" }}>
                      <CardContent>
                        <Icon size={20} aria-hidden />
                        <Typography sx={{ fontWeight: 650, mt: 1 }}>{l.title}</Typography>
                        <Typography variant="body2" color="text.secondary">
                          {l.text}
                        </Typography>
                      </CardContent>
                    </CardActionArea>
                  </Card>
                </Grid>
              );
            })}
          </Grid>
        </Grid>
      </Grid>
    </>
  );
}
