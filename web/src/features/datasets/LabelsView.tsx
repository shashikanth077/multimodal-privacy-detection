import {
  Alert,
  Box,
  Chip,
  Grid,
  Table,
  TableBody,
  TableCell,
  TableContainer,
  TableHead,
  TableRow,
  Typography,
} from "@mui/material";
import { CheckCircle2, Lock, LockOpen, TriangleAlert } from "lucide-react";
import { Section, StatCard } from "../../components/common/StatCard";
import { NotAvailable } from "../../components/common/States";
import type { LabelsInfo, PowerInfo, QualityInfo } from "../../types/api";
import { count, num, pct } from "../../utils/format";

function Gate({ ok }: { ok: boolean | null }) {
  if (ok === null) return <>not defined</>;
  return (
    <Chip
      size="small"
      variant="outlined"
      icon={ok ? <CheckCircle2 size={14} /> : <TriangleAlert size={14} />}
      label={ok ? "κ ≥ 0.60" : "below 0.60"}
    />
  );
}

/** Practice scores, agreement with prevalence-robust measures, annotator statistics (D-118). */
function QualityView({ quality }: { quality?: QualityInfo | null }) {
  if (!quality)
    return (
      <NotAvailable
        title="Label quality"
        reason="no practice, agreement or annotator report is committed yet"
        command="uv run python scripts/run_pipeline.py --phase 1"
      />
    );
  return (
    <>
      {quality.practice.length > 0 && (
        <Box sx={{ display: "flex", flexWrap: "wrap", gap: 1, mb: 2 }}>
          {quality.practice.map((p) => (
            <Chip
              key={p.annotator}
              variant="outlined"
              icon={p.passed ? <CheckCircle2 size={16} /> : <TriangleAlert size={16} />}
              label={`Practice ${p.annotator}: ${pct(p.share_correct)} correct — ${
                p.passed === null ? "unfinished" : p.passed ? "passed" : "not passed yet"
              }`}
            />
          ))}
        </Box>
      )}
      {quality.agreements.map((a) => (
        <TableContainer key={a.kind} sx={{ mb: 2 }}>
          <Typography variant="body2" sx={{ mb: 0.5 }}>
            Agreement — {a.kind}: {count(a.n_items)} posts. κ is the gate; the other measures stay readable
            when a category is rare.
          </Typography>
          <Table size="small" aria-label={`Agreement ${a.kind}`}>
            <TableHead>
              <TableRow>
                <TableCell>Id</TableCell>
                <TableCell>Category</TableCell>
                <TableCell align="right">κ</TableCell>
                <TableCell align="right">α</TableCell>
                <TableCell align="right">Pos. agr.</TableCell>
                <TableCell align="right">PABAK</TableCell>
                <TableCell align="right">AC1</TableCell>
                <TableCell>Gate</TableCell>
              </TableRow>
            </TableHead>
            <TableBody>
              {a.categories.map((c) => (
                <TableRow key={c.id}>
                  <TableCell className="mono">{c.id}</TableCell>
                  <TableCell>{c.name ?? "—"}</TableCell>
                  <TableCell align="right">{num(c.kappa)}</TableCell>
                  <TableCell align="right">{num(c.alpha)}</TableCell>
                  <TableCell align="right">{num(c.positive_agreement)}</TableCell>
                  <TableCell align="right">{num(c.pabak)}</TableCell>
                  <TableCell align="right">{num(c.ac1)}</TableCell>
                  <TableCell>
                    <Gate ok={c.meets_gate} />
                  </TableCell>
                </TableRow>
              ))}
            </TableBody>
          </Table>
        </TableContainer>
      ))}
      {quality.annotators.map((q) => (
        <Typography key={q.annotator} variant="body2" sx={{ mb: 0.5 }}>
          Annotator {q.annotator}: {count(q.done)} posts in {count(q.sessions)} sessions, median{" "}
          {num(q.median_seconds_per_post, 0)} s per post, {pct(q.fast_share)} very fast,{" "}
          {pct(q.uncertain_share)} uncertain.{" "}
          {q.warnings.length > 0
            ? `${q.warnings.length} to look at: ${q.warnings.join("; ")}`
            : "No warnings."}
        </Typography>
      ))}
      {quality.reasons && (
        <Typography variant="body2" sx={{ mb: 0.5 }}>
          Adjudication: {count(quality.reasons.conflicts)} conflicting labels,{" "}
          {count(quality.reasons.not_coded)} without a reason code yet.
        </Typography>
      )}
      <Typography variant="caption" color="text.secondary" component="p">
        Data card:{" "}
        {quality.data_card
          ? "results/p1/data_card.md"
          : "not available yet (generated after the final splits)"}
      </Typography>
    </>
  );
}

