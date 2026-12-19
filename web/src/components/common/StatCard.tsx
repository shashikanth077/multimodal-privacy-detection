import { alpha, Box, Card, CardContent, Typography, useTheme } from "@mui/material";
import type { LucideIcon } from "lucide-react";
import type { ReactNode } from "react";

export function StatCard({
  label,
  value,
  hint,
  icon: Icon,
}: {
  label: string;
  value: ReactNode;
  hint?: ReactNode;
  icon?: LucideIcon;
}) {
  return (
    <Card sx={{ height: "100%" }}>
      <CardContent>
        <Box sx={{ display: "flex", alignItems: "center", gap: 1, color: "text.secondary" }}>
          {Icon && <Icon size={16} aria-hidden />}
          <Typography variant="body2">{label}</Typography>
        </Box>
        <Typography sx={{ fontSize: "1.45rem", fontWeight: 700, mt: 0.5, wordBreak: "break-word" }}>
          {value}
        </Typography>
        {hint && (
          <Typography variant="body2" color="text.secondary" sx={{ mt: 0.5 }}>
            {hint}
          </Typography>
        )}
      </CardContent>
    </Card>
  );
}

export function Section({
  title,
  children,
  actions,
  id,
}: {
  title: string;
  children: ReactNode;
  actions?: ReactNode;
  id?: string;
}) {
  const theme = useTheme();
  // "1. What the detector predicted" → a number badge + the words; the "1. " stays in the
  // heading's accessible name.
  const m = /^(\d+)\.\s+(.*)$/.exec(title);
  return (
    <Card component="section" aria-labelledby={id ? `${id}-h` : undefined} sx={{ mb: 3 }}>
      <CardContent>
        <Box
          sx={{
            display: "flex",
            justifyContent: "space-between",
            alignItems: "center",
            gap: 1,
            mb: 2,
            flexWrap: "wrap",
          }}
        >
          <Typography
            variant="h2"
            id={id ? `${id}-h` : undefined}
            sx={{ display: "flex", alignItems: "center", gap: 1.25 }}
          >
            {m ? (
              <>
                <Box
                  component="span"
                  aria-hidden
                  sx={{
                    display: "grid",
                    placeItems: "center",
                    flexShrink: 0,
                    width: 28,
                    height: 28,
                    borderRadius: 2,
                    fontSize: 14,
                    fontWeight: 750,
                    color: "primary.main",
                    bgcolor: alpha(theme.palette.primary.main, 0.1),
                  }}
                >
                  {m[1]}
                </Box>
                <span className="visually-hidden">{m[1]}. </span>
                <span>{m[2]}</span>
              </>
            ) : (
              title
            )}
          </Typography>
          {actions}
        </Box>
        {children}
      </CardContent>
    </Card>
  );
}
