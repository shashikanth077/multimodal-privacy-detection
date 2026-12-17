import {
  Box,
  Chip,
  Table,
  TableBody,
  TableCell,
  TableContainer,
  TableHead,
  TableRow,
  Typography,
  useTheme,
} from "@mui/material";
import type { CategoryResult, HistoryCategory } from "../../types/api";
import { ACTION_META, EVIDENCE_LABEL, toneColor } from "../../utils/actions";
import { categoryLabel, scoreText, thresholdWord } from "../../utils/format";
import { ActionBadge } from "../common/ActionBadge";
import { ScoreBar } from "../charts/ScoreBar";

type Row = (CategoryResult | HistoryCategory) & { detected?: boolean; evidence?: CategoryResult["evidence"] };

/** Every policy category: score vs threshold, then the action the policy engine gave it. */
export function CategoryTable({ rows, caption }: { rows: Row[]; caption: string }) {
  const theme = useTheme();
  return (
    <TableContainer sx={{ overflowX: "auto" }}>
      <Table size="small" aria-label={caption}>
        <TableHead>
          <TableRow>
            <TableCell>Category</TableCell>
            <TableCell>Risk tier</TableCell>
            <TableCell sx={{ minWidth: 160 }}>Score vs threshold</TableCell>
            <TableCell>Evidence</TableCell>
            <TableCell>Action</TableCell>
            <TableCell>Rule</TableCell>
          </TableRow>
        </TableHead>
        <TableBody>
          {rows.map((r) => {
            const color = toneColor(ACTION_META[r.action].tone, theme.palette.mode);
            const detected = r.detected ?? true;
            return (
              <TableRow key={r.category}>
                <TableCell sx={{ fontWeight: 600 }}>{categoryLabel(r.category)}</TableCell>
                <TableCell>
                  <Chip size="small" variant="outlined" label={r.risk === "high" ? "High" : "Low"} />
                </TableCell>
                <TableCell>
                  {detected ? (
                    <>
                      <ScoreBar
                        score={r.score}
                        threshold={r.threshold}
                        color={r.action === "no_warning" ? theme.palette.text.disabled : color}
                      />
                      <Typography variant="caption" color="text.secondary">
                        {thresholdWord(r.score, r.threshold) ?? "score"} · {scoreText(r.score, r.threshold)}
                        {r.threshold !== null && ` / ${r.threshold.toFixed(2)}`}
                      </Typography>
                    </>
                  ) : (
                    <Typography variant="body2" color="text.secondary">
                      not detected
                    </Typography>
                  )}
                </TableCell>
                <TableCell>{r.evidence ? EVIDENCE_LABEL[r.evidence] : "—"}</TableCell>
                <TableCell>
                  <ActionBadge action={r.action} />
                </TableCell>
                <TableCell>
                  <Box component="span" className="mono">
                    {r.rule_id ?? "—"}
                  </Box>
                </TableCell>
              </TableRow>
            );
          })}
        </TableBody>
      </Table>
    </TableContainer>
  );
}
