import { zodResolver } from "@hookform/resolvers/zod";
import { Alert, Box, Button, Card, CardContent, Chip, Grid, TextField, Typography } from "@mui/material";
import { useMutation } from "@tanstack/react-query";
import { CheckCircle2, Send } from "lucide-react";
import { useEffect, useMemo, useState } from "react";
import { Controller, useForm } from "react-hook-form";
import { useNavigate } from "react-router-dom";
import { useAnalysisRun } from "../../app/analysisStore";
import { useSettings } from "../../app/settings";
import { ActionBadge } from "../../components/common/ActionBadge";
import { PageHeader } from "../../components/common/PageHeader";
import { ImageDropzone } from "../../components/forms/ImageDropzone";
import { useVersion } from "../../hooks/queries";
import { analyzePost } from "../../services/analysisService";
import { type ApiError, MAX_CAPTION_CHARS } from "../../services/apiClient";
import type { AnalyzeResponse, Variant } from "../../types/api";
import { maskPlan, redactCaption } from "../../utils/redact";
import { analysisSchema } from "../../utils/validation";
import { demoResult } from "../analysis/demoResult";
import { Outcome, type PostChoice } from "./Outcome";
import { PostCard } from "./PostCard";

const composeSchema = analysisSchema.pick({ image: true, caption: true });
type ComposeValues = { image: File | null; caption: string };

type Stage =
  | { kind: "compose" }
  | { kind: "checked"; r: AnalyzeResponse; demo: boolean }
  | { kind: "posted"; r: AnalyzeResponse; demo: boolean; choice: PostChoice };

/**
 * User view: write a post, press Post, and the privacy check runs before anything "happens".
 * The policy is always on here (the research view on Privacy Analysis can switch it off).
 * Posting is simulated: nothing is published, and the image and caption are never stored.
 */
