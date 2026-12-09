import {
  Alert,
  Box,
  Chip,
  Grid,
  MenuItem,
  Table,
  TableBody,
  TableCell,
  TableContainer,
  TableHead,
  TableRow,
  TextField,
  Typography,
  useTheme,
} from "@mui/material";
import { useState } from "react";
import { ActionBadge } from "../../components/common/ActionBadge";
import { PageHeader } from "../../components/common/PageHeader";
import { Section, StatCard } from "../../components/common/StatCard";
import { ErrorState, LoadingState } from "../../components/common/States";
import { usePolicy } from "../../hooks/queries";
import { type Action, THESIS_ACTIONS } from "../../types/api";
import { ACTION_META, toneColor } from "../../utils/actions";
import { categoryLabel } from "../../utils/format";
import { PolicySandbox } from "./PolicySandbox";

const STATUS_NOTE: Record<string, string> = {
  mock: "Placeholder policy for the Phase 3 mock. Never cite its thresholds.",
  interim: "Generated for the interim model from validation data (D-049/D-051). Not policy-v1.0.",
  draft: "Draft: thresholds may still change on validation data.",
  frozen: "Frozen policy (policy-v1.0): hashed and tagged before the test split was used.",
};

export function PolicyPage() {
  const q = usePolicy();
  const theme = useTheme();
  const [cat, setCat] = useState("");
  const [act, setAct] = useState<Action | "">("");
  if (q.isLoading) return <LoadingState />;
  if (q.isError || !q.data)
    return (
      <>
        <PageHeader title="Policy rules" />
        <ErrorState error={q.error} onRetry={() => q.refetch()} title="The policy could not be loaded" />
      </>
    );
  const p = q.data;
  const rules = p.rules.filter((r) => (!cat || r.category === cat) && (!act || r.action === act));
  return (
    <>
      <PageHeader
        title="Policy rules"
        subtitle="The written policy the API applies right now. Rules stay outside the model: same scores in, same action and reason out."
      />
      <Alert severity={p.status === "frozen" ? "success" : "warning"} sx={{ mb: 3 }}>
        Policy {p.version} · status {p.status}. {STATUS_NOTE[p.status]}
      </Alert>
      <Grid container spacing={2} sx={{ mb: 3 }}>
        <Grid size={{ xs: 6, md: 3 }}>
          <StatCard label="Rules" value={p.rules.length} />
        </Grid>
        <Grid size={{ xs: 6, md: 3 }}>
          <StatCard label="Categories" value={Object.keys(p.categories).length} />
        </Grid>
        <Grid size={{ xs: 6, md: 3 }}>
          <StatCard
            label="High-risk categories"
            value={Object.values(p.categories).filter((t) => t === "high").length}
          />
        </Grid>
        <Grid size={{ xs: 6, md: 3 }}>
          <StatCard
            label="Baseline (policy off)"
            value={`≥ ${p.baseline.warn_at_least}`}
            hint="model-only warning threshold"
          />
        </Grid>
      </Grid>

      <Section title="Actions, from least to most severe" id="actions">
        <Box
          component="ol"
          sx={{
            listStyle: "none",
            p: 0,
            m: 0,
            display: "grid",
            gap: 1,
            gridTemplateColumns: { xs: "1fr", sm: "repeat(auto-fit, minmax(190px, 1fr))" },
          }}
        >
          {THESIS_ACTIONS.map((a) => {
            const m = ACTION_META[a];
            const Icon = m.icon;
            const color = toneColor(m.tone, theme.palette.mode);
            return (
              <Box
                component="li"
                key={a}
                sx={{
                  p: 1.5,
                  border: 1,
                  borderColor: "divider",
                  borderTop: `3px solid ${color}`,
                  borderRadius: 2,
                }}
              >
                <Box sx={{ display: "flex", gap: 1, alignItems: "center", color }}>
                  <Icon size={18} aria-hidden />
                  <Typography sx={{ fontWeight: 700 }}>
                    {m.severity}. {m.label}
                  </Typography>
                </Box>
                <Typography variant="body2" color="text.secondary" sx={{ mt: 0.5 }}>
                  {m.summary}
                </Typography>
                <Typography variant="caption" className="mono">
                  {a}
                </Typography>
              </Box>
            );
          })}
        </Box>
        <Typography variant="body2" color="text.secondary" sx={{ mt: 1.5 }}>
          Every rule that fires proposes an action; the most severe wins. The thesis uses these three actions;
          request for review is only allowed for high-risk categories (D-066, D-071).
        </Typography>
      </Section>

      <Section
        title={`Rules of policy ${p.version}`}
        id="rules"
        actions={
          <Box sx={{ display: "flex", gap: 1, flexWrap: "wrap" }}>
            <TextField
              select
              size="small"
              label="Category"
              value={cat}
              onChange={(e) => setCat(e.target.value)}
              sx={{ minWidth: 160 }}
            >
              <MenuItem value="">All</MenuItem>
              {Object.keys(p.categories).map((c) => (
                <MenuItem key={c} value={c}>
                  {categoryLabel(c)}
                </MenuItem>
              ))}
            </TextField>
            <TextField
              select
              size="small"
              label="Action"
              value={act}
              onChange={(e) => setAct(e.target.value as Action | "")}
              sx={{ minWidth: 140 }}
            >
              <MenuItem value="">All</MenuItem>
              {THESIS_ACTIONS.filter((a) => a !== "no_warning").map((a) => (
                <MenuItem key={a} value={a}>
                  {ACTION_META[a].label}
                </MenuItem>
              ))}
            </TextField>
          </Box>
        }
      >
        <TableContainer sx={{ overflowX: "auto" }}>
          <Table size="small" aria-label={`Rules of policy ${p.version}`}>
            <TableHead>
              <TableRow>
                <TableCell>Rule</TableCell>
                <TableCell>Category</TableCell>
                <TableCell>When</TableCell>
                <TableCell>Action</TableCell>
                <TableCell>Reason shown to the user</TableCell>
                <TableCell>Source</TableCell>
              </TableRow>
            </TableHead>
            <TableBody>
              {rules.map((r) => (
                <TableRow key={r.id}>
                  <TableCell className="mono">{r.id}</TableCell>
                  <TableCell>
                    {categoryLabel(r.category)}{" "}
                    <Chip size="small" variant="outlined" label={r.risk} sx={{ ml: 0.5 }} />
                  </TableCell>
                  <TableCell sx={{ whiteSpace: "nowrap" }}>
                    score ≥ {r.when.score_at_least}
                    {r.when.score_below !== null && ` and < ${r.when.score_below}`}
                    <br />
                    <Typography variant="caption" color="text.secondary">
                      evidence: {r.when.evidence.join(", ")}
                      {r.when.disagreement_at_least !== null &&
                        ` · disagreement ≥ ${r.when.disagreement_at_least}`}
                    </Typography>
                  </TableCell>
                  <TableCell>
                    <ActionBadge action={r.action} />
                  </TableCell>
                  <TableCell sx={{ minWidth: 220 }}>{r.reason}</TableCell>
                  <TableCell sx={{ minWidth: 140 }}>
                    <Typography variant="body2" color="text.secondary">
                      {r.source}
                    </Typography>
                  </TableCell>
                </TableRow>
              ))}
              {rules.length === 0 && (
                <TableRow>
                  <TableCell colSpan={6}>No rule matches these filters.</TableCell>
                </TableRow>
              )}
            </TableBody>
          </Table>
        </TableContainer>
      </Section>

      <Section title="Policy sandbox" id="sandbox">
        <PolicySandbox policy={p} />
      </Section>
    </>
  );
}
