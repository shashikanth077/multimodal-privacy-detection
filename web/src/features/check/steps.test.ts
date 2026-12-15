import { describe, expect, it } from "vitest";
import { userVariant } from "./steps";

describe("userVariant", () => {
  it("prefers a fused detector when the API serves one", () => {
    expect(userVariant(["M1", "M2", "M3", "M4"])).toBe("M4");
    expect(userVariant(["M1", "M3"])).toBe("M3");
  });

  it("uses what the API serves (the interim model serves only M1)", () => {
    expect(userVariant(["M1"])).toBe("M1");
  });

  it("never guesses a detector before /version has answered", () => {
    expect(userVariant([])).toBeUndefined();
  });
});
