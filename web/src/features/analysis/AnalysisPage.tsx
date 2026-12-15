import { zodResolver } from "@hookform/resolvers/zod";
import {
  Alert,
  Box,
  Button,
  Card,
  CardContent,
  FormControl,
  FormControlLabel,
  FormHelperText,
  Grid,
  InputLabel,
  MenuItem,
  Select,
  Switch,
  TextField,
  Typography,
} from "@mui/material";
import { useMutation } from "@tanstack/react-query";
import { ScanSearch } from "lucide-react";
import { useEffect, useRef } from "react";
import { Controller, useForm } from "react-hook-form";
import { useNavigate } from "react-router-dom";
import { useAnalysisRun } from "../../app/analysisStore";
import { useSettings } from "../../app/settings";
import { PageHeader } from "../../components/common/PageHeader";
import { PrototypeNote } from "../../components/common/Banners";
import { ImageDropzone } from "../../components/forms/ImageDropzone";
import { useServedVariants, useVersion } from "../../hooks/queries";
import { analyzePost } from "../../services/analysisService";
import { ApiError, MAX_CAPTION_CHARS } from "../../services/apiClient";
import { type AnalyzeRequest, VARIANTS, type Variant } from "../../types/api";
import { type AnalysisFormValues, analysisSchema } from "../../utils/validation";
import { demoResult } from "./demoResult";

const VARIANT_HELP: Record<Variant, string> = {
  M1: "M1 · image only",
  M2: "M2 · caption only",
  M3: "M3 · late fusion (image + caption)",
  M4: "M4 · early fusion (image + caption)",
};

