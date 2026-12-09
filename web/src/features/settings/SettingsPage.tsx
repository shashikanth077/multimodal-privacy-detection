import { zodResolver } from "@hookform/resolvers/zod";
import {
  Alert,
  Box,
  Button,
  FormControlLabel,
  MenuItem,
  Snackbar,
  Switch,
  Table,
  TableBody,
  TableCell,
  TableRow,
  TextField,
  Typography,
} from "@mui/material";
import { useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { Controller, useForm } from "react-hook-form";
import { DEFAULT_SETTINGS, useSettings } from "../../app/settings";
import { PageHeader } from "../../components/common/PageHeader";
import { Section } from "../../components/common/StatCard";
import { useVersion } from "../../hooks/queries";
import { API_BASE_URL } from "../../services/apiClient";
import { VARIANTS } from "../../types/api";
import { resetHistoryClientKey } from "../../utils/clientId";
import { type SettingsValues, settingsSchema } from "../../utils/validation";

export function SettingsPage() {
  const { settings, update } = useSettings();
  const version = useVersion();
  const qc = useQueryClient();
  const [saved, setSaved] = useState("");
  const form = useForm<SettingsValues>({ resolver: zodResolver(settingsSchema), values: settings });
  const onSubmit = form.handleSubmit((v) => {
    update(v);
    setSaved("Settings saved in this browser.");
  });
  const v = version.data;

  return (
    <>
      <PageHeader
        title="Settings"
        subtitle="Preferences are kept in this browser only (localStorage). They are not sent anywhere."
      />
      <Section title="Preferences" id="prefs">
        <Box component="form" onSubmit={onSubmit} noValidate sx={{ display: "grid", gap: 2, maxWidth: 560 }}>
          <Controller
            control={form.control}
            name="theme"
            render={({ field }) => (
              <TextField select label="Theme" {...field}>
                <MenuItem value="system">Follow the system</MenuItem>
                <MenuItem value="light">Light</MenuItem>
                <MenuItem value="dark">Dark</MenuItem>
              </TextField>
            )}
          />
          <Controller
            control={form.control}
            name="defaultVariant"
            render={({ field }) => (
              <TextField select label="Default detector" {...field}>
                {VARIANTS.map((x) => (
                  <MenuItem key={x} value={x}>
                    {x}
                  </MenuItem>
                ))}
              </TextField>
            )}
          />
          {(
            [
              ["policyOn", "Apply the policy by default"],
              ["saveHistory", "Save analyses to history by default (metadata only)"],
              ["demoMode", "Demonstration mode: show a fixed, labelled example instead of calling the API"],
            ] as const
          ).map(([name, label]) => (
            <Controller
              key={name}
              control={form.control}
              name={name}
              render={({ field }) => (
                <FormControlLabel
                  control={
                    <Switch checked={field.value} onChange={(e) => field.onChange(e.target.checked)} />
                  }
                  label={label}
                />
              )}
            />
          ))}
          <Box sx={{ display: "flex", gap: 1 }}>
            <Button type="submit" variant="contained">
              Save settings
            </Button>
            <Button color="inherit" onClick={() => form.reset(DEFAULT_SETTINGS)}>
              Restore defaults
            </Button>
          </Box>
        </Box>
      </Section>

      <Section title="Connection" id="connection">
        <Table size="small" aria-label="API connection">
          <TableBody>
            <TableRow>
              <TableCell>API base URL</TableCell>
              <TableCell className="mono">{API_BASE_URL}</TableCell>
            </TableRow>
            <TableRow>
              <TableCell>Status</TableCell>
              <TableCell>
                {version.isLoading ? "connecting…" : version.isError ? "offline" : "online"}
              </TableCell>
            </TableRow>
            {v && (
              <>
                <TableRow>
                  <TableCell>API version · environment</TableCell>
                  <TableCell>
                    {v.app_version} · {v.environment} · <span className="mono">{v.git_sha.slice(0, 8)}</span>
                  </TableCell>
                </TableRow>
                <TableRow>
                  <TableCell>Detector</TableCell>
                  <TableCell>
                    {v.detector === "model" ? v.model : "mock"} (variants: {v.variants.join(", ")})
                  </TableCell>
                </TableRow>
                <TableRow>
                  <TableCell>Policy</TableCell>
                  <TableCell className="mono">{v.policy_version}</TableCell>
                </TableRow>
                <TableRow>
                  <TableCell>History</TableCell>
                  <TableCell>{v.history ? "on (metadata only)" : "off"}</TableCell>
                </TableRow>
              </>
            )}
          </TableBody>
        </Table>
        <Typography variant="body2" color="text.secondary" sx={{ mt: 1 }}>
          The URL is fixed at build time (VITE_API_BASE_URL). The app holds no keys or secrets.
        </Typography>
      </Section>

      <Section title="Privacy" id="privacy">
        <Typography sx={{ mb: 1 }}>
          Images and captions are sent to the API only when you press Analyse, processed in memory, and never
          stored or logged. The result page keeps them in this tab's memory until you reload or clear it.
        </Typography>
        <Typography sx={{ mb: 2 }}>
          History (if you opt in) keeps only metadata — time, detector, model, policy version, action and
          category scores — linked to a random key of this browser. Resetting the key detaches this browser
          from its saved list (delete the entries first on the History page if you want them gone).
        </Typography>
        <Button
          variant="outlined"
          color="warning"
          onClick={() => {
            resetHistoryClientKey();
            qc.invalidateQueries({ queryKey: ["history"] });
            setSaved("History key reset: this browser now starts a new, empty history.");
          }}
        >
          Reset this browser's history key
        </Button>
        <Alert severity="info" variant="outlined" sx={{ mt: 2 }}>
          Designed for data minimisation and storage limitation. This is a research prototype, not a certified
          product.
        </Alert>
      </Section>
      <Snackbar open={Boolean(saved)} autoHideDuration={4000} onClose={() => setSaved("")} message={saved} />
    </>
  );
}
