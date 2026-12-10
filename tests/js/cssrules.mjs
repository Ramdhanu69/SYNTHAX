// style.css and index.html read for tests: the rules (innermost blocks, so those inside @media too)
// and the custom properties of :root.
import { readFileSync } from "node:fs";

export const STATIC = new URL("../../src/synthax/server/static/", import.meta.url);
export const css = readFileSync(new URL("style.css", STATIC), "utf8").replace(/\/\*[\s\S]*?\*\//g, "");
export const html = readFileSync(new URL("index.html", STATIC), "utf8");

export const rules = [...css.matchAll(/([^{}]+)\{([^{}]*)\}/g)].map((m) => ({
  selector: m[1].trim().replace(/\s+/g, " "),
  declarations: Object.fromEntries(m[2].split(";").map((d) => d.split(/:(.*)/s).map((s) => s && s.trim())).filter(([k, v]) => k && v)),
}));

export const vars = Object.fromEntries(
  Object.entries(rules.find((r) => r.selector === ":root").declarations).filter(([k]) => k.startsWith("--")),
);