/** Pilot prevalence → projected validation positives (D-020, D-102). Planning estimate only. */
function PowerView({ power }: { power?: PowerInfo | null }) {
  if (!power)
    return (
      <NotAvailable
        title="Prevalence and power check"
        reason="the pilot sheets are not annotated yet"
        command="uv run python scripts/run_pipeline.py --stages labels.power"
      />
    );
  const min = power.min_val_positives ?? 20;
  return (
    <>
      <Typography variant="body2" color="text.secondary" sx={{ mb: 1 }}>
        Planning estimate from the pilot (
        {Object.entries(power.pilot_posts)
          .map(([k, v]) => `${k}: ${count(v)} posts`)
          .join(", ")}
        ), before adjudication: not a thesis result. Projected on {count(power.val_posts)} validation posts; a
        category under {count(min)} validation positives is revisited before splits-v1 is frozen (D-020).
      </Typography>
      <TableContainer sx={{ mb: 2 }}>
        <Table size="small" aria-label="Projected validation positives">
          <TableHead>
            <TableRow>
              <TableCell>Id</TableCell>
              <TableCell>Category</TableCell>
              <TableCell>Tier</TableCell>
              <TableCell align="right">Pilot prevalence</TableCell>
              <TableCell align="right">Val positives (expected · pessimistic)</TableCell>
              <TableCell align="right">Recall CI ±</TableCell>
              <TableCell>Check</TableCell>
            </TableRow>
          </TableHead>
          <TableBody>
            {power.categories.map((c) => (
              <TableRow key={c.id}>
                <TableCell className="mono">{c.id}</TableCell>
                <TableCell>{c.name ?? "—"}</TableCell>
                <TableCell>{c.tier ?? "—"}</TableCell>
                {c.val_expected === undefined ? (
                  <TableCell colSpan={4}>not available yet (no assessable pilot post)</TableCell>
                ) : (
                  <>
                    <TableCell align="right">{pct(c.prevalence, 1)}</TableCell>
                    <TableCell align="right">
                      {num(c.val_expected, 0)} · {num(c.val_pessimistic, 0)}
                    </TableCell>
                    <TableCell align="right">{num(c.recall_ci_halfwidth_val, 2)}</TableCell>
                    <TableCell>
                      {c.below_min ? (
                        <Chip
                          size="small"
                          variant="outlined"
                          icon={<TriangleAlert size={14} />}
                          label={`under ${min}: revisit`}
                        />
                      ) : (
                        <Chip
                          size="small"
                          variant="outlined"
                          icon={<CheckCircle2 size={14} />}
                          label="enough"
                        />
                      )}
                    </TableCell>
                  </>
                )}
              </TableRow>
            ))}
          </TableBody>
        </Table>
      </TableContainer>
    </>
  );
}

