import { ACTIONS } from "../api/types";
import { ACTION_META, categoryLabel, riskWord } from "./risk";

test("scores become words: reason before score", () => {
  expect([0.1, 0.49, 0.5, 0.79, 0.8, 1].map(riskWord)).toEqual(["low", "low", "medium", "medium", "high", "high"]);
});

test("every action has an icon and a word, never colour alone", () => {
  for (const a of ACTIONS) {
    expect(ACTION_META[a].icon).not.toBe("");
    expect(ACTION_META[a].label).not.toBe("");
  }
  expect(new Set(ACTIONS.map((a) => ACTION_META[a].icon)).size).toBe(3);
});

test("category labels are readable", () => {
  expect(categoryLabel("address_or_identifier")).toBe("Address or identifier");
});
