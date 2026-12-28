import {
  Box,
  Button,
  Card,
  CardContent,
  Chip,
  Grid,
  Table,
  TableBody,
  TableCell,
  TableContainer,
  TableHead,
  TableRow,
  Typography,
  useMediaQuery,
  useTheme,
} from "@mui/material";
import {
  AlertTriangle,
  ChevronDown,
  ChevronUp,
  CircleCheck,
  Image as ImageIcon,
  Layers,
  Type,
} from "lucide-react";
import { useState } from "react";
import { ActionBadge } from "../../components/common/ActionBadge";
import { ScoreBar } from "../../components/charts/ScoreBar";
import type { Action, CategoryResult, Finding, ModalityView } from "../../types/api";
import { ACTION_META, EVIDENCE_LABEL, toneColor } from "../../utils/actions";
import { categoryLabel, num, scoreText } from "../../utils/format";

/** "1.00 / 0.15": the score next to its threshold, in a monospace font (the word is in Result). */
function ScoreVsThreshold({ score, threshold }: { score: number; threshold: number | null }) {
  return (
    <span className="mono">
      {scoreText(score, threshold)}
      {threshold !== null ? ` / ${num(threshold)}` : ""}
    </span>
  );
}

/**
 * Every category gets a score, so a row alone does not mean something was found. The result
 * column says it in words (and an icon), not only by colour: above the threshold or below it.
 */
function Result({ c }: { c: CategoryResult }) {
  if (c.threshold === null)
    return (
      <Typography variant="body2" color="text.secondary">
        no threshold
      </Typography>
    );
  if (!c.above_threshold)
    return (
      <Box component="span" sx={{ display: "inline-flex", alignItems: "center", gap: 0.5 }}>
        <CircleCheck size={16} aria-hidden /> below threshold
      </Box>
    );
  return (
    <Box component="span" sx={{ display: "inline-flex", alignItems: "center", gap: 0.5, fontWeight: 600 }}>
      <AlertTriangle size={16} aria-hidden /> above threshold
      {c.evidence ? ` · ${EVIDENCE_LABEL[c.evidence]}` : ""}
    </Box>
  );
}

/**
 * Part 1 — predictions only: what the detector scored, before any rule is applied. Categories
 * above their threshold come first; the rest are folded so the few that matter stay visible.
 */
export function Predictions({ rows }: { rows: CategoryResult[] }) {
  const theme = useTheme();
  const narrow = useMediaQuery(theme.breakpoints.down("sm"));
  const scored = rows.filter((c) => c.score > 0).sort((a, b) => b.score - a.score);
  const above = scored.filter((c) => c.above_threshold);
  const below = scored.filter((c) => !c.above_threshold);
  const [open, setOpen] = useState(false);
  const zero = rows.length - scored.length;
  if (!scored.length)
    return <Typography color="text.secondary">The detector gave every category a score of 0.</Typography>;
  // Nothing crossed a threshold: then the scored rows are the whole story, so show them.
  const shown = above.length && !open ? above : scored;
  const bar = (c: CategoryResult) => (
    <ScoreBar
      score={c.score}
      threshold={c.threshold}
      color={toneColor(c.above_threshold ? "high" : "low", theme.palette.mode)}
    />
  );
  const list = narrow ? (
    <Box
      component="ul"
      aria-label="Detector predictions per category"
      sx={{ listStyle: "none", p: 0, m: 0, display: "grid", gap: 1.25 }}
    >
      {shown.map((c) => (
        <Box
          component="li"
          key={c.category}
          sx={{ p: 1.5, border: 1, borderColor: "divider", borderRadius: 2.5 }}
        >
          <Box sx={{ display: "flex", justifyContent: "space-between", gap: 1 }}>
            <Typography sx={{ fontWeight: 650 }}>{categoryLabel(c.category)}</Typography>
            <Typography variant="body2" color="text.secondary">
              <ScoreVsThreshold score={c.score} threshold={c.threshold} />
            </Typography>
          </Box>
          <Box sx={{ my: 1 }}>{bar(c)}</Box>
          <Typography variant="body2">
            <Result c={c} />
          </Typography>
        </Box>
      ))}
    </Box>
  ) : (
    <TableContainer sx={{ overflowX: "auto" }}>
      <Table size="small" aria-label="Detector predictions per category">
        <TableHead>
          <TableRow>
            <TableCell>Category</TableCell>
            <TableCell sx={{ whiteSpace: "nowrap" }}>Score / threshold</TableCell>
            <TableCell sx={{ minWidth: 160, width: "35%" }}>Bar (tick = threshold)</TableCell>
            <TableCell>Result</TableCell>
          </TableRow>
        </TableHead>
        <TableBody>
          {shown.map((c) => (
            <TableRow key={c.category}>
              <TableCell sx={{ fontWeight: 600 }}>{categoryLabel(c.category)}</TableCell>
              <TableCell sx={{ whiteSpace: "nowrap" }}>
                <ScoreVsThreshold score={c.score} threshold={c.threshold} />
              </TableCell>
              <TableCell>{bar(c)}</TableCell>
              <TableCell sx={{ whiteSpace: "nowrap" }}>
                <Result c={c} />
              </TableCell>
            </TableRow>
          ))}
        </TableBody>
      </Table>
    </TableContainer>
  );
  return (
    <>
      {list}
      {above.length > 0 && below.length > 0 && (
        <Button
          size="small"
          sx={{ mt: 1 }}
          onClick={() => setOpen((o) => !o)}
          aria-expanded={open}
          startIcon={open ? <ChevronUp size={16} /> : <ChevronDown size={16} />}
        >
          {open
            ? "Hide the categories below threshold"
            : `Show ${below.length} categor${below.length === 1 ? "y" : "ies"} below threshold`}
        </Button>
      )}
      <Typography variant="body2" color="text.secondary" sx={{ mt: 1 }}>
        {zero > 0 && `${zero} other categor${zero === 1 ? "y" : "ies"} scored 0. `}
        The detector scores every category for every post; only a score above the policy's threshold (the dark
        tick on each bar) counts. A score is the detector's confidence, not a decision.
      </Typography>
    </>
  );
}

