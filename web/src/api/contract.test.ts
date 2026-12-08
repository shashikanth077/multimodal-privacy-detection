import spec from "./openapi.json";
import { ACTIONS, FINDING_FIELDS, RESPONSE_FIELDS, VARIANTS } from "./types";

// Fails when src/ppc/api/schemas.py and src/api/types.ts drift apart.
type Schema = { properties: Record<string, { enum?: string[]; anyOf?: unknown[] }>; required?: string[] };
const schemas = (spec as unknown as { components: { schemas: Record<string, Schema> } }).components.schemas;

test("AnalyzeResponse fields match the API", () => {
  expect(Object.keys(schemas.AnalyzeResponse.properties).sort()).toEqual([...RESPONSE_FIELDS].sort());
  expect(schemas.AnalyzeResponse.properties.action.enum).toEqual([...ACTIONS]);
  expect(schemas.AnalyzeResponse.properties.detector.enum).toEqual([...VARIANTS]);
});

test("Finding fields match the API", () => {
  expect(Object.keys(schemas.Finding.properties).sort()).toEqual([...FINDING_FIELDS].sort());
  expect(schemas.Finding.properties.evidence.enum).toEqual(["image", "caption", "both"]);
});

test("the upload form fields match the API", () => {
  const body = (spec as unknown as { paths: Record<string, { post: { requestBody: { content: Record<string, { schema: Schema }> } } }> })
    .paths["/analyze"].post.requestBody.content["multipart/form-data"].schema;
  expect(Object.keys(body.properties).sort()).toEqual(["caption", "image", "policy_on", "variant"]);
  expect(body.properties.variant.enum).toEqual([...VARIANTS]);
});
