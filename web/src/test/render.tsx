import { render } from "@testing-library/react";
import type { ReactElement } from "react";
import { createMemoryRouter, RouterProvider } from "react-router-dom";
import { AppProviders, makeQueryClient } from "../app/providers";
import { routes } from "../app/router";
import { DEFAULT_SETTINGS } from "../app/settings";
import type { SettingsValues } from "../utils/validation";

/** Render the whole app (real router, real providers) at a path. Services are mocked per test. */
export function renderApp(path = "/", settings: Partial<SettingsValues> = {}) {
  const router = createMemoryRouter(routes, { initialEntries: [path] });
  const client = makeQueryClient();
  client.setDefaultOptions({ queries: { retry: false, staleTime: Infinity }, mutations: { retry: 0 } });
  const utils = render(
    <AppProviders client={client} settings={{ ...DEFAULT_SETTINGS, ...settings }}>
      <RouterProvider router={router} />
    </AppProviders>,
  );
  return { ...utils, router };
}

export function renderWithProviders(ui: ReactElement) {
  return render(<AppProviders client={makeQueryClient()}>{ui}</AppProviders>);
}

export const pngFile = (name = "post.png", size = 64) =>
  new File([new Uint8Array(size)], name, { type: "image/png" });
