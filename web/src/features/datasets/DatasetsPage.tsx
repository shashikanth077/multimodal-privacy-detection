import { Alert, Box, Chip, Grid, Typography } from "@mui/material";
import { HBarChart } from "../../components/charts/HBarChart";
import { PageHeader } from "../../components/common/PageHeader";
import { Section, StatCard } from "../../components/common/StatCard";
import { ErrorState, LoadingState, NotAvailable } from "../../components/common/States";
import { useDatasets } from "../../hooks/queries";
import type { DatasetInfo } from "../../types/api";
import { count } from "../../utils/format";
import { LabelsView } from "./LabelsView";

export function DatasetsPage() {
  const q = useDatasets();
  return (
    <>
      <PageHeader
        title="Datasets"
        subtitle="Facts from the committed Phase 1 reports: five-category taxonomy, label counts, annotation status and the dataset loads. No images, captions or item ids are shown or stored in the repository — only manifests and counts."
      />
      {q.isLoading && <LoadingState rows={5} />}
      {q.isError && <ErrorState error={q.error} onRetry={() => q.refetch()} />}
      {q.data && <LabelsView labels={q.data.labels} />}
      {q.data?.datasets.map((d) => (
        <DatasetView key={d.id} d={d} />
      ))}
      {q.data?.label_inventory && (
        <Typography variant="body2" color="text.secondary">
          Label inventory: <span className="mono">{q.data.label_inventory}</span>
        </Typography>
      )}
    </>
  );
}

function DatasetView({ d }: { d: DatasetInfo }) {
  if (!d.available)
    return (
      <Section title={d.name} id={d.id}>
        <NotAvailable title={d.name} reason={d.reason ?? "no report"} command={`report: ${d.report}`} />
      </Section>
    );
  const counts = Object.entries(d.counts ?? {});
  const splits = Object.entries(d.per_split ?? {});
  const labels = Object.entries(d.label_positives ?? {}).sort((a, b) => b[1] - a[1]);
  const attrs = Object.entries(d.profile_attributes ?? {});
  return (
    <Section title={d.name} id={d.id} actions={<Chip label={d.kind} variant="outlined" />}>
      <Typography variant="body2" color="text.secondary" sx={{ mb: 2 }}>
        Unit: {d.unit} · split by {d.split_by}
        {d.source && (
          <>
            {" "}
            · source <span className="mono">{d.source}</span>
          </>
        )}
        {d.source_commit && (
          <>
            {" "}
            @ <span className="mono">{d.source_commit.slice(0, 10)}</span>
          </>
        )}{" "}
        · report <span className="mono">{d.report}</span>
      </Typography>
      <Grid container spacing={2} sx={{ mb: 2 }}>
        {counts.map(([k, v]) => (
          <Grid key={k} size={{ xs: 6, md: 3 }}>
            <StatCard label={k.replace(/_/g, " ")} value={count(v)} />
          </Grid>
        ))}
      </Grid>
      {splits.length > 0 && (
        <Box sx={{ mb: 3 }}>
          <Typography variant="h3" sx={{ mb: 1 }}>
            Official splits
          </Typography>
          <HBarChart
            data={splits.map(([s, v]) => ({
              name: s,
              images: v.images ?? null,
              with_url: v.with_url ?? null,
            }))}
            series={[
              { key: "images", label: "Images" },
              { key: "with_url", label: "With a working URL" },
            ]}
            ariaLabel={`${d.name} images per split`}
            integer
            format={(v) => v.toLocaleString("en-GB")}
          />
        </Box>
      )}
      {labels.length > 0 && (
        <Box sx={{ mb: 2 }}>
          <Typography variant="h3" sx={{ mb: 1 }}>
            Label positives (all images, source labels before mapping)
          </Typography>
          <HBarChart
            data={labels.map(([name, v]) => ({ name, positives: v }))}
            series={[{ key: "positives", label: "Positives" }]}
            ariaLabel={`${d.name} positives per source label`}
            integer
            format={(v) => v.toLocaleString("en-GB")}
          />
        </Box>
      )}
      {attrs.length > 0 && (
        <Box>
          <Typography variant="h3" sx={{ mb: 1 }}>
            Profile attributes present
          </Typography>
          <Box sx={{ display: "flex", flexWrap: "wrap", gap: 1 }}>
            {attrs.map(([a, v]) => (
              <Chip key={a} label={`${a}: ${count(v)}`} variant="outlined" />
            ))}
          </Box>
        </Box>
      )}
      {d.note && (
        <Alert severity="info" variant="outlined" sx={{ mt: 2 }}>
          {d.note}
        </Alert>
      )}
    </Section>
  );
}