/** Phase 1 label state (D-096/D-097): every number comes from a committed results/p1 report. */
export function LabelsView({ labels }: { labels?: LabelsInfo }) {
  if (!labels || !labels.available)
    return (
      <Section title="Labels (Phase 1)" id="labels">
        <NotAvailable
          title="Label reports"
          reason="no Phase 1 label report is committed yet"
          command="uv run python scripts/run_pipeline.py --phase 1"
        />
      </Section>
    );
  const splits = Object.entries(labels.finevip_targets);
  const sheets = labels.annotation?.sheets ?? [];
  return (
    <Section
      title="Labels (Phase 1)"
      id="labels"
      actions={
        <Chip
          icon={labels.gate_frozen ? <Lock size={16} /> : <LockOpen size={16} />}
          label={`${labels.gate}: ${labels.gate_frozen ? "frozen" : "in progress (not frozen)"}`}
          variant="outlined"
        />
      }
    >
      <Typography variant="body2" color="text.secondary" sx={{ mb: 2 }}>
        Five target categories, schema <span className="mono">{labels.schema_version}</span>. A not-assessable
        label is kept as unknown and never counted as absent.
      </Typography>

      <Typography variant="h3" sx={{ mb: 1 }}>
        Taxonomy
      </Typography>
      <TableContainer sx={{ mb: 3 }}>
        <Table size="small" aria-label="Target categories and tiers">
          <TableHead>
            <TableRow>
              <TableCell>Id</TableCell>
              <TableCell>Category</TableCell>
              <TableCell>Tier</TableCell>
              {splits.map(([s]) => (
                <TableCell key={s} align="right">
                  FineViP {s} positives
                </TableCell>
              ))}
            </TableRow>
          </TableHead>
          <TableBody>
            {labels.taxonomy.map((c) => (
              <TableRow key={c.name}>
                <TableCell className="mono">{c.id ?? "—"}</TableCell>
                <TableCell>{c.name}</TableCell>
                <TableCell>{c.tier}</TableCell>
                {splits.map(([s, t]) => (
                  <TableCell key={s} align="right">
                    {t.positives[c.name] !== undefined ? count(t.positives[c.name]) : "not available yet"}
                  </TableCell>
                ))}
              </TableRow>
            ))}
          </TableBody>
        </Table>
      </TableContainer>

      {labels.mapping && (
        <Typography variant="body2" sx={{ mb: 2 }}>
          {labels.mapping.valid ? "Mapping table valid" : "Mapping table has problems"}:{" "}
          {count(labels.mapping.rows)} source labels, {count(labels.mapping.mapped)} mapped,{" "}
          {count(labels.mapping.excluded)} excluded with a reason.
        </Typography>
      )}
      {splits.length > 0 && (
        <Grid container spacing={2} sx={{ mb: 2 }}>
          {splits.map(([s, t]) => (
            <Grid key={s} size={{ xs: 12, sm: 6 }}>
              <StatCard
                label={`FineViP ${s}: images with no target category`}
                value={count(t.items_without_any_target)}
                hint={`of ${count(t.items)} · ${count(t.of_which_public)} labelled Public, ${count(
                  t.of_which_only_labels_outside_the_taxonomy,
                )} only outside the five categories`}
              />
            </Grid>
          ))}
        </Grid>
      )}
      {labels.finevip_targets_note && (
        <Typography variant="caption" color="text.secondary" component="p" sx={{ mb: 3 }}>
          {labels.finevip_targets_note}
        </Typography>
      )}

      <Typography variant="h3" sx={{ mb: 1 }}>
        PRISM annotation
      </Typography>
      {labels.prism_eligibility && (
        <Typography variant="body2" sx={{ mb: 1 }}>
          {count(labels.prism_eligibility.eligible)} of {count(labels.prism_eligibility.posts)} posts eligible
          (image and caption present).
        </Typography>
      )}
      {labels.annotation ? (
        <>
          <TableContainer sx={{ mb: 2 }}>
            <Table size="small" aria-label="Annotation sheets">
              <TableHead>
                <TableRow>
                  <TableCell>Sheet</TableCell>
                  <TableCell align="right">Posts</TableCell>
                  <TableCell align="right">Annotated</TableCell>
                  <TableCell>Annotators</TableCell>
                </TableRow>
              </TableHead>
              <TableBody>
                {sheets.map((s) => (
                  <TableRow key={s.sheet}>
                    <TableCell className="mono">{s.sheet}</TableCell>
                    <TableCell align="right">{count(s.posts)}</TableCell>
                    <TableCell align="right">{count(s.annotated)}</TableCell>
                    <TableCell>{s.annotators.length ? s.annotators.join(", ") : "none yet"}</TableCell>
                  </TableRow>
                ))}
              </TableBody>
            </Table>
          </TableContainer>
          <Box sx={{ display: "flex", flexWrap: "wrap", gap: 1, mb: 1 }}>
            <Chip
              icon={labels.annotation.valid ? <CheckCircle2 size={16} /> : <TriangleAlert size={16} />}
              label={
                labels.annotation.valid
                  ? "Validation passed"
                  : `Validation failed: ${count(labels.annotation.errors)} errors`
              }
              variant="outlined"
            />
            <Chip label={`${count(labels.annotation.warnings)} warnings`} variant="outlined" />
            {Object.entries(labels.annotation.leakage).map(([k, v]) => (
              <Chip key={k} label={`${k.replace(/_/g, " ")}: ${count(v)}`} variant="outlined" />
            ))}
          </Box>
        </>
      ) : (
        <NotAvailable
          title="Annotation status"
          reason="no validation report is committed yet"
          command="uv run python -m ppc.labels.validate …"
        />
      )}

      <Typography variant="h3" sx={{ mt: 3, mb: 1 }}>
        Prevalence and power (pilot)
      </Typography>
      <PowerView power={labels.power} />

      <Typography variant="h3" sx={{ mt: 3, mb: 1 }}>
        Label quality
      </Typography>
      <QualityView quality={labels.quality} />
      <Alert severity="info" variant="outlined" sx={{ mt: 2 }}>
        Reports: {labels.reports.map((r) => r.split("/").pop()).join(", ") || "none"}
      </Alert>
    </Section>
  );
}