/**
 * The summary a person reads first: one card per category above its threshold, saying where
 * it was seen and the policy's fixed reason text. Numbers come straight from the API.
 */
export function ThingsToCheck({ rows, findings }: { rows: CategoryResult[]; findings: Finding[] }) {
  const theme = useTheme();
  const reason = new Map(findings.map((f) => [f.category, f.reason]));
  const items = rows
    .filter((c) => c.above_threshold)
    .sort((a, b) => ACTION_META[b.action].severity - ACTION_META[a.action].severity || b.score - a.score);
  if (!items.length)
    return (
      <Typography color="text.secondary">
        No category crossed its threshold, so there is nothing specific to check.
      </Typography>
    );
  return (
    <Box
      component="ul"
      aria-label="Things to check"
      sx={{
        listStyle: "none",
        p: 0,
        m: 0,
        display: "grid",
        gap: 1.5,
        gridTemplateColumns: { xs: "1fr", sm: "repeat(auto-fill, minmax(240px, 1fr))" },
      }}
    >
      {items.map((c) => {
        const m = ACTION_META[c.action];
        const color = toneColor(m.tone, theme.palette.mode);
        const Where = c.evidence === "caption" ? Type : c.evidence === "image" ? ImageIcon : Layers;
        return (
          <Box
            component="li"
            key={c.category}
            sx={{
              p: 1.75,
              borderRadius: 3,
              border: 1,
              borderColor: "divider",
              borderLeft: `4px solid ${color}`,
              bgcolor: "background.paper",
              display: "grid",
              gap: 0.75,
              alignContent: "start",
            }}
          >
            <Box sx={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: 1 }}>
              <Typography sx={{ fontWeight: 700 }}>{categoryLabel(c.category)}</Typography>
              <ActionBadge action={c.action} />
            </Box>
            {c.evidence && (
              <Typography
                variant="body2"
                color="text.secondary"
                sx={{ display: "flex", alignItems: "center", gap: 0.75 }}
              >
                <Where size={15} aria-hidden /> Seen in {EVIDENCE_LABEL[c.evidence]}
              </Typography>
            )}
            <Typography variant="body2">
              {reason.get(c.category) ?? "No reason text in the policy."}
            </Typography>
            <Box sx={{ display: "flex", alignItems: "center", gap: 1, mt: 0.25 }}>
              <Box sx={{ flex: 1 }}>
                <ScoreBar score={c.score} threshold={c.threshold} color={color} />
              </Box>
              <Typography variant="caption" color="text.secondary">
                <ScoreVsThreshold score={c.score} threshold={c.threshold} />
              </Typography>
            </Box>
          </Box>
        );
      })}
    </Box>
  );
}

