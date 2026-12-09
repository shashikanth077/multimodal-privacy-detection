import { screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { useState } from "react";
import { renderWithProviders } from "../test/render";
import { analyzeResponse } from "../test/fixtures";
import { ActionBadge, DecisionBanner } from "./common/ActionBadge";
import { ImageDropzone } from "./forms/ImageDropzone";
import { CategoryTable } from "./tables/CategoryTable";

test("action badge and banner show a word, not only a colour", () => {
  renderWithProviders(
    <>
      <ActionBadge action="block" />
      <DecisionBanner action="mask_redact" />
    </>,
  );
  expect(screen.getByText("Block")).toBeInTheDocument();
  expect(screen.getByRole("status")).toHaveTextContent("Mask / redact");
});

test("category table shows every category with threshold, action and rule", () => {
  renderWithProviders(<CategoryTable rows={analyzeResponse.categories} caption="cats" />);
  const table = screen.getByRole("table", { name: "cats" });
  expect(table).toHaveTextContent("Health");
  expect(table).toHaveTextContent("M03");
  expect(table).toHaveTextContent("not detected");
  expect(screen.getByRole("img", { name: /score 0.85.*threshold 0.50/ })).toBeInTheDocument();
});

function Harness() {
  const [f, setF] = useState<File | null>(null);
  return <ImageDropzone value={f} onChange={setF} />;
}

test("dropzone previews a chosen file and can remove it", async () => {
  renderWithProviders(<Harness />);
  await userEvent.upload(screen.getByLabelText("Image"), new File(["x"], "cat.png", { type: "image/png" }));
  expect(screen.getByText("cat.png")).toBeInTheDocument();
  expect(screen.getByAltText(/preview/i)).toBeInTheDocument();
  await userEvent.click(screen.getByRole("button", { name: "Remove" }));
  expect(screen.queryByText("cat.png")).not.toBeInTheDocument();
});
