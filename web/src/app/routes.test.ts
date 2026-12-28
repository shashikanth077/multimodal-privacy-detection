import { expect, test } from "vitest";
// @ts-expect-error plain ES module used by the build script
import { ROUTES } from "../../scripts/spa-routes.mjs";
import { routes } from "./router";

test("every fixed route gets its own index.html for direct links (spa-routes.mjs)", () => {
  const paths: string[] = [];
  for (const top of routes) {
    const base = (top.path ?? "").replace(/^\//, "");
    if (base) paths.push(base);
    for (const c of top.children ?? []) {
      if (!c.path || c.path === "*") continue;
      paths.push(base ? `${base}/${c.path}` : c.path);
    }
  }
  expect([...ROUTES].sort()).toEqual(paths.sort());
});