/** Part 2 — the policy: which rule fired for which category, and the final recommendation. */
export function PolicyRecommendation({
  rows,
  findings,
  action,
  policyVersion,
}: {
  rows: CategoryResult[];
  findings: Finding[];
  action: Action;
  policyVersion: string;
}) {
  const theme = useTheme();
  const narrow = useMediaQuery(theme.breakpoints.down("sm"));
  const reason = new Map(findings.map((f) => [f.category, f.reason]));
  const fired = rows
    .filter((c) => c.rule_id)
    .sort((a, b) => ACTION_META[b.action].severity - ACTION_META[a.action].severity);
  return (
    <>
      {fired.length && narrow ? (
        <Box
          component="ul"
          aria-label="Policy rules that matched"
          sx={{ listStyle: "none", p: 0, m: 0, display: "grid", gap: 1.5 }}
        >
          {fired.map((c) => (
            <Box component="li" key={c.category} sx={{ borderBottom: 1, borderColor: "divider", pb: 1.5 }}>
              <Box sx={{ display: "flex", gap: 1, alignItems: "center", flexWrap: "wrap" }}>
                <Typography sx={{ fontWeight: 600 }}>{categoryLabel(c.category)}</Typography>
                <ActionBadge action={c.action} />
              </Box>
              <Typography variant="body2" sx={{ mt: 0.5 }}>
                {reason.get(c.category) ?? "—"}
              </Typography>
              <Typography variant="body2" color="text.secondary" className="mono">
                score {num(c.score)} · threshold {num(c.threshold)} · rule {c.rule_id}
              </Typography>
            </Box>
          ))}
        </Box>
      ) : fired.length ? (
        <TableContainer sx={{ overflowX: "auto" }}>
          <Table size="small" aria-label="Policy rules that matched">
            <TableHead>
              <TableRow>
                <TableCell>Category</TableCell>
                <TableCell>Score</TableCell>
                <TableCell>Threshold</TableCell>
                <TableCell>Rule</TableCell>
                <TableCell>Action</TableCell>
                <TableCell>Reason</TableCell>
              </TableRow>
            </TableHead>
            <TableBody>
              {fired.map((c) => (
                <TableRow key={c.category}>
                  <TableCell sx={{ fontWeight: 600 }}>{categoryLabel(c.category)}</TableCell>
                  <TableCell className="mono">{num(c.score)}</TableCell>
                  <TableCell className="mono">{num(c.threshold)}</TableCell>
                  <TableCell className="mono">{c.rule_id}</TableCell>
                  <TableCell>
                    <ActionBadge action={c.action} />
                  </TableCell>
                  <TableCell sx={{ minWidth: 200 }}>{reason.get(c.category) ?? "—"}</TableCell>
                </TableRow>
              ))}
            </TableBody>
          </Table>
        </TableContainer>
      ) : (
        <Typography color="text.secondary">No rule of the policy matched this post.</Typography>
      )}
      <Box sx={{ display: "flex", gap: 1, alignItems: "center", flexWrap: "wrap", mt: 2 }}>
        <Typography sx={{ fontWeight: 600 }}>Final recommendation:</Typography>
        <ActionBadge action={action} size="medium" />
        <Typography variant="body2" color="text.secondary">
          policy {policyVersion}; when several rules match, the most cautious action wins.
        </Typography>
      </Box>
    </>
  );
}

const VIEW_META = {
  image: { title: "Image only", icon: ImageIcon },
  caption: { title: "Caption only", icon: Type },
  combined: { title: "Image + caption", icon: Layers },
} as const;

type Agreement = "both" | "image" | "caption" | "neither";
const AGREEMENT_WORD: Record<Agreement, string> = {
  both: "both flag it",
  image: "only the image flags it",
  caption: "only the caption flags it",
  neither: "neither flags it",
};

/**
 * Part 3 — the same post seen by image-only, caption-only and combined detectors (D-072).
 * Agreement is shown only for categories where both single-modality views were available.
 */
