import "@testing-library/jest-dom/vitest";

// jsdom has no object URLs; previews are local-only anyway.
if (!URL.createObjectURL) {
  Object.assign(URL, { createObjectURL: () => "blob:preview", revokeObjectURL: () => undefined });
}
