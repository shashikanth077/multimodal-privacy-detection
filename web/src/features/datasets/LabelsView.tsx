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
import type { LabelsInfo } from "../../types/api";
import { count } from "../../utils/format";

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
      <Alert severity="info" variant="outlined" sx={{ mt: 2 }}>
        Reports: {labels.reports.map((r) => r.split("/").pop()).join(", ") || "none"}
      </Alert>
    </Section>
  );
}
