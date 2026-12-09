import spec from "./openapi.json";
import {
  ACTIONS,
  CATEGORY_RESULT_FIELDS,
  FINDING_FIELDS,
  HISTORY_ITEM_FIELDS,
  RESPONSE_FIELDS,
  VARIANTS,
} from "./api";

// Fails when src/ppc/api/*.py and src/types/api.ts drift apart.
type Schema = {
  properties: Record<string, { enum?: string[]; anyOf?: unknown[]; $ref?: string }>;
  required?: string[];
};
type Spec = {
  components: { schemas: Record<string, Schema & { enum?: string[] }> };
  paths: Record<string, Record<string, { requestBody?: { content: Record<string, { schema: Schema }> } }>>;
};
const s = spec as unknown as Spec;
const schemas = s.components.schemas;
const keys = (name: string) => Object.keys(schemas[name].properties).sort();

test("AnalyzeResponse fields match the API", () => {
  expect(keys("AnalyzeResponse")).toEqual([...RESPONSE_FIELDS].sort());
  expect(schemas.AnalyzeResponse.properties.action.enum).toEqual([...ACTIONS]);
  expect(schemas.AnalyzeResponse.properties.detector.enum).toEqual([...VARIANTS]);
});

test("Finding and CategoryResult fields match the API", () => {
  expect(keys("Finding")).toEqual([...FINDING_FIELDS].sort());
  expect(keys("CategoryResult")).toEqual([...CATEGORY_RESULT_FIELDS].sort());
  expect(schemas.CategoryResult.properties.action.enum).toEqual([...ACTIONS]);
});

test("ModalityView fields match the API", () => {
  expect(keys("ModalityView")).toEqual(
    ["action", "available", "categories", "detector", "findings", "reason", "view"].sort(),
  );
});

test("History items match the API (metadata only)", () => {
  expect(keys("HistoryItem")).toEqual([...HISTORY_ITEM_FIELDS].sort());
  const fields = HISTORY_ITEM_FIELDS as readonly string[];
  for (const forbidden of ["caption", "image", "image_hash", "findings"]) {
    expect(fields).not.toContain(forbidden);
  }
});

test("the upload form fields match the API", () => {
  const body = s.paths["/analyze"].post.requestBody!.content["multipart/form-data"].schema;
  expect(Object.keys(body.properties).sort()).toEqual(
    ["caption", "compare", "image", "policy_on", "save_history", "variant"].sort(),
  );
  expect(body.properties.variant.enum).toEqual([...VARIANTS]);
});

test("every endpoint the web app calls exists", () => {
  for (const [path, method] of [
    ["/version", "get"],
    ["/policy", "get"],
    ["/policy/simulate", "post"],
    ["/results", "get"],
    ["/datasets", "get"],
    ["/history", "get"],
    ["/history", "delete"],
    ["/history/{item_id}", "get"],
    ["/history/{item_id}", "delete"],
  ]) {
    expect(s.paths[path]?.[method], `${method} ${path}`).toBeDefined();
  }
});
