import {
  Alert,
  Box,
  Button,
  Card,
  Dialog,
  DialogActions,
  DialogContent,
  DialogContentText,
  DialogTitle,
  IconButton,
  InputAdornment,
  MenuItem,
  Table,
  TableBody,
  TableCell,
  TableContainer,
  TableHead,
  TablePagination,
  TableRow,
  TextField,
  Tooltip,
} from "@mui/material";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { Eye, Search, Trash2 } from "lucide-react";
import { useEffect, useState } from "react";
import { Link as RouterLink } from "react-router-dom";
import { ActionBadge } from "../../components/common/ActionBadge";
import { PageHeader } from "../../components/common/PageHeader";
import { EmptyState, ErrorState, LoadingState } from "../../components/common/States";
import { useHistory, useVersion } from "../../hooks/queries";
import { clearHistory, deleteHistoryItem } from "../../services/historyService";
import { type Action, type HistoryItem, THESIS_ACTIONS, VARIANTS, type Variant } from "../../types/api";
import { ACTION_META } from "../../utils/actions";
import { categoryLabel, dateTime, num, thresholdWord } from "../../utils/format";

/** Top category with its score against that category's own threshold (never a fixed scale). */
function topText(it: HistoryItem): string {
  const score = it.top_score ?? 0;
  const thr = it.categories.find((c) => c.category === it.top_category)?.threshold ?? null;
  const word = thresholdWord(score, thr);
  return `${categoryLabel(it.top_category ?? "")} (${word ? `${word}, ` : ""}${num(score)}${thr !== null ? ` / ${num(thr)}` : ""})`;
}

