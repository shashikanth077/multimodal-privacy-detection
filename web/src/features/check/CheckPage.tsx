import { zodResolver } from "@hookform/resolvers/zod";
import {
  Alert,
  Box,
  Button,
  Card,
  CardContent,
  Checkbox,
  Chip,
  FormControlLabel,
  Grid,
  TextField,
  Typography,
} from "@mui/material";
import { useMutation } from "@tanstack/react-query";
import { alpha, useTheme } from "@mui/material/styles";
import { EyeOff, Lock, ShieldCheck, Sparkles, Trash2 } from "lucide-react";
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
import { EXAMPLES, type Example, exampleImage } from "./examples";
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
  const theme = useTheme();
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

  const [exampleError, setExampleError] = useState(false);
  const applyExample = async (ex: Example) => {
    const file = await exampleImage(ex);
    if (!file) return setExampleError(true);
    setExampleError(false);
    check.reset();
    form.setValue("image", file, { shouldValidate: true });
    form.setValue("caption", ex.caption, { shouldValidate: true });
  };

  const clear = () => {
    form.reset({ image: null, caption: "" });
    setDraft({ image: null, caption: "" });
    check.reset();
  };

  const err = check.error as ApiError | null;
  const hasCaption = Boolean(caption.trim());

  return (
    <>
      <Box component="header" sx={{ mb: { xs: 3, sm: 4 }, maxWidth: 760, pt: { sm: 1 } }}>
        <Box
          sx={{
            display: "inline-flex",
            alignItems: "center",
            gap: 0.75,
            px: 1.25,
            py: 0.5,
            mb: 1.5,
            borderRadius: 99,
            border: 1,
            borderColor: alpha(theme.palette.primary.main, 0.25),
            bgcolor: alpha(theme.palette.primary.main, 0.07),
            color: "primary.main",
            fontSize: 13,
            fontWeight: 600,
          }}
        >
          <Lock size={14} aria-hidden /> Checked in memory · nothing is published
        </Box>
        <Typography
          variant="h1"
          id="page-title"
          tabIndex={-1}
          sx={{ fontSize: { xs: "2rem", sm: "2.75rem" }, letterSpacing: "-0.03em" }}
        >
          Before you share,{" "}
          <Box
            component="span"
            sx={{
              background: `linear-gradient(90deg, ${theme.palette.primary.main}, ${theme.palette.mode === "dark" ? "#c4b5fd" : "#7c3aed"})`,
              WebkitBackgroundClip: "text",
              backgroundClip: "text",
              color: "transparent",
            }}
          >
            check what you reveal.
          </Box>
        </Typography>
        <Typography color="text.secondary" sx={{ mt: 1.5, fontSize: { sm: "1.075rem" }, lineHeight: 1.6 }}>
          Add the photo and caption you plan to post. The check looks at both, together, and tells you which
          private information they may reveal, and why. You decide what to do; this app never publishes
          anything.
        </Typography>
      </Box>
      <Grid container spacing={3}>
        <Grid size={{ xs: 12, md: 7 }}>
          <Card>
            <CardContent>
              <Box
                role="group"
                aria-labelledby="examples-h"
                sx={{
                  mb: 2,
                  p: 1.5,
                  borderRadius: 3,
                  border: 1,
                  borderStyle: "dashed",
                  borderColor: alpha(theme.palette.primary.main, 0.3),
                  bgcolor: alpha(theme.palette.primary.main, 0.03),
                }}
              >
                <Typography
                  id="examples-h"
                  variant="body2"
                  sx={{ fontWeight: 650, display: "flex", alignItems: "center", gap: 0.75 }}
                >
                  <Sparkles size={16} aria-hidden /> No photo at hand? Try an invented example
                </Typography>
                <Box sx={{ display: "flex", flexWrap: "wrap", gap: 1, mt: 1 }}>
                  {EXAMPLES.map((ex) => (
                    <Chip
                      key={ex.id}
                      label={ex.label}
                      variant="outlined"
                      onClick={() => void applyExample(ex)}
                      disabled={check.isPending}
                    />
                  ))}
                </Box>
                <Typography variant="caption" color="text.secondary" component="p" sx={{ mt: 1 }}>
                  Plain cards with made-up text, drawn in your browser. No real person, nothing downloaded.
                </Typography>
                {exampleError && (
                  <Typography variant="caption" color="error" component="p">
                    This browser cannot draw the example picture; add your own image instead.
                  </Typography>
                )}
              </Box>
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
                    sx={{ flex: { xs: "1 1 100%", sm: "0 0 auto" }, minWidth: { sm: 200 } }}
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
            sx={{ listStyle: "none", p: 0, m: 0, mt: 2, display: "grid", gap: 1.25 }}
          >
            <Assurance icon={<EyeOff size={16} />}>
              This app does not publish. Nothing you add here is posted anywhere.
            </Assurance>
            <Assurance icon={<Lock size={16} />}>
              Checked in memory, never stored or logged. Reloading the page clears it.
            </Assurance>
            <Assurance icon={<Trash2 size={16} />}>
              {historyOn
                ? "Only if you tick the box: My Checks keeps the scores and the recommendation (they show which categories were flagged, e.g. health), never the post. Entries expire, and you can delete them."
                : "My Checks is switched off on this server, so nothing about your check is kept."}
            </Assurance>
          </Box>
        </Grid>
        <Grid size={{ xs: 12, md: 5 }}>
          <Box sx={{ position: { md: "sticky" }, top: { md: 88 } }}>
            <Typography
              variant="overline"
              color="text.secondary"
              component="h2"
              sx={{ display: "block", mb: 0.5, textAlign: { md: "center" } }}
            >
              Draft preview
            </Typography>
            <PostCard imageUrl={imageUrl} caption={caption} />
          </Box>
        </Grid>
      </Grid>
    </>
  );
}

function Assurance({ icon, children }: { icon: React.ReactNode; children: React.ReactNode }) {
  const theme = useTheme();
  return (
    <Box
      component="li"
      sx={{ display: "flex", gap: 1.25, alignItems: "flex-start", color: "text.secondary" }}
    >
      <Box
        aria-hidden
        sx={{
          flexShrink: 0,
          display: "grid",
          placeItems: "center",
          width: 28,
          height: 28,
          borderRadius: 2,
          color: "primary.main",
          bgcolor: alpha(theme.palette.primary.main, 0.08),
        }}
      >
        {icon}
      </Box>
      <Typography variant="body2" sx={{ pt: "4px" }}>
        {children}
      </Typography>
    </Box>
  );
}
