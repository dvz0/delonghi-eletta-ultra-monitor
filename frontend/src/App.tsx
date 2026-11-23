import { useCallback, useEffect, useState } from "react";
import { useTranslation } from "react-i18next";

import i18n from "./i18n";
import {
  formatValue,
  modeLabel,
  pick,
  rowsByPrefix,
  rowsFor,
  translateAlert,
  ui,
} from "./format";
import type { HistoryEntry, Row, Snapshot } from "./types";
import { Groups, LinkValue, Rows } from "./view";

const CLOCK_SKIP = new Set(["NotEditable.Hour", "NotEditable.Minute", "NotEditable.Second"]);
const STATUS_FROM_SETTINGS = [
  "NotEditable.Alarm",
  "NotEditable.Carafe.MilkContainer",
  "NotEditable.p511CurrentPosition",
  "NotEditable.p511RequestedPosition",
  "NotEditable.Grinder1.AbsPosition",
];
const CAP_KEYS = [
  "MachineModelMain", "MachineModelUI", "FWUIVersion", "FWMainboardVersion", "FWWiFiVersion",
  "DLAWSAgentVersion", "DisplayType", "Grinder", "Hopper", "DrinkClusters",
  "MachineUserProfiles", "SupportedAccessories", "GFXVersion", "UILanguageVersion",
];
const HOURS: [string, string][] = [
  ["Time0_2", "00–02"], ["Time3_5", "03–05"], ["Time6_8", "06–08"], ["Time9_11", "09–11"],
  ["Time12_14", "12–14"], ["Time15_17", "15–17"], ["Time18_20", "18–20"], ["Time21_23", "21–23"],
];
const TABS = ["overview", "status", "counters", "maintenance", "machine"] as const;
type Tab = (typeof TABS)[number];

function machineClock(settings: Record<string, unknown>): string | null {
  const hour = settings["NotEditable.Hour"];
  const minute = settings["NotEditable.Minute"];
  const second = settings["NotEditable.Second"];
  if (![hour, minute, second].every((value) => typeof value === "number")) return null;
  const pad = (value: number) => String(value).padStart(2, "0");
  return `${pad(hour as number)}:${pad(minute as number)}:${pad(second as number)}`;
}

function prefixed(stats: Record<string, unknown>, prefix: string): Row[] {
  return Object.entries(stats)
    .filter(([key]) => key.startsWith(prefix))
    .sort(([a], [b]) => a.localeCompare(b));
}

function extraCounters(stats: Record<string, unknown>): Row[] {
  const exact = new Set(["Day", "Month", "Year", "Profile", "NoTime"]);
  return Object.entries(stats)
    .filter(([key]) => exact.has(key) || /^(ExtraShot|Aroma|Length|BeanAdapt)(\.|$)/.test(key))
    .sort(([a], [b]) => a.localeCompare(b));
}

function setLang(next: "es" | "en") {
  localStorage.setItem("eletta-lang", next);
  void i18n.changeLanguage(next);
}

