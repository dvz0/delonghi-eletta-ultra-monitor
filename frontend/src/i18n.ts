import i18n from "i18next";
import { initReactI18next } from "react-i18next";

import esAlerts from "./locales/es/alerts.json";
import esInfo from "./locales/es/info.json";
import esLabels from "./locales/es/labels.json";
import esMode from "./locales/es/mode.json";
import esRecipes from "./locales/es/recipes.json";
import esStatus from "./locales/es/status.json";
import esUi from "./locales/es/ui.json";
import enAlerts from "./locales/en/alerts.json";
import enInfo from "./locales/en/info.json";
import enLabels from "./locales/en/labels.json";
import enMode from "./locales/en/mode.json";
import enRecipes from "./locales/en/recipes.json";
import enStatus from "./locales/en/status.json";
import enUi from "./locales/en/ui.json";

const stored = localStorage.getItem("eletta-lang");

void i18n.use(initReactI18next).init({
  lng: stored === "es" ? "es" : "en",
  fallbackLng: "en",
  keySeparator: false,
  nsSeparator: false,
  interpolation: { escapeValue: false },
  resources: {
    es: {
      ui: esUi,
      labels: esLabels,
      info: esInfo,
      status: esStatus,
      mode: esMode,
      alerts: esAlerts,
      recipes: esRecipes,
    },
    en: {
      ui: enUi,
      labels: enLabels,
      info: enInfo,
      status: enStatus,
      mode: enMode,
      alerts: enAlerts,
      recipes: enRecipes,
    },
  },
});

export default i18n;
