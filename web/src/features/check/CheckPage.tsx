import { zodResolver } from "@hookform/resolvers/zod";
import {
  Alert,
  Box,
  Button,
  Card,
  CardContent,
  Checkbox,
  FormControlLabel,
  Grid,
  TextField,
  Typography,
} from "@mui/material";
import { useMutation } from "@tanstack/react-query";
import { EyeOff, Lock, ShieldCheck, Trash2 } from "lucide-react";
import { useEffect, useState } from "react";
import { Controller, useForm } from "react-hook-form";
import { useNavigate } from "react-router-dom";
import { useAnalysisRun } from "../../app/analysisStore";
import { useSettings } from "../../app/settings";
import { ImageDropzone } from "../../components/forms/ImageDropzone";
import { useServedVariants, useVersion } from "../../hooks/queries";
import { analyzePost } from "../../services/analysisService";
import { ApiError, MAX_CAPTION_CHARS } from "../../services/apiClient";
import type { AnalyzeRequest } from "../../types/api";
import { analysisSchema } from "../../utils/validation";
import { demoResult } from "../analysis/demoResult";
import { PostCard } from "./PostCard";
import { ProcessingSteps } from "./ProcessingSteps";
import { checkSteps, userVariant } from "./steps";

const schema = analysisSchema.pick({ image: true, caption: true });
type Values = { image: File | null; caption: string };

/**
 * Home (D-073): write the post as you would, then check it before sharing. Nothing is
 * published. The draft stays in this tab's memory so "Edit post" on the report comes back here.
 */