export function AnalysisPage() {
  const { settings } = useSettings();
  const { setRun } = useAnalysisRun();
  const navigate = useNavigate();
  const version = useVersion();
  const servedVariants = useServedVariants();
  const served = version.data?.variants ?? (VARIANTS as Variant[]);
  const historyOn = version.data?.history ?? false;
  const abort = useRef<AbortController | null>(null);

  const form = useForm<AnalysisFormValues>({
    resolver: zodResolver(analysisSchema),
    defaultValues: {
      image: null,
      caption: "",
      variant: settings.defaultVariant,
      policy_on: settings.policyOn,
      save_history: settings.saveHistory,
    },
    mode: "onSubmit",
  });
  const { control, handleSubmit, watch, setValue, formState } = form;
  const caption = watch("caption");

  // Pick a detector the API actually serves (a model bundle may serve only M1).
  useEffect(() => {
    const v = form.getValues("variant") as Variant;
    if (version.data && !served.includes(v)) setValue("variant", served[0]);
  }, [version.data, served, form, setValue]);

  const mutation = useMutation({
    mutationFn: async (req: AnalyzeRequest) => {
      abort.current = new AbortController();
      // The default detector (Settings: M4) may not be served; never send one before /version has
      // answered, and switch to a served one rather than fail with 409.
      const available = await servedVariants();
      if (!available.includes(req.variant)) {
        if (!available[0]) throw new ApiError(-1, "The checking service offers no detector right now.");
        setValue("variant", available[0]);
        req = { ...req, variant: available[0] };
      }
      return analyzePost(req, abort.current.signal);
    },
  });

  const finish = (req: AnalyzeRequest, demo: boolean, response = demoResult(req.variant)) => {
    setRun({
      response,
      demo,
      imageUrl: URL.createObjectURL(req.image),
      caption: req.caption,
      fileName: req.image.name,
      at: new Date().toISOString(),
    });
    navigate("/research/results");
  };

  const onSubmit = handleSubmit(async (v) => {
    const req: AnalyzeRequest = {
      image: v.image as File,
      caption: v.caption,
      variant: v.variant as Variant,
      policy_on: v.policy_on,
      save_history: v.save_history && historyOn && !settings.demoMode,
    };
    if (settings.demoMode) return finish(req, true);
    try {
      finish(req, false, await mutation.mutateAsync(req));
    } catch {
      /* shown below from mutation.error */
    }
  });

  const err = mutation.error as ApiError | null;
  return (
    <>
      <PageHeader
        title="Research check"
        subtitle="Technical check: choose the detector (M1–M4) and switch the policy on or off. The detector scores each privacy category; the written policy turns the scores into one action with a fixed reason."
      />
      <PrototypeNote />
      {settings.demoMode && (
        <Alert severity="warning" sx={{ mb: 2 }}>
          Demonstration mode is on (Settings). Pressing Analyse shows a fixed example — no detector runs and
          nothing is sent to the API.
        </Alert>
      )}
      <Card>
        <CardContent>
          <Box component="form" noValidate onSubmit={onSubmit} aria-label="Check a post">
            <Grid container spacing={3}>
              <Grid size={{ xs: 12, md: 6 }}>
                <Controller
                  control={control}
                  name="image"
                  render={({ field, fieldState }) => (
                    <ImageDropzone
                      value={field.value ?? null}
                      onChange={field.onChange}
                      error={fieldState.error?.message}
                    />
                  )}
                />
              </Grid>
              <Grid size={{ xs: 12, md: 6 }}>
                <Controller
                  control={control}
                  name="caption"
                  render={({ field, fieldState }) => (
                    <TextField
                      {...field}
                      id="caption"
                      label="Caption"
                      multiline
                      minRows={5}
                      fullWidth
                      error={Boolean(fieldState.error)}
                      helperText={
                        fieldState.error?.message ??
                        `${caption.length} / ${MAX_CAPTION_CHARS} characters. Optional.`
                      }
                    />
                  )}
                />
                <Typography variant="subtitle2" sx={{ mt: 3, mb: 1 }}>
                  Research settings
                </Typography>
                <Controller
                  control={control}
                  name="variant"
                  render={({ field }) => (
                    <FormControl fullWidth size="small">
                      <InputLabel id="variant-label">Detector</InputLabel>
                      <Select
                        {...field}
                        labelId="variant-label"
                        label="Detector"
                        inputProps={{ "data-testid": "variant" }}
                      >
                        {VARIANTS.map((v) => (
                          <MenuItem key={v} value={v} disabled={!served.includes(v)}>
                            {VARIANT_HELP[v]}
                            {!served.includes(v) && " — not served yet"}
                          </MenuItem>
                        ))}
                      </Select>
                      <FormHelperText>
                        Same posts, same splits for M1–M4; only the modality / fusion differs.
                      </FormHelperText>
                    </FormControl>
                  )}
                />
                <Controller
                  control={control}
                  name="policy_on"
                  render={({ field }) => (
                    <FormControlLabel
                      sx={{ mt: 1, display: "flex" }}
                      control={
                        <Switch checked={field.value} onChange={(e) => field.onChange(e.target.checked)} />
                      }
                      label="Apply the written policy (off = model-only baseline)"
                    />
                  )}
                />
                <Controller
                  control={control}
                  name="save_history"
                  render={({ field }) => (
                    <FormControlLabel
                      sx={{ display: "flex" }}
                      control={
                        <Switch
                          checked={field.value && historyOn}
                          disabled={!historyOn || settings.demoMode}
                          onChange={(e) => field.onChange(e.target.checked)}
                        />
                      }
                      label={
                        historyOn
                          ? "Save to history (scores and action only — never the image or caption)"
                          : "History is switched off on this server"
                      }
                    />
                  )}
                />
              </Grid>
            </Grid>
            {err && (
              <Alert
                severity="error"
                sx={{ mt: 2 }}
                action={
                  err.status === 0 ? (
                    <Button
                      color="inherit"
                      size="small"
                      onClick={() => form.getValues("image") && onSubmit()}
                    >
                      Retry
                    </Button>
                  ) : undefined
                }
              >
                {err.message}
                {err.status === 0 &&
                  " You can also turn on Demonstration mode in Settings to see a labelled example."}
              </Alert>
            )}
            <Box sx={{ display: "flex", gap: 1, mt: 3, flexWrap: "wrap" }}>
              <Button
                type="submit"
                variant="contained"
                size="large"
                startIcon={<ScanSearch size={18} />}
                disabled={mutation.isPending || formState.isSubmitting}
              >
                {mutation.isPending ? "Analysing…" : "Analyse post"}
              </Button>
              {mutation.isPending && (
                <Button onClick={() => abort.current?.abort()} color="inherit">
                  Cancel
                </Button>
              )}
              <Button color="inherit" onClick={() => form.reset()} disabled={mutation.isPending}>
                Clear
              </Button>
            </Box>
            {mutation.isPending && (
              <Typography role="status" variant="body2" color="text.secondary" sx={{ mt: 1 }}>
                Checking… The first request after a quiet period can take up to a minute while the API starts.
              </Typography>
            )}
          </Box>
        </CardContent>
      </Card>
    </>
  );
}
