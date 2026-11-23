import i18n from "./i18n";
import type { Row } from "./types";

export function ui(key: string): string {
  return text("ui", key);
}

function text(ns: string, key: string): string {
  if (!i18n.exists(key, { ns })) return key;
  return String(i18n.t(key, { ns }));
}

export function humanize(value: string): string {
  return value
    .replace(/([a-z])([A-Z])/g, "$1 $2")
    .replace(/([A-Z]+)([A-Z][a-z])/g, "$1 $2");
}

export function recipeName(id: string): string | null {
  if (!i18n.exists(id, { ns: "recipes" })) return null;
  return String(i18n.t(id, { ns: "recipes" }));
}

export function label(key: string): string {
  const named = text("labels", key);
  if (named !== key) return named;
  if (key.startsWith("recipe.")) {
    const known = recipeName(key.slice(7));
    if (known) return known;
    return `${ui("recipe")} ${key.slice(7)}`;
  }
  const parts = key.split(".");
  const tail = humanize(parts.pop() || key);
  const head = parts[0];
  if (head && text("labels", head) !== head) return `${text("labels", head)} · ${tail}`;
  return tail;
}

export function infoTip(key: string): string {
  const named = text("info", key);
  if (named !== key) return named;
  if (key.startsWith("recipe.") && recipeName(key.slice(7))) return ui("siblingRecipe");
  return "";
}

export function modeLabel(code: unknown, dispensing: unknown): string {
  if (code === null || code === undefined || code === "") return "—";
  const named = text("mode", String(code));
  if (named === String(code)) return `${ui("code")} ${code}`;
  if (Number(code) === 7 && Number(dispensing) > 0) return ui("modeDispensing");
  return named;
}

export function formatValue(value: unknown, key: string, dispensing?: unknown): string {
  if (value === null || value === undefined) return "—";
  if (key === "CurrMode") return modeLabel(value, dispensing);
  if (typeof value === "boolean") return value ? ui("yes") : ui("no");
  if (typeof value === "number") return String(value);

  let raw: unknown = value;
  if (typeof value === "string") {
    const trimmed = value.trim();
    if ((trimmed.startsWith("[") && trimmed.endsWith("]")) || (trimmed.startsWith("{") && trimmed.endsWith("}"))) {
      try {
        raw = JSON.parse(trimmed);
      } catch {
        raw = value;
      }
    }
  }
  if (Array.isArray(raw)) {
    if (!raw.length) return "—";
    if (raw.every((item) => ["string", "number", "boolean"].includes(typeof item))) {
      const joined = raw.join(", ");
      return joined.length > 100 ? ui("items").replace("{n}", String(raw.length)) : joined;
    }
    return ui("items").replace("{n}", String(raw.length));
  }
  if (raw && typeof raw === "object") {
    const encoded = JSON.stringify(raw);
    return encoded.length > 100 ? `${encoded.slice(0, 90)}…` : encoded;
  }
  const rendered = String(raw);
  if (key === "Status") {
    const named = text("status", rendered);
    if (named !== rendered) return named;
  }
  const pretty = /^[A-Za-z]+$/.test(rendered) && /[a-z][A-Z]/.test(rendered) ? humanize(rendered) : rendered;
  return pretty.length > 120 ? `${pretty.slice(0, 100)}…` : pretty;
}

export function translateAlert(raw: string): string {
  const coded = raw.match(/^([a-z0-9_]+):(\d+(?:\.\d+)?)$/);
  if (coded) {
    const named = text("alerts", coded[1]);
    return `${named === coded[1] ? coded[1] : named} (${coded[2]}%)`;
  }
  const legacy = raw.match(/^(.*) \((\d+(?:\.\d+)?)%\)$/);
  const base = legacy ? legacy[1] : raw;
  const named = text("alerts", base);
  const labelText = named === base && base.startsWith("alarms.") ? label(base) : named;
  return legacy ? `${labelText} (${legacy[2]}%)` : labelText;
}

export function rowsFor(obj: Record<string, unknown>, keys: string[]): Row[] {
  return keys
    .filter((key) => Object.prototype.hasOwnProperty.call(obj, key))
    .map((key) => [key, obj[key]]);
}

export function rowsByPrefix(obj: Record<string, unknown>, prefix: string, preferred: string[]): Row[] {
  const rest = Object.keys(obj)
    .filter((key) => key.startsWith(prefix) && !preferred.includes(key) && key !== "accessories.None")
    .sort();
  return rowsFor(obj, [...preferred, ...rest]);
}

export function pick(obj: Record<string, unknown>, keys: string[]): Row[] {
  return rowsFor(obj, keys);
}