export function CheckPage() {
  const { settings, update } = useSettings();
  const { draft, setDraft, setRun } = useAnalysisRun();
  const navigate = useNavigate();
  const version = useVersion();
  const servedVariants = useServedVariants();
  const historyOn = version.data?.history === true;

  const form = useForm<Values>({ resolver: zodResolver(schema), defaultValues: draft });
  const image = form.watch("image");
  const caption = form.watch("caption");

  const [imageUrl, setImageUrl] = useState<string | null>(null);
  useEffect(() => {
    if (!image) return setImageUrl(null);
    const u = URL.createObjectURL(image);
    setImageUrl(u);
    return () => URL.revokeObjectURL(u);
  }, [image]);

  // The detector is resolved inside the request: if /version has not answered yet (cold start),
  // it is loaded first, so the check never sends a detector the API does not serve.
  const check = useMutation({
    mutationFn: async (req: Omit<AnalyzeRequest, "variant">) => {
      const variant = userVariant(await servedVariants());
      if (!variant) throw new ApiError(-1, "The checking service offers no detector right now.");
      return analyzePost({ ...req, variant });
    },
  });

  const onSubmit = form.handleSubmit(async (v) => {
    const file = v.image as File;
    setDraft({ image: file, caption: v.caption });
    const finish = (response: ReturnType<typeof demoResult>, demo: boolean) => {
      setRun({
        response,
        demo,
        imageUrl: URL.createObjectURL(file),
        caption: v.caption,
        fileName: file.name,
        at: new Date().toISOString(),
      });
      navigate("/report");
    };
    if (settings.demoMode) return finish(demoResult(userVariant(version.data?.variants ?? []) ?? "M1"), true);
    try {
      const r = await check.mutateAsync({
        image: file,
        caption: v.caption,
        policy_on: true, // the user view always applies the written policy
        save_history: settings.saveHistory && historyOn,
        compare: true,
      });
      finish(r, false);
    } catch {
      /* shown from check.error; which step failed is not known, so no step is marked */
    }
  });

  const clear = () => {
    form.reset({ image: null, caption: "" });
    setDraft({ image: null, caption: "" });
    check.reset();
  };

  const err = check.error as ApiError | null;
  const hasCaption = Boolean(caption.trim());

  return (
    <>
      <Box component="header" sx={{ mb: 3, maxWidth: 720 }}>
        <Typography
          variant="h1"
          id="page-title"
          tabIndex={-1}
          sx={{ fontSize: { xs: "1.75rem", sm: "2.25rem" } }}
        >
          Before you share, check what you reveal.
        </Typography>
        <Typography color="text.secondary" sx={{ mt: 1 }}>
          Add the photo and caption you plan to post. The check looks at both, together, and tells you which
          private information they may reveal, and why. You decide what to do; this app never publishes
          anything.
        </Typography>
      </Box>
      <Grid container spacing={3}>
        <Grid size={{ xs: 12, md: 7 }}>
          <Card>
            <CardContent>
              <Box component="form" noValidate onSubmit={onSubmit} aria-label="Your post">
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
                      placeholder="Write the caption you plan to post (optional)"
                      multiline
                      minRows={3}
                      fullWidth
                      sx={{ mt: 2 }}
                      error={Boolean(fieldState.error)}
                      helperText={fieldState.error?.message ?? `${caption.length} / ${MAX_CAPTION_CHARS}`}
                    />
                  )}
                />
                {historyOn && (
                  <FormControlLabel
                    sx={{ mt: 1 }}
                    control={
                      <Checkbox
                        checked={settings.saveHistory}
                        onChange={(e) => update({ saveHistory: e.target.checked })}
                      />
                    }
                    label="Keep a record in My Checks (scores and recommendation only, never the image or caption)"
                  />
                )}
                {err && (
                  <Alert severity="error" sx={{ mt: 2 }}>
                    The check did not finish: {err.message}
                  </Alert>
                )}
                {check.isPending && (
                  <Box sx={{ mt: 2 }} aria-live="polite">
                    <ProcessingSteps steps={checkSteps("running", hasCaption)} />
                    <Typography variant="body2" color="text.secondary" sx={{ mt: 1 }}>
                      These steps run together in one request and finish together.
                    </Typography>
                  </Box>
                )}
                <Box sx={{ display: "flex", gap: 1, mt: 2, flexWrap: "wrap" }}>
                  <Button
                    type="submit"
                    variant="contained"
                    size="large"
                    startIcon={<ShieldCheck size={18} />}
                    disabled={check.isPending}
                    sx={{ flex: { xs: "1 1 100%", sm: "0 0 auto" } }}
                  >
                    {check.isPending ? "Checking your post…" : "Check My Post"}
                  </Button>
                  {(image || caption) && !check.isPending && (
                    <Button color="inherit" onClick={clear} startIcon={<Trash2 size={16} />}>
                      Clear
                    </Button>
                  )}
                </Box>
              </Box>
            </CardContent>
          </Card>
          <Box
            component="ul"
            aria-label="How your data is handled"
            sx={{ listStyle: "none", p: 0, mt: 2, display: "grid", gap: 1 }}
          >
            <Assurance icon={<EyeOff size={16} />}>
              This app does not publish. Nothing you add here is posted anywhere.
            </Assurance>
            <Assurance icon={<Lock size={16} />}>
              The image and caption are checked in memory and are not stored or logged. Reloading the page
              clears them.
            </Assurance>
            <Assurance icon={<Trash2 size={16} />}>
              {historyOn
                ? "Only if you tick the box, My Checks keeps the scores and the recommendation, never the post. Entries expire after the retention period shown there, and you can delete them at any time."
                : "My Checks is switched off on this server, so nothing about your check is kept."}
            </Assurance>
          </Box>
        </Grid>
        <Grid size={{ xs: 12, md: 5 }}>
          <Typography variant="overline" color="text.secondary" component="h2">
            Draft preview
          </Typography>
          <PostCard imageUrl={imageUrl} caption={caption} />
        </Grid>
      </Grid>
    </>
  );
}

function Assurance({ icon, children }: { icon: React.ReactNode; children: React.ReactNode }) {
  return (
    <Box component="li" sx={{ display: "flex", gap: 1, alignItems: "flex-start", color: "text.secondary" }}>
      <Box sx={{ mt: "2px" }} aria-hidden>
        {icon}
      </Box>
      <Typography variant="body2">{children}</Typography>
    </Box>
  );
}
