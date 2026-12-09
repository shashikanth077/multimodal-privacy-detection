import {
  Alert,
  Box,
  Chip,
  Grid,
  Tab,
  Table,
  TableBody,
  TableCell,
  TableContainer,
  TableHead,
  TableRow,
  Tabs,
  Typography,
} from "@mui/material";
import { useState } from "react";
import { HBarChart } from "../../components/charts/HBarChart";
import { PageHeader } from "../../components/common/PageHeader";
import { Section, StatCard } from "../../components/common/StatCard";
import { ErrorState, LoadingState, NotAvailable } from "../../components/common/States";
import { useResults } from "../../hooks/queries";
import type { Evaluation, Interval, ServedModel, SourceBlock } from "../../types/api";
import { categoryLabel, num } from "../../utils/format";

const ci = (i?: Interval) =>
  !i || i.estimate === null
    ? "n/a"
    : `${num(i.estimate, 3)} [${num(i.low, 3)}, ${num(i.high, 3)}]${i.unstable ? " ⚠" : ""}`;

export function EvaluationPage() {
  const q = useResults();
  const [split, setSplit] = useState<"val" | "test">("val");
  return (
    <>
      <PageHeader
        title="Model Evaluation"
        subtitle="Every number on this page is read from a committed result file. Where a run has not happened yet, the page says so instead of showing a number."
      />
      {q.isLoading && <LoadingState rows={5} />}
      {q.isError && <ErrorState error={q.error} onRetry={() => q.refetch()} />}
      {q.data && (
        <>
          <ServedModelCard m={q.data.served_model} />
          <Section title="Thesis evaluation (Phase 5)" id="p5">
            <Tabs value={split} onChange={(_, v) => setSplit(v)} sx={{ mb: 2 }} aria-label="Split">
              <Tab value="val" label="Validation (rehearsal)" />
              <Tab value="test" label="Test (single frozen run)" />
            </Tabs>
            <EvaluationView e={q.data.evaluation[split]} />
          </Section>
        </>
      )}
    </>
  );
}

function ServedModelCard({ m }: { m: ServedModel }) {
  if (!m.available)
    return (
      <Section title="Served model" id="model">
        <NotAvailable
          title="Model card"
          reason={`${m.reason}. Scores in the app come from the Phase 3 mock.`}
        />
      </Section>
    );
  const per = m.per_category ?? {};
  const rows = Object.entries(per).map(([c, v]) => ({
    name: categoryLabel(c),
    ap: v.val_ap,
    threshold: v.threshold,
  }));
  return (
    <Section title={`Served model: ${m.name}`} id="model">
      {m.not_for && (
        <Alert severity="warning" sx={{ mb: 2 }}>
          Not for: {m.not_for}
        </Alert>
      )}
      <Grid container spacing={2} sx={{ mb: 2 }}>
        <Grid size={{ xs: 12, sm: 4 }}>
          <StatCard
            label="Validation macro AP"
            value={num(m.val_macro_ap, 3)}
            hint="from the bundle's model.json"
          />
        </Grid>
        <Grid size={{ xs: 12, sm: 4 }}>
          <StatCard
            label="Kind · variants"
            value={`${m.kind ?? "model"} · ${(m.variants ?? []).join(", ")}`}
          />
        </Grid>
        <Grid size={{ xs: 12, sm: 4 }}>
          <StatCard label="Policy generated" value={m.policy_version ?? "n/a"} hint={m.calibration} />
        </Grid>
      </Grid>
      {rows.length > 0 && (
        <>
          <Typography variant="h3" sx={{ mb: 1 }}>
            Validation AP and chosen threshold per category
          </Typography>
          <HBarChart
            data={rows}
            series={[
              { key: "ap", label: "Validation AP" },
              { key: "threshold", label: "Threshold (validation)" },
            ]}
            domain={[0, 1]}
            ariaLabel="Validation average precision and threshold per category"
            format={(v) => v.toFixed(2)}
          />
          <TableContainer sx={{ mt: 2, overflowX: "auto" }}>
            <Table size="small" aria-label="Per-category validation metrics">
              <TableHead>
                <TableRow>
                  <TableCell>Category</TableCell>
                  <TableCell align="right">Val AP</TableCell>
                  <TableCell align="right">ECE before → after</TableCell>
                  <TableCell align="right">Threshold</TableCell>
                  <TableCell align="right">Recall at threshold</TableCell>
                  <TableCell align="right">Val positives</TableCell>
                </TableRow>
              </TableHead>
              <TableBody>
                {Object.entries(per).map(([c, v]) => (
                  <TableRow key={c}>
                    <TableCell>{categoryLabel(c)}</TableCell>
                    <TableCell align="right">{num(v.val_ap, 3)}</TableCell>
                    <TableCell align="right">
                      {num(v.ece_before, 3)} → {num(v.ece_after, 3)}
                    </TableCell>
                    <TableCell align="right">{num(v.threshold, 2)}</TableCell>
                    <TableCell align="right">{num(v.recall_at_threshold, 2)}</TableCell>
                    <TableCell align="right">{v.val_positives}</TableCell>
                  </TableRow>
                ))}
              </TableBody>
            </Table>
          </TableContainer>
        </>
      )}
      <Typography variant="body2" color="text.secondary" sx={{ mt: 1 }}>
        {m.label_space} · {m.data}
        {m.provenance?.git_sha && ` · trained at commit ${m.provenance.git_sha.slice(0, 8)}`}
      </Typography>
    </Section>
  );
}

