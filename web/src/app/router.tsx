import { Button, Card } from "@mui/material";
import { createBrowserRouter, Link as RouterLink, type RouteObject } from "react-router-dom";
import { EmptyState } from "../components/common/States";
import { PageHeader } from "../components/common/PageHeader";
import { AppShell } from "../components/layout/AppShell";
import { ComposePage } from "../features/compose/ComposePage";
import { AnalysisPage } from "../features/analysis/AnalysisPage";
import { DashboardPage } from "../features/dashboard/DashboardPage";
import { DatasetsPage } from "../features/datasets/DatasetsPage";
import { EvaluationPage } from "../features/evaluation/EvaluationPage";
import { HistoryPage } from "../features/history/HistoryPage";
import { PolicyPage } from "../features/policy/PolicyPage";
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
              Go to the dashboard
            </Button>
          }
        />
      </Card>
    </>
  );
}

export const routes: RouteObject[] = [
  {
    path: "/",
    element: <AppShell />,
    children: [
      { index: true, element: <DashboardPage /> },
      { path: "compose", element: <ComposePage /> },
      { path: "analyze", element: <AnalysisPage /> },
      { path: "results", element: <ResultsPage /> },
      { path: "policy", element: <PolicyPage /> },
      { path: "evaluation", element: <EvaluationPage /> },
      { path: "datasets", element: <DatasetsPage /> },
      { path: "history", element: <HistoryPage /> },
      { path: "settings", element: <SettingsPage /> },
      { path: "*", element: <NotFound /> },
    ],
  },
];

export const createRouter = () => createBrowserRouter(routes);
