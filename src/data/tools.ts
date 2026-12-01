/**
 * Things I've made for other people to use, listed on /tools. Each kind
 * of tool gets its own card there; add a kind to the union for a new one.
 */

export interface FontTool {
  kind: "font";
  name: string;
  description: string;
  /** The @font-face family the site already loads, for the type tester. */
  family: string;
  /** Served from public/, so the download keeps a readable file name. */
  href: string;
  format: string;
  size: string;
  characters: number;
  license: { name: string; url: string };
  coverage: string;
  sample: string;
}

export type Tool = FontTool;

export const ankitHand: FontTool = {
  kind: "font",
  name: "Ankit Hand",
  description: "My own handwriting, made into a font you can install.",
  family: "Ankit Hand",
  href: "/fonts/AnkitHand-Regular.ttf",
  format: "ttf",
  size: "27 KB",
  characters: 90,
  license: { name: "SIL Open Font License", url: "https://openfontlicense.org" },
  coverage:
    "Covers A–Z, a–z, 0–9 and common punctuation. Accents and curly quotes aren't drawn yet.",
  sample: "The quick brown fox jumps over the lazy dog",
};

export const tools: Tool[] = [ankitHand];
