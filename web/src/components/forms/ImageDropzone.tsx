import { alpha, Box, Button, FormHelperText, Typography, useTheme } from "@mui/material";
import { ImagePlus, X } from "lucide-react";
import { type DragEvent, useEffect, useId, useRef, useState } from "react";
import { ACCEPTED_IMAGE_TYPES } from "../../services/apiClient";
import { bytes } from "../../utils/format";

/**
 * Drag-and-drop or click-to-choose image input. The preview is a local object URL: the image
 * never leaves the browser until "Analyse" is pressed, and is never stored.
 */
export function ImageDropzone({
  value,
  onChange,
  error,
}: {
  value: File | null;
  onChange: (f: File | null) => void;
  error?: string;
}) {
  const theme = useTheme();
  const id = useId();
  const input = useRef<HTMLInputElement>(null);
  const [over, setOver] = useState(false);
  const [preview, setPreview] = useState<string | null>(null);

  useEffect(() => {
    if (!value) return setPreview(null);
    const url = URL.createObjectURL(value);
    setPreview(url);
    return () => URL.revokeObjectURL(url);
  }, [value]);

  const pick = (files: FileList | null) => onChange(files?.[0] ?? null);
  const onDrop = (e: DragEvent) => {
    e.preventDefault();
    setOver(false);
    pick(e.dataTransfer.files);
  };

  return (
    <Box>
      <Typography component="label" htmlFor={id} variant="subtitle2" sx={{ display: "block", mb: 1 }}>
        Image
      </Typography>
      <Box
        onDragOver={(e) => {
          e.preventDefault();
          setOver(true);
        }}
        onDragLeave={() => setOver(false)}
        onDrop={onDrop}
        sx={{
          border: "2px dashed",
          borderColor: error
            ? "error.main"
            : over
              ? "primary.main"
              : alpha(theme.palette.primary.main, value ? 0.18 : 0.3),
          borderRadius: 3,
          p: 2,
          textAlign: "center",
          bgcolor: alpha(theme.palette.primary.main, over ? 0.08 : value ? 0 : 0.03),
          transition: "border-color 120ms, background-color 120ms",
          "&:hover": value ? undefined : { borderColor: "primary.main" },
        }}
      >
        <input
          ref={input}
          id={id}
          type="file"
          accept={ACCEPTED_IMAGE_TYPES.join(",")}
          className="visually-hidden"
          aria-describedby={`${id}-help`}
          aria-invalid={Boolean(error)}
          onChange={(e) => {
            pick(e.target.files);
            e.target.value = "";
          }}
        />
        {value && preview ? (
          <Box sx={{ display: "flex", gap: 2, alignItems: "center", textAlign: "left", flexWrap: "wrap" }}>
            <Box
              component="img"
              src={preview}
              alt="Preview of the selected image"
              sx={{
                width: 120,
                height: 120,
                objectFit: "cover",
                borderRadius: 2,
                border: 1,
                borderColor: "divider",
              }}
            />
            <Box sx={{ minWidth: 0, flex: 1 }}>
              <Typography sx={{ fontWeight: 600, wordBreak: "break-all" }}>{value.name}</Typography>
              <Typography variant="body2" color="text.secondary">
                {value.type || "unknown type"} · {bytes(value.size)}
              </Typography>
              <Box sx={{ display: "flex", gap: 1, mt: 1, flexWrap: "wrap" }}>
                <Button size="small" variant="outlined" onClick={() => input.current?.click()}>
                  Replace
                </Button>
                <Button
                  size="small"
                  color="inherit"
                  startIcon={<X size={14} />}
                  onClick={() => onChange(null)}
                >
                  Remove
                </Button>
              </Box>
            </Box>
          </Box>
        ) : (
          <Box sx={{ py: 2.5 }}>
            <Box
              aria-hidden
              sx={{
                mx: "auto",
                display: "grid",
                placeItems: "center",
                width: 56,
                height: 56,
                borderRadius: "50%",
                color: "primary.main",
                bgcolor: alpha(theme.palette.primary.main, 0.1),
              }}
            >
              <ImagePlus size={26} />
            </Box>
            <Typography sx={{ mt: 1.5, fontWeight: 600 }}>Drag an image here, or</Typography>
            <Button variant="outlined" sx={{ mt: 1 }} onClick={() => input.current?.click()}>
              Choose an image
            </Button>
          </Box>
        )}
      </Box>
      <FormHelperText id={`${id}-help`} error={Boolean(error)}>
        {error ?? "JPEG, PNG or WebP, up to 5 MB. Checked in memory, never stored."}
      </FormHelperText>
    </Box>
  );
}
