/**
 * The letter the navbar chip shows for a profile (§94a): the first visible
 * character of its name, upper-cased.
 *
 * "Character" means grapheme, not code unit: a Devanagari name starts with a
 * consonant that may carry a vowel sign ("कि"), and an emoji or accented letter
 * can be several code points. Slicing [0] would cut those in half. Intl.Segmenter
 * gives the whole cluster; where it's missing, Array.from at least keeps
 * surrogate pairs whole.
 */
export const profileInitial = (name) => {
  const text = String(name || "").trim();
  if (!text) return "";
  let first;
  if (typeof Intl !== "undefined" && Intl.Segmenter) {
    const it = new Intl.Segmenter(undefined, { granularity: "grapheme" })
      .segment(text)
      [Symbol.iterator]();
    first = it.next().value?.segment;
  } else {
    first = Array.from(text)[0];
  }
  return (first || "").toLocaleUpperCase();
};

export default profileInitial;
