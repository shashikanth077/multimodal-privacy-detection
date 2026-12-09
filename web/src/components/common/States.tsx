import { Alert, AlertTitle, Box, Button, CircularProgress, Skeleton, Typography } from "@mui/material";
import { Inbox } from "lucide-react";
import type { ReactNode } from "react";
import type { ApiError } from "../../services/apiClient";

export function LoadingState({ label = "Loading…", rows = 3 }: { label?: string; rows?: number }) {
  return (
    <Box aria-busy="true" aria-label={label}>
      {Array.from({ length: rows }, (_, i) => (
        <Skeleton key={i} variant="rounded" height={44} sx={{ mb: 1 }} />
      ))}
    </Box>
  );
}

export function Spinner({ label }: { label: string }) {
  return (
    <Box sx={{ display: "flex", gap: 1.5, alignItems: "center" }} role="progressbar" aria-label={label}>
      <CircularProgress size={18} /> <Typography variant="body2">{label}</Typography>
    </Box>
  );
}

export function ErrorState({
  error,
  onRetry,
  title = "Could not load this",
}: {
  error: unknown;
  onRetry?: () => void;
  title?: string;
}) {
  const msg = (error as ApiError)?.message ?? "Unexpected error.";
  return (
    <Alert
      severity="error"
      action={
        onRetry && (
          <Button color="inherit" size="small" onClick={onRetry}>
            Retry
          </Button>
        )
      }
    >
      <AlertTitle>{title}</AlertTitle>
      {msg}
    </Alert>
  );
}

export function EmptyState({
  title,
  children,
  action,
}: {
  title: string;
  children?: ReactNode;
  action?: ReactNode;
}) {
  return (
    <Box sx={{ textAlign: "center", py: 5, px: 2, color: "text.secondary" }}>
      <Inbox size={36} aria-hidden />
      <Typography variant="h3" sx={{ mt: 1, color: "text.primary" }}>
        {title}
      </Typography>
      {children && <Box sx={{ mt: 1, maxWidth: 520, mx: "auto" }}>{children}</Box>}
      {action && <Box sx={{ mt: 2 }}>{action}</Box>}
    </Box>
  );
}

/** For sections whose numbers do not exist yet: never a placeholder number (rule 5). */
export function NotAvailable({
  title,
  reason,
  command,
}: {
  title: string;
  reason: string;
  command?: string;
}) {
  return (
    <Alert severity="info" variant="outlined">
      <AlertTitle>{title}: not available yet</AlertTitle>
      {reason}
      {command && (
        <Box
          component="pre"
          className="mono"
          sx={{ mt: 1, mb: 0, whiteSpace: "pre-wrap", wordBreak: "break-all" }}
        >
          {command}
        </Box>
      )}
    </Alert>
  );
}
