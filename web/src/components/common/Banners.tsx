import { Alert } from "@mui/material";
import type { AnalyzeResponse } from "../../types/api";

/** Says plainly what produced a result: demo example, mock detector, interim model or a model. */
export function ProvenanceBanner({ response, demo }: { response: AnalyzeResponse; demo: boolean }) {
  if (demo)
    return (
      <Alert severity="warning" variant="filled" role="note">
        Demonstration mode: a fixed example result, not computed from your image or caption. No detector ran.
      </Alert>
    );
  if (response.mock)
    return (
      <Alert severity="warning" role="note">
        Mock results: the API runs the Phase 3 mock detector (keyword patterns and a placeholder image rule).
        The policy engine is real; the scores are not a model output.
      </Alert>
    );
  return (
    <Alert severity="info" role="note">
      Scores from model {response.model}. Interim models are demo-only and not thesis results (D-049).
      {response.caption_baseline &&
        ` The caption was read by a keyword baseline (${response.caption_baseline}): a word list, not a trained model.`}
    </Alert>
  );
}

export function PrototypeNote() {
  return (
    <Alert severity="info" variant="outlined" role="note" sx={{ mb: 2 }}>
      Research prototype for a master thesis. Uploads are processed in memory and never stored. Not a finished
      product.
    </Alert>
  );
}
