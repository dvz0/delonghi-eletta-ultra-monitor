import { useTranslation } from "react-i18next";

import { formatValue, infoTip, label, ui } from "./format";
import type { Row } from "./types";

export function FieldLabel({ field }: { field: string }) {
  useTranslation();
  const tip = infoTip(field);
  return (
    <span className="k">
      {label(field)}
      {tip ? (
        <button type="button" className="info" aria-label={tip}>
          <span aria-hidden="true">i</span>
          <span className="tip" role="tooltip">{tip}</span>
        </button>
      ) : null}
    </span>
  );
}

export function Value({ field, value, dispensing }: { field: string; value: unknown; dispensing?: unknown }) {
  useTranslation();
  if (typeof value === "boolean") {
    const alarm = field.startsWith("alarms.") || field.includes("WaterTankLow") || field.endsWith(".Waste");
    const bad = alarm && value;
    const cls = bad ? "pill bad" : value ? "pill yes" : "pill no";
    return (
      <span className="v">
        <span className={cls}>{value ? ui("yes") : ui("no")}</span>
      </span>
    );
  }
  const text = formatValue(value, field, dispensing);
  return <span className={text.length > 28 ? "v wrap" : "v"}>{text}</span>;
}

export function Rows({ rows, dispensing }: { rows: Row[]; dispensing?: unknown }) {
  useTranslation();
  if (!rows.length) return <p className="empty">{ui("noData")}</p>;
  return (
    <>
      {rows.map(([field, value]) => (
        <div className="row" key={field}>
          <FieldLabel field={field} />
          <Value field={field} value={value} dispensing={dispensing} />
        </div>
      ))}
    </>
  );
}

export function Groups({ groups, dispensing }: { groups: { title: string; rows: Row[] }[]; dispensing?: unknown }) {
  useTranslation();
  const visible = groups.filter((group) => group.rows.length);
  if (!visible.length) return <p className="empty">{ui("noData")}</p>;
  return (
    <>
      {visible.map((group) => (
        <div key={group.title}>
          <p className="group-title">{group.title}</p>
          <Rows rows={group.rows} dispensing={dispensing} />
        </div>
      ))}
    </>
  );
}

export function LinkValue({ ok, error }: { ok: boolean; error?: string | null }) {
  if (ok) {
    return (
      <span className="v">
        <span className="pill yes">OK</span>
      </span>
    );
  }
  const reason = String(error || "").trim();
  const text = !reason || reason === "KO" ? "KO" : `KO · ${reason}`;
  return (
    <span className="v">
      <span className="pill bad">{text}</span>
    </span>
  );
}
