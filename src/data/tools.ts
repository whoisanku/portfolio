/**
 * Things I've made for other people to use, listed on /tools. Each kind
 * of tool gets its own card there; add a kind to the union for a new one.
 */

export interface FontTool {
  kind: "font";
  name: string;
  /** The @font-face family the site already loads, for the type tester. */
  family: string;
  /** Served from public/, so the download keeps a readable file name. */
  href: string;
  format: string;
  sample: string;
}

export type Tool = FontTool;

/** Built by scripts/font/build.py. */
export const ankitHand: FontTool = {
  kind: "font",
  name: "Ankit Hand",
  family: "Ankit Hand",
  href: "/fonts/AnkitHand-Regular.ttf",
  format: "ttf",
  sample: "The quick brown fox jumps over the lazy dog",
};

export const tools: Tool[] = [ankitHand];