export default function App() {
  const { i18n: current } = useTranslation();
  const [data, setData] = useState<Snapshot | null>(null);
  const [tab, setTab] = useState<Tab>("overview");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const lang = current.language.startsWith("es") ? "es" : "en";

  const load = useCallback(async (force = false) => {
    setBusy(true);
    try {
      const response = await fetch(force ? "/api/refresh" : "/api/snapshot", { method: force ? "POST" : "GET" });
      const body = (await response.json()) as Snapshot;
      setData(body);
      setError("");
    } catch (err) {
      setError(String(err));
    } finally {
      setBusy(false);
    }
  }, []);

  useEffect(() => {
    document.documentElement.lang = lang;
  }, [lang]);

  useEffect(() => {
    void load();
    const timer = window.setInterval(() => void load(), 60_000);
    return () => window.clearInterval(timer);
  }, [load]);

  const status = data?.status || {};
  const settings = data?.settings || {};
  const stats = data?.statistics || {};
  const dispensing = status.BeverageDispensing;
  const updated = data?.updated_at
    ? `${ui("updated")} ${new Date(data.updated_at * 1000).toLocaleString(lang === "en" ? "en-GB" : "es-ES")}`
    : "";
  const alerts = (data?.alerts || []).map(translateAlert);
  const statsEmpty = !Object.keys(stats).length;
  const statsErr = data?.cloud?.shadow_errors?.BrewingStatisticsTotals;

  const clockRows: Row[] = [];
  const clock = machineClock(settings);
  if (clock) clockRows.push(["machineClock", clock]);
  for (const key of ["NotEditable.TimeSync", "NotEditable.Timezone", "NotEditable.DayOfTheWeek"]) {
    if (Object.prototype.hasOwnProperty.call(settings, key)) clockRows.push([key, settings[key]]);
  }
  const prefs = Object.entries(settings)
    .filter(([key]) => key.startsWith("Editable."))
    .sort(([a], [b]) => a.localeCompare(b));
  const live = new Set(STATUS_FROM_SETTINGS);
  const maintRows = Object.entries(settings).filter(([key]) => (
    key.startsWith("NotEditable.") && !CLOCK_SKIP.has(key) && !live.has(key)
  ));
  const peripherals = rowsByPrefix(status, "peripherals.", [
    "peripherals.TankPresence", "peripherals.WaterTankLow", "peripherals.DripPresence",
    "peripherals.Jug", "peripherals.HotJug", "peripherals.WaterSpout", "peripherals.steam",
  ]);
  if (Object.prototype.hasOwnProperty.call(settings, "NotEditable.Carafe.MilkContainer")) {
    peripherals.push(["NotEditable.Carafe.MilkContainer", settings["NotEditable.Carafe.MilkContainer"]]);
  }
  const alarms = rowsByPrefix(status, "alarms.", [
    "alarms.TankLevel", "alarms.Waste", "alarms.Descale", "alarms.Filter",
    "alarms.GroundFine", "alarms.General", "alarms.NoCoffee", "alarms.Clean",
    "alarms.BrewUnitClean", "alarms.WifiDown",
  ]);
  if (Object.prototype.hasOwnProperty.call(settings, "NotEditable.Alarm")) {
    alarms.push(["NotEditable.Alarm", settings["NotEditable.Alarm"]]);
  }
  const menuRows: Row[] = (data?.visible_recipes || []).map((id) => {
    const count = stats[`recipe.${id}`];
    return [`recipe.${id}`, typeof count === "number" ? count : "—"];
  });
  const machineRows: Row[] = [];
  if (status.LanIpAddress) machineRows.push(["LanIpAddress", status.LanIpAddress]);
  const caps = data?.capabilities || {};
  for (const key of ["MAC", "SKU"]) {
    if (caps[key]) machineRows.push([key, caps[key]]);
  }
  machineRows.push(...pick(caps, CAP_KEYS));
  const meters = [
    [ui("meter_decal"), settings.DecalPerc],
    [ui("meter_filter"), settings.FilterUsagePerc],
    [ui("meter_grounds"), settings.GroundCntPerc],
  ].filter((entry): entry is [string, number] => typeof entry[1] === "number");
  const hourSlots = HOURS.filter(([key]) => Object.prototype.hasOwnProperty.call(stats, key));
  const history: HistoryEntry[] = data?.history ?? [];

  return (
    <div className="page">
      <header>
        <div>
          <p className="brand">Eletta Monitor</p>
          <h1>{data?.model || "Eletta Ultra"}</h1>
          <p className="sub">{error || `${data?.serial_redacted || "?"} · pool ${data?.pool || "?"}`}</p>
        </div>
        <div className="actions">
          <span>{updated}</span>
          <div className="lang" role="group" aria-label={ui("language")}>
            <button type="button" className={lang === "es" ? "on" : ""} aria-pressed={lang === "es"} onClick={() => setLang("es")}>ES</button>
            <button type="button" className={lang === "en" ? "on" : ""} aria-pressed={lang === "en"} onClick={() => setLang("en")}>EN</button>
          </div>
          <button type="button" className="refresh" disabled={busy} onClick={() => void load(true)}>{ui("refresh")}</button>
        </div>
      </header>

      <nav className="tabs">
        {TABS.map((item) => (
          <button key={item} type="button" className={tab === item ? "on" : ""} onClick={() => setTab(item)}>
            {ui(`tab_${item}`)}
          </button>
        ))}
      </nav>

      <section className={tab === "overview" ? "panel on" : "panel"}>
        <section className="summary">
          <Chip name={ui("chip_state")} value={data?.summary?.state ? formatValue(data.summary.state, "Status") : "—"} bad={false} />
          <Chip name="LAN" value={data?.lan?.ok ? "OK" : "KO"} bad={!data?.lan?.ok} />
          <Chip name="Cloud" value={data?.cloud?.ok ? "OK" : "KO"} bad={!data?.cloud?.ok} />
          <Chip name={ui("chip_alerts")} value={String(alerts.length)} bad={alerts.length > 0} />
        </section>
        <section className={alerts.length ? "alerts alerts-on" : "alerts"}>
          <h2>{ui("alerts")}</h2>
          {alerts.length ? <ul>{alerts.map((item) => <li key={item}>{item}</li>)}</ul> : <p className="empty">{ui("noAlerts")}</p>}
        </section>
        <div className="split">
          <article className="card">
            <h2>{ui("connection")}</h2>
            <div className="row"><span className="k">LAN</span><LinkValue ok={Boolean(data?.lan?.ok)} error={data?.lan?.error} /></div>
            <div className="row"><span className="k">Cloud</span><LinkValue ok={Boolean(data?.cloud?.ok)} error={data?.cloud?.error} /></div>
          </article>
          <article className="card">
            <h2>{ui("maintenance")}</h2>
            {meters.length ? meters.map(([name, value]) => {
              const n = Math.max(0, Math.min(100, value));
              const tone = n >= 90 ? "bad" : n >= 70 ? "warn" : "";
              return (
                <div className="meter" key={name}>
                  <div className="top"><span>{name}</span><strong>{n}%</strong></div>
                  <div className={`bar ${tone}`}><i style={{ width: `${n}%` }} /></div>
                </div>
              );
            }) : <p className="empty">{ui("noMaint")}</p>}
          </article>
        </div>
        <article className="card">
          <h2>{ui("history")}</h2>
          {history.length ? (
            <ul className="history">
              {history.map((entry) => {
                const when = new Date(entry.t).toLocaleString(lang === "en" ? "en-GB" : "es-ES");
                const state = entry.state ? formatValue(entry.state, "Status") : "—";
                const mode = modeLabel(entry.mode, entry.dispensing);
                const note = entry.alerts.length ? entry.alerts.map(translateAlert).join(", ") : ui("noAlerts");
                return (
                  <li key={`${entry.t}-${entry.sig}`}>
                    <time>{when}</time>
                    <div>
                      <strong>{state} · {mode}</strong>
                      <span>{note} · LAN {entry.lan ? "OK" : "KO"} · Cloud {entry.cloud ? "OK" : "KO"}</span>
                    </div>
                  </li>
                );
              })}
            </ul>
          ) : <p className="empty">{ui("noHistory")}</p>}
        </article>
      </section>

      <section className={tab === "status" ? "panel on" : "panel"}>
        <article className="card">
          <Groups
            dispensing={dispensing}
            groups={[
              { title: ui("group_machine"), rows: rowsFor(status, ["Status", "CurrMode", "CurrFuncProgress", "BeverageDispensing", "ExitBeverageWithError", "StepDescr"]) },
              { title: ui("group_accessories"), rows: rowsByPrefix(status, "accessories.", ["accessories.Water", "accessories.IDFHot", "accessories.IDFCold", "accessories.SteamWand", "accessories.CleanHot", "accessories.CleanCold"]) },
              { title: ui("group_peripherals"), rows: peripherals },
              { title: ui("group_motion"), rows: rowsFor(settings, ["NotEditable.p511CurrentPosition", "NotEditable.p511RequestedPosition", "NotEditable.Grinder1.AbsPosition"]) },
              { title: ui("group_alarms"), rows: alarms },
            ]}
          />
        </article>
      </section>

      <section className={tab === "counters" ? "panel on" : "panel"}>
        {statsEmpty ? <p className="hint">{statsErr ? `${ui("countersUnavailable")}: ${statsErr}` : ui("noCounters")}</p> : null}
        <div className="split">
          <article className="card"><h2>{ui("totals")}</h2><Rows rows={statsEmpty ? [] : pick(stats, ["Brew", "Stopped", "InError"])} /></article>
          <article className="card"><h2>{ui("byType")}</h2><Rows rows={statsEmpty ? [] : pick(stats, ["cluster.HOT", "cluster.COLD", "cluster.COFFEE", "cluster.MILK", "cluster.HOME", "cluster.MUG HOT", "cluster.MUG COLD"])} /></article>
        </div>
        <article className="card">
          <h2>{ui("timeOfDay")}</h2>
          {hourSlots.length && !statsEmpty ? (
            <div className="hours">
              {hourSlots.map(([key, name]) => (
                <div className="hour" key={key}><span>{name}</span><strong>{String(stats[key])}</strong></div>
              ))}
            </div>
          ) : <p className="empty">{ui("noData")}</p>}
        </article>
        <article className="card">
          <h2>{ui("menu")}</h2>
          <p className="hint">{ui("siblingNote")}</p>
          <div className="cols"><Rows rows={menuRows} /></div>
        </article>
        <article className="card">
          <h2>{ui("topRecipes")}</h2>
          <Rows rows={statsEmpty ? [] : Object.entries(stats).filter(([key]) => key.startsWith("recipe.")).sort((a, b) => Number(b[1]) - Number(a[1]))} />
        </article>
        <div className="split">
          <article className="card"><h2>{ui("customs")}</h2><Rows rows={statsEmpty ? [] : prefixed(stats, "CustomRecipes.")} /></article>
          <article className="card"><h2>{ui("moments")}</h2><Rows rows={statsEmpty ? [] : prefixed(stats, "CoffeeMoments.")} /></article>
        </div>
        <article className="card"><h2>{ui("moreCounters")}</h2><Rows rows={statsEmpty ? [] : extraCounters(stats)} /></article>
      </section>

      <section className={tab === "maintenance" ? "panel on" : "panel"}>
        <article className="card"><h2>{ui("clock")}</h2><Rows rows={clockRows} /></article>
        <article className="card"><h2>{ui("preferences")}</h2><Rows rows={prefs} /></article>
        <article className="card">
          <Groups groups={[
            { title: ui("group_grinder"), rows: maintRows.filter(([key]) => key.includes(".Grinder1.")) },
            { title: ui("group_carafe"), rows: maintRows.filter(([key]) => key.includes(".Carafe.")) },
            { title: ui("group_factory"), rows: maintRows.filter(([key]) => key.includes(".Factory0.")) },
            { title: ui("group_counts"), rows: maintRows.filter(([key]) => !key.includes(".Grinder1.") && !key.includes(".Carafe.") && !key.includes(".Factory0.")) },
          ]} />
        </article>
      </section>

      <section className={tab === "machine" ? "panel on" : "panel"}>
        <article className="card"><div className="cols"><Rows rows={machineRows} /></div></article>
      </section>
    </div>
  );
}

function Chip({ name, value, bad }: { name: string; value: string; bad: boolean }) {
  return (
    <div className={bad ? "chip chip-bad" : "chip chip-ok"}>
      <span>{name}</span>
      <strong>{value}</strong>
    </div>
  );
}