function EvaluationView({ e }: { e: Evaluation }) {
  if (!e.available)
    return <NotAvailable title={`Phase 5 (${e.split})`} reason={e.reason} command={e.command} />;
  return (
    <Box>
      {e.rehearsal && (
        <Alert severity="warning" sx={{ mb: 2 }}>
          REHEARSAL on validation — these are not the thesis test results.
        </Alert>
      )}
      <Typography variant="body2" color="text.secondary" sx={{ mb: 2 }}>
        Policy {e.policy?.version} ({e.policy?.status}) · models {e.models.join(", ")} · seeds{" "}
        {e.seeds.join(", ")}
        {e.provenance?.git_sha && ` · commit ${e.provenance.git_sha.slice(0, 8)}`}. 95% cluster-bootstrap
        intervals; ⚠ = unstable interval. Synthetic and real sources are reported separately.
      </Typography>
      {Object.entries(e.by_source).map(([src, b]) => (
        <SourceView key={src} src={src} b={b} />
      ))}
    </Box>
  );
}

function SourceView({ src, b }: { src: string; b: SourceBlock }) {
  const models = Object.keys(b.rq1 ?? {});
  return (
    <Box sx={{ mb: 4 }}>
      <Typography variant="h3" sx={{ mb: 1 }}>
        Source: {src} <Chip size="small" label={`${b.n_posts} posts · ${b.n_groups} groups`} sx={{ ml: 1 }} />
      </Typography>
      <TableContainer sx={{ overflowX: "auto" }}>
        <Table size="small" aria-label={`RQ1 detection metrics on ${src}`}>
          <TableHead>
            <TableRow>
              <TableCell>Model</TableCell>
              <TableCell>Macro F1</TableCell>
              <TableCell>Macro AP</TableCell>
              <TableCell>High-risk recall</TableCell>
              <TableCell>Macro ECE</TableCell>
            </TableRow>
          </TableHead>
          <TableBody>
            {models.map((m) => (
              <TableRow key={m}>
                <TableCell sx={{ fontWeight: 600 }}>{m}</TableCell>
                <TableCell>{ci(b.rq1![m].macro_f1)}</TableCell>
                <TableCell>{ci(b.rq1![m].macro_ap)}</TableCell>
                <TableCell>{ci(b.rq1![m].high_risk_recall)}</TableCell>
                <TableCell>{num(b.calibration?.[m]?.macro_ece, 3)}</TableCell>
              </TableRow>
            ))}
          </TableBody>
        </Table>
      </TableContainer>
      {models.length > 0 && (
        <Box sx={{ mt: 2 }}>
          <HBarChart
            data={models.map((m) => ({
              name: m,
              f1: b.rq1![m].macro_f1.estimate,
              ap: b.rq1![m].macro_ap.estimate,
            }))}
            series={[
              { key: "f1", label: "Macro F1" },
              { key: "ap", label: "Macro AP" },
            ]}
            domain={[0, 1]}
            ariaLabel={`Macro F1 and AP per model on ${src}`}
            format={(v) => v.toFixed(2)}
          />
        </Box>
      )}
      {b.rq2 && Object.keys(b.rq2).length > 0 && (
        <TableContainer sx={{ mt: 2, overflowX: "auto" }}>
          <Table size="small" aria-label={`RQ2 paired comparisons on ${src}`}>
            <TableHead>
              <TableRow>
                <TableCell>Comparison</TableCell>
                <TableCell>Difference [95% CI]</TableCell>
                <TableCell>p (Holm)</TableCell>
              </TableRow>
            </TableHead>
            <TableBody>
              {Object.entries(b.rq2).map(([k, v]) => (
                <TableRow key={k}>
                  <TableCell>{k}</TableCell>
                  <TableCell>
                    {num(v.difference, 3)} [{num(v.low, 3)}, {num(v.high, 3)}]
                  </TableCell>
                  <TableCell>{num(v.p_holm ?? null, 3)}</TableCell>
                </TableRow>
              ))}
            </TableBody>
          </Table>
        </TableContainer>
      )}
    </Box>
  );
}
