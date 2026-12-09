import { Button, Card } from "@mui/material";
import { createBrowserRouter, Link as RouterLink, type RouteObject } from "react-router-dom";
import { EmptyState } from "../components/common/States";
import { PageHeader } from "../components/common/PageHeader";
import { ResearchShell } from "../components/layout/ResearchShell";
import { UserShell } from "../components/layout/UserShell";
import { AnalysisPage } from "../features/analysis/AnalysisPage";
import { CheckPage } from "../features/check/CheckPage";
import { DatasetsPage } from "../features/datasets/DatasetsPage";
import { EvaluationPage } from "../features/evaluation/EvaluationPage";
import { MyChecksPage } from "../features/history/MyChecksPage";
import { HowItWorksPage } from "../features/how/HowItWorksPage";
import { PolicyPage } from "../features/policy/PolicyPage";
import { ReportPage } from "../features/report/ReportPage";
import { ModelsPage } from "../features/research/ModelsPage";
import { ResultsPage } from "../features/results/ResultsPage";
import { SettingsPage } from "../features/settings/SettingsPage";

function NotFound() {
  return (
    <>
      <PageHeader title="Page not found" />
      <Card>
        <EmptyState
          title="This page does not exist"
          action={
            <Button component={RouterLink} to="/" variant="contained">
              Check a post
            </Button>
          }
        />
      </Card>
    </>
  );
}

/** Two areas (D-073): the user's check, and a separate technical area for the thesis. */
export const routes: RouteObject[] = [
  {
    path: "/",
    element: <UserShell />,
    children: [
      { index: true, element: <CheckPage /> },
      { path: "report", element: <ReportPage /> },
      { path: "checks", element: <MyChecksPage /> },
      { path: "how", element: <HowItWorksPage /> },
      { path: "*", element: <NotFound /> },
    ],
  },
  {
    path: "/research",
    element: <ResearchShell />,
    children: [
      { index: true, element: <ModelsPage /> },
      { path: "evaluation", element: <EvaluationPage /> },
      { path: "datasets", element: <DatasetsPage /> },
      { path: "policy", element: <PolicyPage /> },
      { path: "check", element: <AnalysisPage /> },
      { path: "results", element: <ResultsPage /> },
      { path: "settings", element: <SettingsPage /> },
      { path: "*", element: <NotFound /> },
    ],
  },
];

export const createRouter = () => createBrowserRouter(routes);