export function ComposePage() {
  const { settings } = useSettings();
  const { setRun } = useAnalysisRun();
  const navigate = useNavigate();
  const version = useVersion();
  const [stage, setStage] = useState<Stage>({ kind: "compose" });

  const form = useForm<ComposeValues>({
    resolver: zodResolver(composeSchema),
    defaultValues: { image: null, caption: "" },
  });
  const image = form.watch("image");
  const caption = form.watch("caption");

  const [imageUrl, setImageUrl] = useState<string | null>(null);
  useEffect(() => {
    if (!image) return setImageUrl(null);
    const u = URL.createObjectURL(image);
    setImageUrl(u);
    return () => URL.revokeObjectURL(u);
  }, [image]);

  // A result belongs to exactly this image and caption: any edit asks for a new check.
  useEffect(() => {
    setStage((s) => (s.kind === "checked" ? { kind: "compose" } : s));
  }, [image, caption]);

  const served = version.data?.variants ?? [];
  const variant: Variant = served.includes(settings.defaultVariant as Variant)
    ? (settings.defaultVariant as Variant)
    : (served[0] ?? "M4");
  const historyOn = version.data?.history ?? false;

  const check = useMutation({ mutationFn: analyzePost });
  const onPost = form.handleSubmit(async (v) => {
    const file = v.image as File;
    if (settings.demoMode) return setStage({ kind: "checked", r: demoResult(variant), demo: true });
    try {
      const r = await check.mutateAsync({
        image: file,
        caption: v.caption,
        variant,
        policy_on: true,
        save_history: settings.saveHistory && historyOn,
      });
      setStage({ kind: "checked", r, demo: false });
    } catch {
      /* shown from check.error */
    }
  });

  const result = stage.kind === "compose" ? null : stage;
  const plan = useMemo(() => (result ? maskPlan(result.r, caption) : null), [result, caption]);
  const showMasked =
    result &&
    plan &&
    (stage.kind === "posted" ? stage.choice === "masked" : result.r.action === "mask_redact");
  const previewCaption = showMasked && plan ? redactCaption(caption, plan.spans) : caption;
  const previewBlur = showMasked && plan ? plan.regions : [];

  const why = () => {
    if (!result || !image) return;
    setRun({
      response: result.r,
      demo: result.demo,
      imageUrl: URL.createObjectURL(image),
      caption,
      fileName: image.name,
      at: new Date().toISOString(),
    });
    navigate("/results");
  };
  const reset = () => {
    form.reset({ image: null, caption: "" });
    setStage({ kind: "compose" });
    check.reset();
  };

  const err = check.error as ApiError | null;
  const provenance = result && (
    <Typography variant="caption" color="text.secondary" role="note">
      {result.demo
        ? "Demonstration mode: fixed example, no detector ran."
        : result.r.mock
          ? "Checked by the mock detector (placeholder scores; real policy engine)."
          : `Checked by ${result.r.model} (interim model, not a thesis result).`}{" "}
      Policy {result.r.policy_version}, detector {result.r.detector}.
    </Typography>
  );

  return (
    <>
      <PageHeader
        title="Create Post"
        subtitle="Write a post as you would on a social network. When you press Post, the privacy check runs first and tells you what it found before anything is shared."
      />
      <Alert severity="info" variant="outlined" sx={{ mb: 3 }}>
        Simulation: nothing is ever published. The image and caption are checked in memory and not stored.
      </Alert>
      <Grid container spacing={3}>
        <Grid size={{ xs: 12, md: 6 }}>
          <Card>
            <CardContent>
              {stage.kind === "posted" ? (
                <Box sx={{ textAlign: "center", py: 3 }}>
                  <CheckCircle2 size={40} aria-hidden />
                  <Typography variant="h2" sx={{ mt: 1 }} role="status">
                    {stage.choice === "masked" ? "Masked version posted" : "Posted"} (simulated)
                  </Typography>
                  <Typography color="text.secondary" sx={{ mt: 1 }}>
                    Nothing left this demo. Your post was not published anywhere.
                  </Typography>
                  <Button variant="contained" sx={{ mt: 2 }} onClick={reset}>
                    Write a new post
                  </Button>
                </Box>
              ) : (
                <Box component="form" noValidate onSubmit={onPost} aria-label="Write a post">
                  <Controller
                    control={form.control}
                    name="image"
                    render={({ field, fieldState }) => (
                      <ImageDropzone
                        value={field.value}
                        onChange={field.onChange}
                        error={fieldState.error?.message}
                      />
                    )}
                  />
                  <Controller
                    control={form.control}
                    name="caption"
                    render={({ field, fieldState }) => (
                      <TextField
                        {...field}
                        label="Caption"
                        placeholder="Write a caption…"
                        multiline
                        minRows={3}
                        fullWidth
                        sx={{ mt: 2 }}
                        error={Boolean(fieldState.error)}
                        helperText={fieldState.error?.message ?? `${caption.length} / ${MAX_CAPTION_CHARS}`}
                      />
                    )}
                  />
                  {err && (
                    <Alert severity="error" sx={{ mt: 2 }}>
                      {err.message}
                    </Alert>
                  )}
                  {stage.kind === "compose" && (
                    <Button
                      type="submit"
                      variant="contained"
                      size="large"
                      fullWidth
                      sx={{ mt: 2 }}
                      startIcon={<Send size={18} />}
                      disabled={check.isPending}
                    >
                      {check.isPending ? "Checking your post…" : "Post"}
                    </Button>
                  )}
                  {stage.kind === "checked" && plan && (
                    <Box sx={{ mt: 2 }}>
                      <Outcome
                        r={stage.r}
                        plan={plan}
                        onPost={(choice) =>
                          setStage({ kind: "posted", r: stage.r, demo: stage.demo, choice })
                        }
                        onEdit={() => setStage({ kind: "compose" })}
                        onWhy={why}
                      />
                      <Box sx={{ mt: 1.5 }}>{provenance}</Box>
                    </Box>
                  )}
                </Box>
              )}
            </CardContent>
          </Card>
        </Grid>
        <Grid size={{ xs: 12, md: 6 }}>
          <PostCard
            imageUrl={imageUrl}
            caption={previewCaption}
            blur={previewBlur}
            label={result && <ActionBadge action={result.r.action} />}
            footer={
              showMasked ? (
                <Chip size="small" label="Preview with flagged parts hidden" />
              ) : stage.kind === "posted" ? (
                <Chip size="small" color="success" label="Posted (simulated)" />
              ) : undefined
            }
          />
        </Grid>
      </Grid>
    </>
  );
}
