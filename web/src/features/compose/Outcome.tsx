import {
  Alert,
  AlertTitle,
  Box,
  Button,
  Checkbox,
  FormControlLabel,
  List,
  ListItem,
  Typography,
} from "@mui/material";
import { useState } from "react";
import { DecisionBanner } from "../../components/common/ActionBadge";
import type { AnalyzeResponse } from "../../types/api";
import { EVIDENCE_LABEL } from "../../utils/actions";
import { categoryLabel } from "../../utils/format";
import type { MaskPlan } from "../../utils/redact";

export type PostChoice = "original" | "masked";

/** What the person can do next, per action (D-066). Reason before score; nothing is published. */
export function Outcome({
  r,
  plan,
  onPost,
  onEdit,
  onWhy,
}: {
  r: AnalyzeResponse;
  plan: MaskPlan;
  onPost: (choice: PostChoice) => void;
  onEdit: () => void;
  onWhy: () => void;
}) {
  const [reviewed, setReviewed] = useState(false);
  const reasons = r.findings.filter((f) => f.reason);
  const canMask = plan.spans.length > 0 || plan.regions.length > 0;

  const why = (
    <List dense disablePadding aria-label="Reasons" sx={{ mt: 1 }}>
      {reasons.map((f) => (
        <ListItem key={f.category} disableGutters sx={{ display: "block" }}>
          <Typography variant="body2" sx={{ fontWeight: 600 }}>
            {f.reason}
          </Typography>
          <Typography variant="caption" color="text.secondary">
            {categoryLabel(f.category)} · seen in {EVIDENCE_LABEL[f.evidence]}
          </Typography>
        </ListItem>
      ))}
    </List>
  );

  return (
    <Box sx={{ display: "grid", gap: 2 }}>
      <DecisionBanner action={r.action}>{reasons.length > 0 && why}</DecisionBanner>

      {r.action === "mask_redact" && (
        <Alert severity={canMask && plan.unlocalised.length === 0 ? "info" : "warning"}>
          {canMask
            ? "The preview shows your post with the flagged parts hidden."
            : "The detector flagged this category but did not say where, so it cannot be hidden automatically. Please edit the post."}
          {canMask &&
            plan.unlocalised.length > 0 &&
            ` Not localised, so not hidden: ${plan.unlocalised.map(categoryLabel).join(", ")} — please check by hand.`}
        </Alert>
      )}

      {r.action === "request_review" && (
        <FormControlLabel
          control={<Checkbox checked={reviewed} onChange={(e) => setReviewed(e.target.checked)} />}
          label="I have reviewed the reasons above and still want to post"
        />
      )}

      {r.action === "block" && (
        <Alert severity="error">
          <AlertTitle>This post cannot be posted as it is</AlertTitle>
          Image and caption together point to a high-risk disclosure. Edit the post to continue.
        </Alert>
      )}

      <Box sx={{ display: "flex", gap: 1, flexWrap: "wrap" }}>
        {r.action === "no_warning" && (
          <Button variant="contained" onClick={() => onPost("original")}>
            Post
          </Button>
        )}
        {r.action === "specific_warning" && (
          <Button variant="contained" color="warning" onClick={() => onPost("original")}>
            Post anyway
          </Button>
        )}
        {r.action === "mask_redact" && canMask && (
          <Button variant="contained" onClick={() => onPost("masked")}>
            Post masked version
          </Button>
        )}
        {r.action === "request_review" && (
          <Button variant="contained" color="warning" disabled={!reviewed} onClick={() => onPost("original")}>
            Post after review
          </Button>
        )}
        <Button variant={r.action === "block" ? "contained" : "outlined"} onClick={onEdit}>
          Edit post
        </Button>
        <Button color="inherit" onClick={onWhy}>
          Why? See all scores
        </Button>
      </Box>
    </Box>
  );
}
