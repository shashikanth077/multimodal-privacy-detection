import { render, screen, waitFor } from "@testing-library/react";
import { afterEach, vi } from "vitest";
import { App } from "./App";

afterEach(() => vi.restoreAllMocks());

test("shows the research-prototype note", () => {
  vi.spyOn(globalThis, "fetch").mockResolvedValue(new Response('{"status":"ok"}'));
  render(<App />);
  expect(screen.getByRole("note")).toHaveTextContent(/research prototype/i);
});

test("reports API up when /health answers", async () => {
  vi.spyOn(globalThis, "fetch").mockResolvedValue(new Response('{"status":"ok"}'));
  render(<App />);
  await waitFor(() => expect(screen.getByTestId("api-status")).toHaveTextContent("up"));
});

test("reports API down when /health fails", async () => {
  vi.spyOn(globalThis, "fetch").mockRejectedValue(new Error("offline"));
  render(<App />);
  await waitFor(() => expect(screen.getByTestId("api-status")).toHaveTextContent("down"));
});
