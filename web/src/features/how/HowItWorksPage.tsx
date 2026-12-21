import { alpha, Box, Button, Grid, Typography, useTheme } from "@mui/material";
import { FileCheck2, ImagePlus, type LucideIcon, ScanSearch, Scale } from "lucide-react";
import { Link as RouterLink } from "react-router-dom";
import { ActionBadge } from "../../components/common/ActionBadge";
import { PageHeader } from "../../components/common/PageHeader";
import { Section } from "../../components/common/StatCard";
import { THESIS_ACTIONS } from "../../types/api";
import { ACTION_META } from "../../utils/actions";

const STEPS: { t: string; d: string; icon: LucideIcon }[] = [
  {
    icon: ImagePlus,
    t: "1. You add a photo and a caption",
    d: "Exactly what you plan to post. Nothing is published, and nothing is sent anywhere until you press Check My Post.",
  },
  {
    icon: ScanSearch,
    t: "2. Detectors score the post",
    d: "Trained models give each privacy category a score between 0 and 1. One looks at the image, one at the caption, and one at both together, because a photo and a caption can reveal more together than either alone. The thesis uses five categories: identity and personal information, location, health, financial information and minors. The interim demo model still uses the original categories of its training dataset.",
  },
  {
    icon: Scale,
    t: "3. A written policy decides",
    d: "Fixed rules compare each score with a threshold and choose a recommendation. No language model takes part in this step: the same scores always give the same recommendation and the same reason text.",
  },
  {
    icon: FileCheck2,
    t: "4. You get a report and decide",
    d: "The report keeps the detector's scores apart from the policy's recommendation, so you can see both what was predicted and why the rule fired.",
  },
];

/** Static explainer for the user area. Says what the prototype does and, as plainly, what it cannot. */
export function HowItWorksPage() {
  const theme = useTheme();
  return (
    <>
      <PageHeader
        title="How It Works"
        subtitle="Privacy Post-Check is a research prototype for a master thesis: a check you run on a post before you share it."
      />
      <Grid container spacing={2} sx={{ mb: 3 }}>
        {STEPS.map((s) => (
          <Grid key={s.t} size={{ xs: 12, sm: 6 }}>
            <Box
              sx={{
                p: 2.5,
                border: 1,
                borderColor: "divider",
                borderRadius: 4,
                height: "100%",
                bgcolor: "background.paper",
                boxShadow:
                  theme.palette.mode === "dark"
                    ? "none"
                    : "0 1px 2px rgba(15,23,42,0.04), 0 8px 24px -12px rgba(15,23,42,0.10)",
              }}
            >
              <Box
                aria-hidden
                sx={{
                  display: "grid",
                  placeItems: "center",
                  width: 40,
                  height: 40,
                  mb: 1.5,
                  borderRadius: 2.5,
                  color: "primary.main",
                  bgcolor: alpha(theme.palette.primary.main, 0.1),
                }}
              >
                <s.icon size={20} />
              </Box>
              <Typography variant="h3" sx={{ fontSize: "1.05rem", fontWeight: 700, mb: 0.5 }}>
                {s.t}
              </Typography>
              <Typography color="text.secondary">{s.d}</Typography>
            </Box>
          </Grid>
        ))}
      </Grid>

      <Section title="The three recommendations" id="actions">
        <Box component="dl" sx={{ m: 0, display: "grid", gap: 1.5 }}>
          {THESIS_ACTIONS.map((a) => (
            <Box key={a}>
              <Box component="dt">
                <ActionBadge action={a} />
              </Box>
              <Box component="dd" sx={{ m: 0, mt: 0.5 }}>
                {ACTION_META[a].summary}
              </Box>
            </Box>
          ))}
        </Box>
      </Section>

      <Section title="What happens to your data" id="data">
        <Box component="ul" sx={{ m: 0, pl: 2.5, display: "grid", gap: 0.75 }}>
          <li>
            The image and caption are checked in the server's memory and then discarded. They are not written
            to disk and not logged.
          </li>
          <li>The server logs only the request method, path, status and duration.</li>
          <li>
            If you tick “Keep a record in My Checks”, the server keeps the time, the detector, the policy
            version, the recommendation and the scores, but never the image, the caption or a fingerprint of
            either. Records expire automatically and you can delete them in My Checks.
          </li>
          <li>The report itself lives only in this browser tab; reloading the page removes it.</li>
        </Box>
      </Section>

      <Section title="Limits" id="limits">
        <Box component="ul" sx={{ m: 0, pl: 2.5, display: "grid", gap: 0.75 }}>
          <li>
            Scores are estimates. A post can reveal something the detectors miss, and a warning can be wrong.
          </li>
          <li>
            The categories and thresholds come from research datasets and a written policy, not from you.
          </li>
          <li>
            Until the thesis models are trained, the demo may run a placeholder detector; the report always
            says which.
          </li>
          <li>It is a prototype, not a finished product and not legal advice.</li>
        </Box>
      </Section>

      <Box sx={{ display: "flex", gap: 1, flexWrap: "wrap" }}>
        <Button component={RouterLink} to="/" variant="contained">
          Check a post
        </Button>
        <Button component={RouterLink} to="/research" color="inherit">
          See the models and results
        </Button>
      </Box>
    </>
  );
}
