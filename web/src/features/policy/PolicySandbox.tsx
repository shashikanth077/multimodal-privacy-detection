import {
  Alert,
  Box,
  Button,
  FormControlLabel,
  Grid,
  MenuItem,
  Slider,
  Switch,
  TextField,
  Typography,
} from "@mui/material";
import { useMutation } from "@tanstack/react-query";
import { FlaskConical, RotateCcw } from "lucide-react";
import { useMemo, useState } from "react";
import { DecisionBanner } from "../../components/common/ActionBadge";
import { CategoryTable } from "../../components/tables/CategoryTable";
import type { ApiError } from "../../services/apiClient";
import { simulatePolicy } from "../../services/policyService";
import type { Evidence, Policy, PolicyErrorBody, ScoreInput } from "../../types/api";
import { categoryLabel } from "../../utils/format";

/**
 * Try the served policy (or a draft with changed thresholds) on scores you set by hand. The real
 * engine runs on the API; nothing is stored and policy/rules.yaml is never changed from here.
 */
export function PolicySandbox({ policy }: { policy: Policy }) {
  const cats = Object.keys(policy.categories);
  const [scores, setScores] = useState<Record<string, ScoreInput>>(() =>
    Object.fromEntries(cats.map((c) => [c, { category: c, score: 0, evidence: "both" as Evidence }])),
  );
  const [thresholds, setThresholds] = useState<Record<string, number>>(() =>
    Object.fromEntries(policy.rules.map((r) => [r.id, r.when.score_at_least])),
  );
  const [policyOn, setPolicyOn] = useState(true);
  const draft: Policy = useMemo(
    () => ({
      ...policy,
      version: Object.entries(thresholds).some(
        ([id, t]) => policy.rules.find((r) => r.id === id)?.when.score_at_least !== t,
      )
        ? `${policy.version}+draft`
        : policy.version,
      rules: policy.rules.map((r) => ({ ...r, when: { ...r.when, score_at_least: thresholds[r.id] } })),
    }),
    [policy, thresholds],
  );
  const edited = draft.version !== policy.version;
  const sim = useMutation({ mutationFn: simulatePolicy });
  const run = () =>
    sim.mutate({
      policy: draft,
      scores: Object.values(scores).filter((s) => s.score > 0),
      policy_on: policyOn,
    });
  const err = sim.error as ApiError | null;
  const errBody = err?.body as PolicyErrorBody | undefined;

  return (
    <Box>
      <Alert severity="info" variant="outlined" sx={{ mb: 2 }}>
        Sandbox only: the same deterministic engine as /analyze, applied to scores you set. Draft thresholds
        are not saved — the policy file in the repository is the only source of truth, and thresholds are
        tuned on validation data only.
      </Alert>
      <Grid container spacing={3}>
        <Grid size={{ xs: 12, md: 6 }}>
          <Typography variant="h3" sx={{ mb: 1 }}>
            Scores
          </Typography>
          {cats.map((c) => (
            <Box
              key={c}
              sx={{
                display: "grid",
                gridTemplateColumns: { xs: "1fr", sm: "1fr 120px" },
                gap: 1,
                alignItems: "center",
                mb: 1,
              }}
            >
              <Box>
                <Typography variant="body2" id={`s-${c}`}>
                  {categoryLabel(c)}: <strong>{scores[c].score.toFixed(2)}</strong>
                </Typography>
                <Slider
                  aria-labelledby={`s-${c}`}
                  min={0}
                  max={1}
                  step={0.01}
                  value={scores[c].score}
                  onChange={(_, v) => setScores((s) => ({ ...s, [c]: { ...s[c], score: v as number } }))}
                />
              </Box>
              <TextField
                select
                size="small"
                label="Evidence"
                value={scores[c].evidence}
                onChange={(e) =>
                  setScores((s) => ({ ...s, [c]: { ...s[c], evidence: e.target.value as Evidence } }))
                }
              >
                <MenuItem value="image">image</MenuItem>
                <MenuItem value="caption">caption</MenuItem>
                <MenuItem value="both">both</MenuItem>
              </TextField>
            </Box>
          ))}
        </Grid>
        <Grid size={{ xs: 12, md: 6 }}>
          <Typography variant="h3" sx={{ mb: 1 }}>
            Draft thresholds
          </Typography>
          <Box sx={{ display: "grid", gridTemplateColumns: "repeat(auto-fill, minmax(130px, 1fr))", gap: 1 }}>
            {policy.rules.map((r) => (
              <TextField
                key={r.id}
                size="small"
                type="number"
                label={`${r.id} · ${categoryLabel(r.category)}`}
                value={thresholds[r.id]}
                slotProps={{ htmlInput: { min: 0, max: 1, step: 0.05 } }}
                onChange={(e) => setThresholds((t) => ({ ...t, [r.id]: Number(e.target.value) }))}
              />
            ))}
          </Box>
          <FormControlLabel
            sx={{ mt: 1 }}
            control={<Switch checked={policyOn} onChange={(e) => setPolicyOn(e.target.checked)} />}
            label="Policy on (off = model-only baseline)"
          />
          <Box sx={{ display: "flex", gap: 1, mt: 1, flexWrap: "wrap" }}>
            <Button
              variant="contained"
              startIcon={<FlaskConical size={16} />}
              onClick={run}
              disabled={sim.isPending}
            >
              {sim.isPending ? "Running…" : "Run simulation"}
            </Button>
            <Button
              color="inherit"
              startIcon={<RotateCcw size={16} />}
              disabled={!edited}
              onClick={() =>
                setThresholds(Object.fromEntries(policy.rules.map((r) => [r.id, r.when.score_at_least])))
              }
            >
              Reset thresholds
            </Button>
          </Box>
        </Grid>
      </Grid>
      {err && (
        <Alert severity="error" sx={{ mt: 2 }}>
          {errBody?.detail === "invalid policy" ? "The draft policy is not valid:" : err.message}
          {errBody?.errors && (
            <ul>
              {errBody.errors.map((e, i) => (
                <li key={i}>
                  {e.loc.join(".")}: {e.msg}
                </li>
              ))}
            </ul>
          )}
        </Alert>
      )}
      {sim.data && (
        <Box sx={{ mt: 3, display: "grid", gap: 2 }} aria-label="Simulation result">
          <DecisionBanner action={sim.data.decision.action}>
            <Typography variant="body2" color="text.secondary" sx={{ mt: 1 }}>
              Policy {sim.data.decision.policy_version} — simulation, not stored.
            </Typography>
          </DecisionBanner>
          <CategoryTable rows={sim.data.categories} caption="Simulated scores, thresholds and actions" />
        </Box>
      )}
    </Box>
  );
}