export function Comparison({ views }: { views: ModalityView[] }) {
  const theme = useTheme();
  const narrow = useMediaQuery(theme.breakpoints.down("sm"));
  const by = Object.fromEntries(views.map((v) => [v.view, v])) as Partial<
    Record<ModalityView["view"], ModalityView>
  >;
  const ok = views.filter((v) => v.available);
  const cats = [
    ...new Set(ok.flatMap((v) => v.categories.filter((c) => c.score > 0).map((c) => c.category))),
  ];
  const score = (v: ModalityView | undefined, cat: string) => v?.categories.find((c) => c.category === cat);
  const canCompare = Boolean(by.image?.available && by.caption?.available);
  const agreement = (cat: string): Agreement => {
    const i = Boolean(score(by.image, cat)?.above_threshold);
    const c = Boolean(score(by.caption, cat)?.above_threshold);
    return i && c ? "both" : i ? "image" : c ? "caption" : "neither";
  };
  const disagreements = canCompare ? cats.filter((c) => ["image", "caption"].includes(agreement(c))) : [];
  const order: ModalityView["view"][] = ["image", "caption", "combined"];

  return (
    <>
      <Grid container spacing={2}>
        {order.map((key) => {
          const v = by[key];
          const M = VIEW_META[key];
          const Icon = M.icon;
          return (
            <Grid key={key} size={{ xs: 12, md: 4 }}>
              <Card variant="outlined" sx={{ height: "100%" }} data-testid={`view-${key}`}>
                <CardContent>
                  <Box sx={{ display: "flex", gap: 1, alignItems: "center", mb: 1 }}>
                    <Icon size={18} aria-hidden />
                    <Typography variant="h3" sx={{ fontSize: "1rem", fontWeight: 700 }}>
                      {M.title}
                    </Typography>
                    {v && (
                      <Chip
                        size="small"
                        label={v.detector === "KW" ? "keyword baseline" : v.detector}
                        variant="outlined"
                      />
                    )}
                  </Box>
                  {!v ? (
                    <Typography variant="body2" color="text.secondary">
                      Not requested.
                    </Typography>
                  ) : v.available && v.action ? (
                    <>
                      <ActionBadge action={v.action} />
                      {v.detector === "KW" && (
                        <Typography variant="body2" color="text.secondary" sx={{ mt: 1 }}>
                          A word list, not a trained model. The caption model M2 is not trained yet.
                        </Typography>
                      )}
                      <Typography variant="body2" color="text.secondary" sx={{ mt: 1 }}>
                        {v.categories.filter((c) => c.above_threshold).length} categor
                        {v.categories.filter((c) => c.above_threshold).length === 1 ? "y" : "ies"} above
                        threshold
                      </Typography>
                    </>
                  ) : (
                    <NotAvailable view={key} reason={v.reason} />
                  )}
                </CardContent>
              </Card>
            </Grid>
          );
        })}
      </Grid>
      {cats.length > 0 && narrow && (
        <Box
          component="ul"
          aria-label="Scores per category for each view"
          sx={{ listStyle: "none", p: 0, m: 0, mt: 2, display: "grid", gap: 1 }}
        >
          {cats.map((cat) => (
            <Box
              component="li"
              key={cat}
              sx={{ p: 1.5, border: 1, borderColor: "divider", borderRadius: 2.5 }}
            >
              <Typography sx={{ fontWeight: 650 }}>{categoryLabel(cat)}</Typography>
              <Box
                component="dl"
                sx={{ m: 0, mt: 0.5, display: "grid", gridTemplateColumns: "auto 1fr", columnGap: 1.5 }}
              >
                {order.map((k) => {
                  const v = by[k];
                  const c = score(v, cat);
                  return (
                    <Box key={k} sx={{ display: "contents" }}>
                      <Typography component="dt" variant="body2" color="text.secondary">
                        {VIEW_META[k].title}
                      </Typography>
                      <Typography component="dd" variant="body2" className="mono" sx={{ m: 0 }}>
                        {v?.available
                          ? `${scoreText(c?.score ?? 0, c?.threshold)}${c?.above_threshold ? " ▲" : ""}`
                          : "n/a"}
                      </Typography>
                    </Box>
                  );
                })}
              </Box>
              {canCompare && (
                <Typography variant="body2" sx={{ mt: 0.5 }}>
                  {AGREEMENT_WORD[agreement(cat)]}
                </Typography>
              )}
            </Box>
          ))}
        </Box>
      )}
      {cats.length > 0 && !narrow && (
        <TableContainer sx={{ overflowX: "auto", mt: 2 }}>
          <Table size="small" aria-label="Scores per category for each view">
            <TableHead>
              <TableRow>
                <TableCell>Category</TableCell>
                {order.map((k) => (
                  <TableCell key={k}>{VIEW_META[k].title}</TableCell>
                ))}
                {canCompare && <TableCell>Image vs caption</TableCell>}
              </TableRow>
            </TableHead>
            <TableBody>
              {cats.map((cat) => (
                <TableRow key={cat}>
                  <TableCell sx={{ fontWeight: 600 }}>{categoryLabel(cat)}</TableCell>
                  {order.map((k) => {
                    const v = by[k];
                    const c = score(v, cat);
                    return (
                      <TableCell key={k} className="mono">
                        {v?.available
                          ? `${scoreText(c?.score ?? 0, c?.threshold)}${c?.above_threshold ? " ▲" : ""}`
                          : "n/a"}
                      </TableCell>
                    );
                  })}
                  {canCompare && <TableCell>{AGREEMENT_WORD[agreement(cat)]}</TableCell>}
                </TableRow>
              ))}
            </TableBody>
          </Table>
        </TableContainer>
      )}
      <Typography variant="body2" color="text.secondary" sx={{ mt: 1 }}>
        ▲ = above the policy's threshold. n/a = that view is not available.{" "}
        {canCompare
          ? disagreements.length
            ? `The image and the caption disagree on ${disagreements.map(categoryLabel).join(", ")}: only one of the two crosses the threshold on its own.`
            : "The image and the caption agree on every scored category."
          : "Image and caption cannot be compared here because one of the two views is not available."}
      </Typography>
    </>
  );
}

