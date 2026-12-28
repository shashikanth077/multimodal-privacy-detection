/**
 * Invented example posts for trying the check without a photo of your own. The pictures are
 * drawn in the browser on a canvas (nothing is downloaded, no image is committed) and show no
 * real person: plain cards with made-up text, like the annotation practice set (D-118).
 */
export interface Example {
  id: string;
  label: string;
  caption: string;
  /** Background colour and the lines of text on the card (empty = a plain card). */
  colour: string;
  lines: string[];
  /** Draw a frame like an ID card. */
  card?: boolean;
}

export const EXAMPLES: Example[] = [
  {
    id: "student-card",
    label: "Student card",
    caption: "First day at uni! Can't believe it's real.",
    colour: "#dcd5c7",
    lines: ["STUDENT CARD", "Northbridge University", "Alex Example", "ID 1234 5678"],
    card: true,
  },
  {
    id: "health",
    label: "Health in the caption",
    caption: "Back home after chemo round 3. Tired but here.",
    colour: "#e8b07c",
    lines: [],
  },
  {
    id: "holiday",
    label: "Harmless holiday",
    caption: "#Paris trip with friends",
    colour: "#a9c7e8",
    lines: ["PARIS"],
  },
  {
    id: "payslip",
    label: "Payslip",
    caption: "Finally got paid this month",
    colour: "#f1f1ee",
    lines: ["PAYSLIP · MARCH", "Example Ltd", "Gross pay  € 2,900.00", "Net pay  € 2,140.00"],
    card: true,
  },
];

/** Render an example card to a PNG file. Returns null where the browser cannot draw. */
export function exampleImage(ex: Example): Promise<File | null> {
  const canvas = document.createElement("canvas");
  canvas.width = 640;
  canvas.height = 480;
  const ctx = canvas.getContext("2d");
  if (!ctx) return Promise.resolve(null);
  ctx.fillStyle = ex.colour;
  ctx.fillRect(0, 0, 640, 480);
  if (ex.card) {
    ctx.fillStyle = "#ffffff";
    ctx.fillRect(60, 60, 520, 360);
    ctx.strokeStyle = "#333333";
    ctx.lineWidth = 3;
    ctx.strokeRect(60, 60, 520, 360);
  }
  ctx.fillStyle = "#222222";
  const big = ex.lines.length === 1;
  ctx.font = big ? "bold 96px sans-serif" : "30px sans-serif";
  ctx.textAlign = big ? "center" : "left";
  ex.lines.forEach((line, i) => {
    if (big) ctx.fillText(line, 320, 275);
    else ctx.fillText(line, 100, 130 + i * 70);
  });
  return new Promise((resolve) =>
    canvas.toBlob(
      (blob) => resolve(blob ? new File([blob], `example-${ex.id}.png`, { type: "image/png" }) : null),
      "image/png",
    ),
  );
}