export function MyChecksPage() {
  const version = useVersion();
  const qc = useQueryClient();
  const [search, setSearch] = useState("");
  const [q, setQ] = useState("");
  const [action, setAction] = useState<Action | "">("");
  const [detector, setDetector] = useState<Variant | "">("");
  const [page, setPage] = useState(0);
  const [rowsPerPage, setRowsPerPage] = useState(10);
  const [confirmClear, setConfirmClear] = useState(false);

  useEffect(() => {
    const t = setTimeout(() => {
      setQ(search.trim());
      setPage(0);
    }, 300);
    return () => clearTimeout(t);
  }, [search]);

  const enabled = version.data?.history === true;
  const list = useHistory({ q, action, detector, limit: rowsPerPage, offset: page * rowsPerPage }, enabled);
  const refresh = () => qc.invalidateQueries({ queryKey: ["history"] });
  const del = useMutation({ mutationFn: deleteHistoryItem, onSuccess: refresh });
  const clear = useMutation({
    mutationFn: clearHistory,
    onSuccess: () => (setConfirmClear(false), refresh()),
  });

  const header = (
    <PageHeader
      title="My Checks"
      subtitle="Checks you chose to keep from this browser: when, which detector and policy, the recommendation and the scores. Never the image, the caption or a fingerprint of either."
      actions={
        enabled && (
          <Button
            color="error"
            variant="outlined"
            startIcon={<Trash2 size={16} />}
            onClick={() => setConfirmClear(true)}
            disabled={!list.data?.total}
          >
            Delete all
          </Button>
        )
      }
    />
  );
  if (version.isLoading)
    return (
      <>
        {header}
        <LoadingState />
      </>
    );
  if (!enabled)
    return (
      <>
        {header}
        <Card>
          <EmptyState title="My Checks is switched off on this server">
            The API was started without a history database (PPC_HISTORY_DB). Checks still work; nothing is
            kept.
          </EmptyState>
        </Card>
      </>
    );

  return (
    <>
      {header}
      {list.data && (
        <Alert severity="info" variant="outlined" sx={{ mb: 2 }}>
          Entries are deleted automatically after {list.data.retention_days} days. On the Azure demo the
          history lives on the container's temporary disk and may disappear earlier.
        </Alert>
      )}
      <Card>
        <Box sx={{ display: "flex", gap: 1, p: 2, flexWrap: "wrap" }}>
          <TextField
            size="small"
            label="Search"
            placeholder="category, rule id, model, policy"
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            sx={{ flex: "1 1 220px" }}
            slotProps={{
              input: {
                startAdornment: (
                  <InputAdornment position="start">
                    <Search size={16} />
                  </InputAdornment>
                ),
              },
            }}
          />
          <TextField
            select
            size="small"
            label="Action"
            value={action}
            onChange={(e) => (setAction(e.target.value as Action | ""), setPage(0))}
            sx={{ minWidth: 150 }}
          >
            <MenuItem value="">All</MenuItem>
            {THESIS_ACTIONS.map((a) => (
              <MenuItem key={a} value={a}>
                {ACTION_META[a].label}
              </MenuItem>
            ))}
          </TextField>
          <TextField
            select
            size="small"
            label="Detector"
            value={detector}
            onChange={(e) => (setDetector(e.target.value as Variant | ""), setPage(0))}
            sx={{ minWidth: 120 }}
          >
            <MenuItem value="">All</MenuItem>
            {VARIANTS.map((v) => (
              <MenuItem key={v} value={v}>
                {v}
              </MenuItem>
            ))}
          </TextField>
        </Box>
        {list.isLoading && (
          <Box sx={{ p: 2 }}>
            <LoadingState />
          </Box>
        )}
        {list.isError && (
          <Box sx={{ p: 2 }}>
            <ErrorState error={list.error} onRetry={() => list.refetch()} />
          </Box>
        )}
        {(del.error || clear.error) && (
          <Alert severity="error" sx={{ m: 2 }}>
            {((del.error ?? clear.error) as Error).message}
          </Alert>
        )}
        {list.data && list.data.total === 0 && (
          <EmptyState
            title={q || action || detector ? "No saved check matches" : "No saved checks yet"}
            action={
              !q &&
              !action &&
              !detector && (
                <Button component={RouterLink} to="/" variant="contained">
                  Check a post
                </Button>
              )
            }
          >
            Tick “Keep a record in My Checks” before you check a post to keep an entry.
          </EmptyState>
        )}
        {list.data && list.data.total > 0 && (
          <>
            <TableContainer sx={{ overflowX: "auto" }}>
              <Table size="small" aria-label="Saved checks">
                <TableHead>
                  <TableRow>
                    <TableCell>When</TableCell>
                    <TableCell>Action</TableCell>
                    <TableCell>Top category</TableCell>
                    <TableCell>Detector</TableCell>
                    <TableCell>Model</TableCell>
                    <TableCell>Policy</TableCell>
                    <TableCell align="right">Open / delete</TableCell>
                  </TableRow>
                </TableHead>
                <TableBody>
                  {list.data.items.map((it) => (
                    <TableRow key={it.id} hover>
                      <TableCell sx={{ whiteSpace: "nowrap" }}>{dateTime(it.created_at)}</TableCell>
                      <TableCell>
                        <ActionBadge action={it.action} />
                      </TableCell>
                      <TableCell>{it.top_category ? topText(it) : "—"}</TableCell>
                      <TableCell>{it.detector}</TableCell>
                      <TableCell>{it.mock ? "mock" : it.model}</TableCell>
                      <TableCell className="mono">{it.policy_on ? it.policy_version : "off"}</TableCell>
                      <TableCell align="right" sx={{ whiteSpace: "nowrap" }}>
                        <Tooltip title="Open">
                          <IconButton
                            component={RouterLink}
                            to={`/report?history=${it.id}`}
                            aria-label={`Open check from ${dateTime(it.created_at)}`}
                          >
                            <Eye size={16} />
                          </IconButton>
                        </Tooltip>
                        <Tooltip title="Delete">
                          <IconButton
                            onClick={() => del.mutate(it.id)}
                            aria-label={`Delete check from ${dateTime(it.created_at)}`}
                            disabled={del.isPending}
                          >
                            <Trash2 size={16} />
                          </IconButton>
                        </Tooltip>
                      </TableCell>
                    </TableRow>
                  ))}
                </TableBody>
              </Table>
            </TableContainer>
            <TablePagination
              component="div"
              count={list.data.total}
              page={page}
              onPageChange={(_, p) => setPage(p)}
              rowsPerPage={rowsPerPage}
              onRowsPerPageChange={(e) => (setRowsPerPage(Number(e.target.value)), setPage(0))}
              rowsPerPageOptions={[10, 25, 50]}
            />
          </>
        )}
      </Card>
      <Dialog open={confirmClear} onClose={() => setConfirmClear(false)}>
        <DialogTitle>Delete all saved checks?</DialogTitle>
        <DialogContent>
          <DialogContentText>
            This deletes every saved check of this browser from the server database. It cannot be undone.
          </DialogContentText>
        </DialogContent>
        <DialogActions>
          <Button onClick={() => setConfirmClear(false)}>Cancel</Button>
          <Button color="error" variant="contained" onClick={() => clear.mutate()} disabled={clear.isPending}>
            Delete all
          </Button>
        </DialogActions>
      </Dialog>
    </>
  );
}
