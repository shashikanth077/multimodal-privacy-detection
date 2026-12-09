import {
  Chip,
  Table,
  TableBody,
  TableCell,
  TableContainer,
  TableHead,
  TableRow,
  Typography,
} from "@mui/material";
import { PageHeader } from "../../components/common/PageHeader";
import { Section } from "../../components/common/StatCard";
import { ErrorState, LoadingState } from "../../components/common/States";
import { useResults, useVersion } from "../../hooks/queries";
import { VARIANTS, type Variant } from "../../types/api";
import { ServedModelCard } from "../evaluation/EvaluationPage";

const DETECTORS: Record<Variant, { name: string; input: string; view: string }> = {
  M1: { name: "Image only", input: "image", view: "image-only view of the report" },
  M2: { name: "Caption only", input: "caption", view: "caption-only view of the report" },
  M3: {
    name: "Late fusion",
    input: "image + caption, combined after scoring",
    view: "combined view (if M4 is not served)",
  },
  M4: {
    name: "Early fusion",
    input: "image + caption, combined before scoring",
    view: "combined view (default)",
  },
};

/** Research area home: which detectors exist, which the API serves now, and the served model card. */
export function ModelsPage() {
  const version = useVersion();
  const results = useResults();
  const served = version.data?.variants ?? [];
  return (
    <>
      <PageHeader
        title="Models"
        subtitle="The four detectors the thesis compares, which of them this API serves right now, and the card of the served model. Numbers come from committed result files only."
      />
      <Section title="Detectors" id="detectors">
        <TableContainer sx={{ overflowX: "auto" }}>
          <Table size="small" aria-label="Detectors">
            <TableHead>
              <TableRow>
                <TableCell>Id</TableCell>
                <TableCell>Detector</TableCell>
                <TableCell>Reads</TableCell>
                <TableCell>Used for</TableCell>
                <TableCell>Served now</TableCell>
              </TableRow>
            </TableHead>
            <TableBody>
              {VARIANTS.map((v) => (
                <TableRow key={v}>
                  <TableCell className="mono">{v}</TableCell>
                  <TableCell sx={{ fontWeight: 600 }}>{DETECTORS[v].name}</TableCell>
                  <TableCell>{DETECTORS[v].input}</TableCell>
                  <TableCell>{DETECTORS[v].view}</TableCell>
                  <TableCell>
                    {version.isLoading ? (
                      "…"
                    ) : served.includes(v) ? (
                      <Chip size="small" color="success" variant="outlined" label="yes" />
                    ) : (
                      <Chip size="small" variant="outlined" label="no" />
                    )}
                  </TableCell>
                </TableRow>
              ))}
            </TableBody>
          </Table>
        </TableContainer>
        <Typography variant="body2" color="text.secondary" sx={{ mt: 1.5 }}>
          {version.data
            ? version.data.detector === "mock"
              ? "The API runs the mock detector: every detector id is answered with placeholder scores."
              : `The API serves ${version.data.model}. Detectors it does not serve show as “not available” in the report.`
            : "API status unknown."}
        </Typography>
      </Section>
      {results.isLoading && <LoadingState rows={4} />}
      {results.isError && <ErrorState error={results.error} onRetry={() => results.refetch()} />}
      {results.data && <ServedModelCard m={results.data.served_model} />}
    </>
  );
}
