import { Avatar, Box, Card, CardContent, Divider, IconButton, Typography } from "@mui/material";
import { Bookmark, Heart, MessageCircle, Send } from "lucide-react";
import type { ReactNode } from "react";
import type { Region } from "../../types/api";

/**
 * A neutral, generic post card (no real platform's branding or look). The image is a local
 * object URL; masked regions are blurred in the browser, nothing is re-uploaded.
 */
export function PostCard({
  imageUrl,
  caption,
  blur = [],
  label,
  footer,
}: {
  imageUrl: string | null;
  caption: string;
  blur?: Region[];
  label?: ReactNode;
  footer?: ReactNode;
}) {
  return (
    <Card sx={{ maxWidth: 470, mx: "auto", width: "100%" }} aria-label="Post preview">
      <Box sx={{ display: "flex", alignItems: "center", gap: 1.25, p: 1.5 }}>
        <Avatar sx={{ width: 34, height: 34, bgcolor: "primary.main", fontSize: 14 }} aria-hidden>
          You
        </Avatar>
        <Box sx={{ flex: 1, minWidth: 0 }}>
          <Typography sx={{ fontWeight: 650, lineHeight: 1.2 }}>you</Typography>
          <Typography variant="caption" color="text.secondary">
            Draft · not published
          </Typography>
        </Box>
        {label}
      </Box>
      <Box
        sx={{
          position: "relative",
          bgcolor: "action.hover",
          aspectRatio: imageUrl ? "1 / 1" : "16 / 9",
          overflow: "hidden",
        }}
      >
        {imageUrl ? (
          <Box
            component="img"
            src={imageUrl}
            alt="Image of the post"
            sx={{ width: "100%", height: "100%", objectFit: "cover", display: "block" }}
          />
        ) : (
          <Box
            sx={{
              position: "absolute",
              inset: 0,
              display: "grid",
              placeItems: "center",
              color: "text.secondary",
            }}
          >
            <Typography variant="body2">Your image appears here</Typography>
          </Box>
        )}
        {blur.map((r, i) => (
          <Box
            key={i}
            role="img"
            aria-label="Masked region"
            data-testid="masked-region"
            sx={{
              position: "absolute",
              left: `${r.x * 100}%`,
              top: `${r.y * 100}%`,
              width: `${r.w * 100}%`,
              height: `${r.h * 100}%`,
              backdropFilter: "blur(14px)",
              WebkitBackdropFilter: "blur(14px)",
              bgcolor: "rgba(127,127,127,0.25)",
              borderRadius: 1,
            }}
          />
        ))}
      </Box>
      <Box sx={{ display: "flex", px: 0.5, color: "text.secondary" }} aria-hidden>
        <IconButton tabIndex={-1} disabled>
          <Heart size={20} />
        </IconButton>
        <IconButton tabIndex={-1} disabled>
          <MessageCircle size={20} />
        </IconButton>
        <IconButton tabIndex={-1} disabled>
          <Send size={20} />
        </IconButton>
        <Box sx={{ flex: 1 }} />
        <IconButton tabIndex={-1} disabled>
          <Bookmark size={20} />
        </IconButton>
      </Box>
      <CardContent sx={{ pt: 0 }}>
        <Typography
          data-testid="post-caption"
          sx={{
            whiteSpace: "pre-wrap",
            wordBreak: "break-word",
            color: caption ? "text.primary" : "text.secondary",
          }}
        >
          {caption ? (
            <>
              <strong>you</strong> {caption}
            </>
          ) : (
            "Your caption appears here"
          )}
        </Typography>
      </CardContent>
      {footer && (
        <>
          <Divider />
          <Box sx={{ p: 1.5 }}>{footer}</Box>
        </>
      )}
    </Card>
  );
}
