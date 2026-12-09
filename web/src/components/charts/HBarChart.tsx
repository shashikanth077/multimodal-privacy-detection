import { Box, useTheme } from "@mui/material";
import { Bar, BarChart, CartesianGrid, Legend, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";

export interface Series {
  key: string;
  label: string;
  color?: string;
}

/**
 * Horizontal bar chart for category-wise numbers. Values come straight from API responses
 * (committed result files); a missing value is drawn as no bar, never as zero.
 */
export function HBarChart({
  data,
  series,
  domain,
  ariaLabel,
  format = (v: number) => String(v),
  integer = false,
}: {
  data: Record<string, string | number | null>[];
  series: Series[];
  domain?: [number, number];
  ariaLabel: string;
  format?: (v: number) => string;
  integer?: boolean;
}) {
  const theme = useTheme();
  const palette = [
    theme.palette.primary.main,
    theme.palette.mode === "dark" ? "#f4b860" : "#b54708",
    "#12b76a",
  ];
  const height = Math.max(160, data.length * (series.length > 1 ? 34 : 26) + 60);
  return (
    <Box role="img" aria-label={ariaLabel} sx={{ width: "100%", height }}>
      <ResponsiveContainer>
        <BarChart data={data} layout="vertical" margin={{ left: 8, right: 16, top: 4, bottom: 4 }}>
          <CartesianGrid horizontal={false} stroke={theme.palette.divider} />
          <XAxis
            type="number"
            allowDecimals={!integer}
            domain={domain ?? [0, "auto"]}
            tickFormatter={format}
            stroke={theme.palette.text.secondary}
            fontSize={12}
          />
          <YAxis
            type="category"
            dataKey="name"
            width={150}
            stroke={theme.palette.text.secondary}
            fontSize={12}
            interval={0}
          />
          <Tooltip
            formatter={(v) => (typeof v === "number" ? format(v) : String(v))}
            contentStyle={{
              background: theme.palette.background.paper,
              border: `1px solid ${theme.palette.divider}`,
              borderRadius: 8,
            }}
          />
          {series.length > 1 && <Legend />}
          {series.map((s, i) => (
            <Bar
              key={s.key}
              dataKey={s.key}
              name={s.label}
              fill={s.color ?? palette[i % palette.length]}
              radius={[0, 4, 4, 0]}
              isAnimationActive={false}
            />
          ))}
        </BarChart>
      </ResponsiveContainer>
    </Box>
  );
}
