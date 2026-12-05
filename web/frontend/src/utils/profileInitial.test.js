import { profileInitial } from "./profileInitial";

describe("profileInitial", () => {
  it("upper-cases the first letter", () => {
    expect(profileInitial("ashu")).toBe("A");
    expect(profileInitial("  Owner TP")).toBe("O");
  });

  it("keeps a Devanagari consonant together with its vowel sign", () => {
    // "कि" is क + ि — cutting at [0] would drop the vowel sign.
    expect(profileInitial("किरण")).toBe("कि");
  });

  it("keeps a surrogate pair whole", () => {
    expect(profileInitial("🌙 Moon")).toBe("🌙");
  });

  it("is empty for a missing name, so the chip falls back to the icon", () => {
    expect(profileInitial("")).toBe("");
    expect(profileInitial(null)).toBe("");
    expect(profileInitial("   ")).toBe("");
  });
});