/** Evidence grouped by where it was seen: image, caption, or only the two together. */
export function EvidenceGroups({ findings }: { findings: Finding[] }) {
  const groups = (["image", "caption", "both"] as const).map((e) => ({
    e,
    items: findings.filter((f) => f.evidence === e && f.reason),
  }));
  const title = { image: "In the image", caption: "In the caption", both: "In image and caption together" };
  if (!groups.some((g) => g.items.length))
    return <Typography color="text.secondary">Nothing was flagged.</Typography>;
  return (
    <Box sx={{ display: "grid", gap: 2 }}>
      {groups
        .filter((g) => g.items.length)
        .map((g) => (
          <Box key={g.e}>
            <Typography variant="overline" color="text.secondary" component="h3">
              {title[g.e]}
            </Typography>
            <Box component="ul" sx={{ m: 0, pl: 2.5 }}>
              {g.items.map((f) => (
                <li key={f.category}>
                  <Typography>
                    <strong>{categoryLabel(f.category)}</strong>: {f.reason}{" "}
                    <Typography component="span" variant="body2" color="text.secondary">
                      score <span className="mono">{num(f.score)}</span>
                    </Typography>
                  </Typography>
                </li>
              ))}
            </Box>
          </Box>
        ))}
    </Box>
  );
}

/** An unavailable view: "Not trained yet" when the server says the thesis labels are missing. */
function NotAvailable({ view, reason }: { view: ModalityView["view"]; reason: string | null }) {
  const untrained = Boolean(reason?.includes("labels-v1"));
  if (!untrained)
    return (
      <Typography variant="body2" color="text.secondary">
        Not available: {reason ?? "this detector is not served."}
      </Typography>
    );
  return (
    <>
      <Typography variant="body2" sx={{ fontWeight: 650 }}>
        Not trained yet
      </Typography>
      <Typography variant="body2" color="text.secondary" sx={{ mt: 0.5 }}>
        {view === "combined"
          ? "M3 (late fusion) and M4 (early fusion) are trained once the thesis labels are frozen."
          : view === "caption"
            ? "M2 is trained once the thesis labels are frozen."
            : "The thesis M1 is trained once the thesis labels are frozen."}
      </Typography>
    </>
  );
}
