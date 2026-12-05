/* The notification switches are the `<label><input type="checkbox"/><span/></label>`
 * pattern: the label is the click target and the visible text sits in the row
 * beside it, so the label itself carries no text. Each input names itself with
 * aria-label instead (§68.8) — which is what the rule is really asking for. */
/* eslint-disable jsx-a11y/label-has-associated-control */
import React, { useEffect, useMemo, useState } from "react";
import { useNavigate } from "react-router-dom";
import { useTranslation } from "react-i18next";
import {
  Settings as SettingsIcon,
  Sliders,
  Key,
  CalendarDays,
  User,
  Sparkles,
  Check,
  LogOut,
  Mail,
  ShieldOff,
  Trash2,
  Bell,
  Activity,
  AlertTriangle,
  Rss,
  Copy,
  Terminal,
  Plus,
  MapPin,
} from "lucide-react";
import { PageHeader } from "../components/PageHeader";
import { useSettings } from "../contexts/SettingsContext";
import { useAuth } from "../contexts/AuthContext";
import { useProfile } from "../contexts/ProfileContext";
import { useCurrentLocation } from "../contexts/LocationContext";
import LocationSearch from "../components/LocationSearch";
import ApiProfileScope from "../components/ApiProfileScope";
import { authService, astrologyService, notificationsService, setTokens } from "../services/api";
import { enablePush, disablePush, pushSupported, pushUnavailableReason } from "../utils/push";
import { formatDate } from "../utils/format";
import { AYANAMSAS } from "../constants/jyotish";
import { LANGUAGES } from "../i18n";
import { SITE_TITLE } from "../config/branding";
import { SIGN_LABEL_MODES } from "../config/signLabel";
import { STARTUP_PROFILE_MODES } from "../config/startupProfile";
import { DENSITIES } from "../config/density";
import { zoneLabel } from "../config/currentLocation";
import { Tabs, useTabs } from "../components/Tabs";
import "../styles/Settings.css";
import { useChecklist } from "../hooks/useChecklist";

const KEYED_PROVIDERS = ["gemini", "openai", "openai-compatible", "openrouter"];
// The tabs, in order. One list: `?tab=` validates against it and the tab bar is
// built from it, so the two can't drift. Every label is `settings.tabs.<key>`,
// which is what lets the row be derived rather than repeated.
const TAB_ICONS = {
  general: <SettingsIcon size={16} />,
  location: <MapPin size={16} />,
  ai: <Sliders size={16} />,
  apiKeys: <Key size={16} />,
  apiAccess: <Terminal size={16} />,
  almanac: <CalendarDays size={16} />,
  notifications: <Bell size={16} />,
  calendar: <Rss size={16} />,
  system: <Activity size={16} />,
  account: <User size={16} />,
};
const TAB_KEYS = Object.keys(TAB_ICONS);
// The output budget, not the context window: how many tokens the model may
// *generate* per answer, out of the total it can hold. The ceiling matches the
// backend's own clamp in `deps._resolve_cfg` (256..32768) — it used to stop at
// 8192, four times short of what the API already accepted.
const MT_MIN = 512;
const MT_MAX = 32768;
const MT_STEP = 256;

export const SettingsPage = () => {
  const checklist = useChecklist();
  const { t, i18n } = useTranslation();
  const navigate = useNavigate();
  const { settings, updateSetting } = useSettings();
  const { user, logout, reloadUser } = useAuth();
  const { profiles, loadProfiles } = useProfile();
  const { location, saveLocation, clearLocation } = useCurrentLocation();

  // Google-only accounts have no password yet; offer "Set" instead of "Change".
  // Undefined (older profile payloads) defaults to true so nothing regresses.
  const hasPassword = user?.has_password !== false;

  // `?tab=` lets other pages deep-link a specific tab (the location prompt sends
  // people straight to Location). Unknown values fall back to General. Now
  // two-way: picking a tab updates the URL, so Back and refresh both behave.
  const TABS = useMemo(
    () => TAB_KEYS.map((key) => ({ key, label: t(`settings.tabs.${key}`), icon: TAB_ICONS[key] })),
    [t]
  );
  const { tabs: visibleTabs, active: tab, setActive: setTab } = useTabs(TABS);
  const [savedFlash, setSavedFlash] = useState("");

  // iCal feed (§5.10): resolve a signed subscribe URL for a chosen profile.
  const [calProfileId, setCalProfileId] = useState("");
  const [calUrl, setCalUrl] = useState("");
  const [calBusy, setCalBusy] = useState(false);
  const [calCopied, setCalCopied] = useState(false);
  const [calError, setCalError] = useState("");

  useEffect(() => {
    if (tab !== "calendar" || !profiles?.length) return;
    const pid = calProfileId || profiles[0]?._id;
    if (!pid) return;
    if (calProfileId !== pid) setCalProfileId(pid);
    let cancelled = false;
    setCalBusy(true);
    setCalError("");
    setCalUrl("");
    astrologyService
      .getCalendarToken(pid)
      .then((res) => {
        if (cancelled) return;
        const origin = window.location.origin;
        setCalUrl(origin + res.data.path);
      })
      .catch((err) => {
        if (!cancelled) setCalError(err.response?.data?.detail || t("settings.calendar.error"));
      })
      .finally(() => !cancelled && setCalBusy(false));
    return () => {
      cancelled = true;
    };
  }, [tab, calProfileId, profiles, t]);

  const copyCalUrl = async () => {
    try {
      await navigator.clipboard.writeText(calUrl);
      setCalCopied(true);
      setTimeout(() => setCalCopied(false), 1800);
    } catch {
      /* clipboard unavailable — user can select manually */
    }
  };

  // Daily periods-to-avoid feed (§86): one per user, not per chart — Rahu Kalam
  // and friends divide the reader's own sunrise→sunset, so it is timed at the
  // stored current location (the Location tab), never a birth place.
  const [periodsUrl, setPeriodsUrl] = useState("");
  const [periodsCopied, setPeriodsCopied] = useState(false);
  useEffect(() => {
    if (tab !== "calendar" || periodsUrl) return;
    let cancelled = false;
    astrologyService
      .getPeriodsCalendarToken()
      .then((res) => !cancelled && setPeriodsUrl(window.location.origin + res.data.path))
      .catch(() => {});
    return () => {
      cancelled = true;
    };
  }, [tab, periodsUrl]);

  const copyPeriodsUrl = async () => {
    try {
      await navigator.clipboard.writeText(periodsUrl);
      setPeriodsCopied(true);
      setTimeout(() => setPeriodsCopied(false), 1800);
    } catch {
      /* clipboard unavailable — user can select manually */
    }
  };

  // API access — public-API / MCP tokens (§2.3)
  const [apiTokens, setApiTokens] = useState([]);
  const [apiTokLabel, setApiTokLabel] = useState("");
  const [apiTokBusy, setApiTokBusy] = useState(false);
  const [apiTokError, setApiTokError] = useState("");
  const [newApiToken, setNewApiToken] = useState(""); // shown once, after create
  // Which profiles a token (and its MCP client) may see. null = all profiles,
  // including ones added later — the default.
  const [apiTokScope, setApiTokScope] = useState(null);
  const [apiScopeEdit, setApiScopeEdit] = useState(null); // { id, scope } while editing
  const [apiCopiedKey, setApiCopiedKey] = useState(""); // which Copy button just fired

  // Load the user's API tokens when the API-access tab opens.
  useEffect(() => {
    if (tab !== "apiAccess") return;
    let cancelled = false;
    setApiTokError("");
    authService
      .listApiTokens()
      .then((res) => !cancelled && setApiTokens(res.data.tokens || []))
      .catch(
        (err) =>
          !cancelled &&
          setApiTokError(err.response?.data?.detail || t("settings.apiAccess.loadError"))
      );
    return () => {
      cancelled = true;
    };
  }, [tab, t]);

  const createApiToken = async () => {
    setApiTokBusy(true);
    setApiTokError("");
    setNewApiToken("");
    try {
      const res = await authService.createApiToken(apiTokLabel.trim(), apiTokScope);
      setNewApiToken(res.data.token);
      setApiTokLabel("");
      setApiTokScope(null);
      const list = await authService.listApiTokens();
      setApiTokens(list.data.tokens || []);
    } catch (err) {
      setApiTokError(err.response?.data?.detail || t("settings.apiAccess.createError"));
    } finally {
      setApiTokBusy(false);
    }
  };

  const saveApiTokenScope = async () => {
    if (!apiScopeEdit) return;
    setApiTokError("");
    try {
      const res = await authService.setApiTokenProfiles(apiScopeEdit.id, apiScopeEdit.scope);
      const scope = res.data.profile_ids ?? null;
      setApiTokens((prev) =>
        prev.map((tk) => (tk.id === apiScopeEdit.id ? { ...tk, profile_ids: scope } : tk))
      );
      setApiScopeEdit(null);
    } catch (err) {
      setApiTokError(err.response?.data?.detail || t("settings.apiAccess.scopeError"));
    }
  };

  const apiScopeSummary = (ids) => {
    if (ids == null) return t("settings.apiAccess.scopeSummaryAll");
    const names = (profiles || [])
      .filter((p) => ids.includes(p._id))
      .map((p) => p.profile_name || p.birth_details?.name);
    return names.length
      ? t("settings.apiAccess.scopeSummarySome", { names: names.join(", ") })
      : t("settings.apiAccess.scopeSummaryNone");
  };

  const revokeApiToken = async (id) => {
    setApiTokError("");
    try {
      await authService.revokeApiToken(id);
      setApiTokens((prev) => prev.filter((tk) => tk.id !== id));
    } catch (err) {
      setApiTokError(err.response?.data?.detail || t("settings.apiAccess.revokeError"));
    }
  };

  const copyApiText = async (key, text) => {
    try {
      await navigator.clipboard.writeText(text);
      setApiCopiedKey(key);
      setTimeout(() => setApiCopiedKey((k) => (k === key ? "" : k)), 1800);
    } catch {
      /* clipboard unavailable — user can select manually */
    }
  };

  // A read-only value with a Copy button (the connect guide's address, token, …).
  const apiCopyRow = (key, value, { multiline = false } = {}) => (
    <div className="settings-cal-url">
      {multiline ? (
        <textarea
          readOnly
          rows={value
            .split("\n")
            .reduce((n, line) => n + Math.max(1, Math.ceil(line.length / 48)), 0)}
          value={value}
          onFocus={(e) => e.target.select()}
        />
      ) : (
        <input type="text" readOnly value={value} onFocus={(e) => e.target.select()} />
      )}
      <button
        type="button"
        className="ui-btn ui-btn--ghost"
        onClick={() => copyApiText(key, value)}
      >
        {apiCopiedKey === key ? <Check size={16} /> : <Copy size={16} />}
        {apiCopiedKey === key ? t("settings.apiAccess.copied") : t("settings.apiAccess.copy")}
      </button>
    </div>
  );

  // Notifications (daily digest + push)
  const [notif, setNotif] = useState(null); // prefs
  const [notifMeta, setNotifMeta] = useState({
    push_available: false,
    email_available: false,
    vapid_public_key: "",
  });
  const [notifMsg, setNotifMsg] = useState({ type: "", text: "" });

  // Providers for the AI model picker
  const [providers, setProviders] = useState([]);

  // API keys status
  const [keyStatus, setKeyStatus] = useState({});
  const [keyInputs, setKeyInputs] = useState({});

  // System health / diagnostics
  const [health, setHealth] = useState(null);
  const [healthErr, setHealthErr] = useState(false);
  const [healthLoading, setHealthLoading] = useState(false);

  // Account
  const [pw, setPw] = useState({ current: "", next: "", confirm: "" });
  const [pwMsg, setPwMsg] = useState({ type: "", text: "" });
  const [emailInput, setEmailInput] = useState("");
  const [emailMsg, setEmailMsg] = useState({ type: "", text: "" });
  const [nameInput, setNameInput] = useState("");
  const [nameMsg, setNameMsg] = useState({ type: "", text: "" });
  const [acctMsg, setAcctMsg] = useState({ type: "", text: "" });
  const [delConfirm, setDelConfirm] = useState({ open: false, password: "" });
  const [busy, setBusy] = useState("");
  const [locMsg, setLocMsg] = useState(null);

  const flash = (text) => {
    setSavedFlash(text || t("settings.saved"));
    setTimeout(() => setSavedFlash(""), 1500);
  };

  const set = (key, value) => {
    updateSetting(key, value);
    flash();
  };

  // The picker hands us a float offset; we drop it and let the server derive the
  // IANA zone from the coordinates. An offset can't carry DST — see timezones.py.
  const saveHere = async ({ place, latitude, longitude }) => {
    setBusy("location");
    setLocMsg(null);
    try {
      const saved = await saveLocation({ place, latitude, longitude });
      setLocMsg({
        type: "ok",
        text: t("settings.location.saved", {
          zone: zoneLabel(saved?.timezone, saved?.utc_offset, i18n.language),
        }),
      });
      flash();
    } catch (err) {
      setLocMsg({
        type: "error",
        text: err.response?.data?.detail || t("settings.location.error"),
      });
    } finally {
      setBusy("");
    }
  };

  const clearHere = async () => {
    setBusy("location");
    setLocMsg(null);
    try {
      await clearLocation();
      flash();
    } catch (err) {
      setLocMsg({
        type: "error",
        text: err.response?.data?.detail || t("settings.location.error"),
      });
    } finally {
      setBusy("");
    }
  };

  // Availability depends on the stored API keys, so this is re-run after a key
  // is saved or removed — not just on mount. Without that, adding a key left the
  // AI tab showing the provider as unavailable until a full page reload.
  const loadProviders = () =>
    astrologyService
      .getLlmProviders()
      .then((resp) => setProviders(resp.data?.providers || []))
      .catch(() => setProviders([]));
  useEffect(() => {
    loadProviders();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const loadKeys = () => {
    astrologyService
      .getApiKeys()
      .then((resp) => setKeyStatus(resp.data?.keys || {}))
      .catch(() => setKeyStatus({}));
  };
  useEffect(loadKeys, []);

  const loadHealth = () => {
    setHealthLoading(true);
    setHealthErr(false);
    astrologyService
      .getHealth()
      .then((resp) => setHealth(resp.data || null))
      .catch(() => {
        setHealth(null);
        setHealthErr(true);
      })
      .finally(() => setHealthLoading(false));
  };
  useEffect(loadHealth, []);

  // Load notification prefs + profiles once.
  useEffect(() => {
    notificationsService
      .getPrefs()
      .then((r) => {
        setNotif(r.data?.prefs || null);
        if (r.data?.prefs?.daily_digest) checklist.mark("digest"); // §76.4 — already on
        setNotifMeta({
          push_available: !!r.data?.push_available,
          email_available: !!r.data?.email_available,
          // The event kinds come from the backend registry, so a kind added to
          // the compute cannot leave a dead checkbox (or a missing one) here.
          event_kinds: r.data?.event_kinds || [],
          vapid_public_key: r.data?.vapid_public_key || "",
        });
      })
      .catch(() => setNotif(null));
    loadProfiles();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const saveNotif = async (patch) => {
    if (patch.daily_digest) checklist.mark("digest"); // §76.4
    const next = { ...(notif || {}), ...patch };
    setNotif(next);
    try {
      const r = await notificationsService.setPrefs(patch);
      setNotif(r.data?.prefs || next);
      flash();
    } catch {
      setNotifMsg({ type: "error", text: t("settings.notifications.saveError") });
    }
  };

  const togglePush = async (on) => {
    setNotifMsg({ type: "", text: "" });
    if (on) {
      const res = await enablePush(notifMeta.vapid_public_key);
      if (!res.ok) {
        setNotifMsg({
          type: "error",
          text: t(
            `settings.notifications.pushError.${res.reason}`,
            t("settings.notifications.pushError.error")
          ),
        });
        return;
      }
      await saveNotif({ push: true });
    } else {
      await disablePush();
      await saveNotif({ push: false });
    }
  };

  const sendTestDigest = async (cadence = "daily") => {
    setNotifMsg({ type: "", text: "" });
    try {
      const r = await notificationsService.sendDigestNow(cadence);
      const s = r.data?.sent || {};
      setNotifMsg({
        type: "ok",
        text: t("settings.notifications.testSent", {
          email: s.email ? "✓" : "✗",
          push: s.push || 0,
        }),
      });
    } catch (err) {
      setNotifMsg({
        type: "error",
        text: err.response?.data?.detail || t("settings.notifications.testError"),
      });
    }
  };

  const activeProvider = providers.find((p) => p.type === settings.aiProviderType) || null;
  // Memoised so the repair effect below runs on a real catalogue change, not on
  // every render of this page.
  const models = useMemo(() => activeProvider?.models || [], [activeProvider]);

  // Repair a model id the active provider doesn't offer. The picker would show
  // it as an unmatched (blank-looking) selection while every AI call kept
  // sending it, so the user sees no problem and gets "model not found" from a
  // provider that never had it. Only acts on a non-empty catalogue — an empty
  // list means we couldn't read it, not that the model is gone.
  useEffect(() => {
    if (!settings.aiModel || !models.length) return;
    if (!models.includes(settings.aiModel)) updateSetting("aiModel", "");
  }, [models, settings.aiModel, updateSetting]);
  const isLocalProvider =
    settings.aiProviderType === "ollama" || settings.aiProviderType === "openai-compatible";

  const saveKey = async (provider) => {
    const val = (keyInputs[provider] || "").trim();
    if (!val) return;
    try {
      await astrologyService.setApiKey(provider, val);
      setKeyInputs((p) => ({ ...p, [provider]: "" }));
      loadKeys();
      loadProviders();
      flash();
    } catch {
      flash(t("settings.apiKeys.saveError"));
    }
  };

  const removeKey = async (provider) => {
    try {
      await astrologyService.deleteApiKey(provider);
      loadKeys();
      loadProviders();
      flash();
    } catch {
      /* ignore */
    }
  };

  const submitPassword = async (e) => {
    e.preventDefault();
    setPwMsg({ type: "", text: "" });
    if (pw.next !== pw.confirm) {
      setPwMsg({ type: "error", text: t("settings.account.mismatch") });
      return;
    }
    if ((pw.next || "").length < 6) {
      setPwMsg({ type: "error", text: t("settings.account.tooShort") });
      return;
    }
    try {
      // A Google-only account has no password yet; send an empty current password.
      await authService.changePassword(hasPassword ? pw.current : "", pw.next);
      setPw({ current: "", next: "", confirm: "" });
      await reloadUser();
      setPwMsg({
        type: "ok",
        text: t(hasPassword ? "settings.account.changed" : "settings.account.passwordSet"),
      });
    } catch (err) {
      const detail = err?.response?.data?.detail || t("settings.account.changeError");
      setPwMsg({
        type: "error",
        text: typeof detail === "string" ? detail : t("settings.account.changeError"),
      });
    }
  };

  useEffect(() => {
    if (user?.email) setEmailInput(user.email);
  }, [user?.email]);

  useEffect(() => {
    setNameInput(user?.name || "");
  }, [user?.name]);

  const submitName = async (e) => {
    e.preventDefault();
    setNameMsg({ type: "", text: "" });
    const next = (nameInput || "").trim();
    if (!next || next === (user?.name || "")) return;
    setBusy("name");
    try {
      await authService.updateName(next);
      await reloadUser();
      setNameMsg({ type: "ok", text: t("settings.account.nameUpdated") });
    } catch (err) {
      const detail = err?.response?.data?.detail;
      setNameMsg({
        type: "error",
        text: typeof detail === "string" ? detail : t("settings.account.nameError"),
      });
    } finally {
      setBusy("");
    }
  };

  const submitEmail = async (e) => {
    e.preventDefault();
    setEmailMsg({ type: "", text: "" });
    const next = (emailInput || "").trim();
    if (!next || next === user?.email) return;
    setBusy("email");
    try {
      await authService.updateEmail(next);
      await reloadUser();
      setEmailMsg({ type: "ok", text: t("settings.account.emailUpdated") });
    } catch (err) {
      const detail = err?.response?.data?.detail;
      setEmailMsg({
        type: "error",
        text: typeof detail === "string" ? detail : t("settings.account.emailError"),
      });
    } finally {
      setBusy("");
    }
  };

  const handleLogoutOthers = async () => {
    setAcctMsg({ type: "", text: "" });
    setBusy("logoutOthers");
    try {
      const resp = await authService.logoutOtherDevices();
      // The current session's refresh token was revoked too — store the fresh
      // pair the endpoint hands back so this device stays signed in.
      setTokens(resp.data);
      setAcctMsg({ type: "ok", text: t("settings.account.loggedOutOthers") });
    } catch {
      setAcctMsg({ type: "error", text: t("settings.account.logoutOthersError") });
    } finally {
      setBusy("");
    }
  };

  const handleDeleteAccount = async (e) => {
    e.preventDefault();
    setAcctMsg({ type: "", text: "" });
    setBusy("delete");
    try {
      await authService.deleteAccount(delConfirm.password);
      // Account (and its refresh tokens) are gone — clear the local session.
      await logout();
      navigate("/login");
    } catch (err) {
      const detail = err?.response?.data?.detail;
      setAcctMsg({
        type: "error",
        text: typeof detail === "string" ? detail : t("settings.account.deleteError"),
      });
      setBusy("");
    }
  };

  // Health-check items surfaced in the System tab. `ok` maps to a green/grey pill.
  const healthChecks = health
    ? [
        { key: "server", label: t("settings.system.server"), ok: health.status === "healthy" },
        {
          key: "pyjhora",
          label: t("settings.system.pyjhora"),
          ok: !!health.engine_available,
          // Show which engine build this deployment is on. An engine upgrade
          // moves real numbers (dasha boundaries most of all), so when a chart
          // disagrees with Jagannatha Hora this is the first thing to check.
          value: health.engine_version || "",
        },
        {
          key: "localAi",
          label: t("settings.system.localAi"),
          ok: !!health.local_ai?.available && !health.local_ai?.busy,
          optional: true,
          // Reachable but out of capacity is its own state: the model host is up
          // and nothing is misconfigured, another workload simply has the GPU.
          // Showing that as "down" would send the owner debugging a non-problem.
          busy: !!health.local_ai?.busy,
          hint: health.local_ai?.busy
            ? t("settings.system.localAiBusyHint", {
                seconds: health.local_ai?.retry_after ?? 0,
              })
            : "",
          // Show the actual configured local model + endpoint (from OLLAMA_URL /
          // OLLAMA_DEFAULT_MODEL) so the value is visible even when unreachable.
          value: health.local_ai?.model
            ? `${health.local_ai.model}${health.local_ai.base_url ? ` · ${health.local_ai.base_url}` : ""}`
            : "",
        },
        {
          key: "mapPicker",
          label: t("settings.system.mapPicker"),
          ok: !!health.map_picker_enabled,
          optional: true,
        },
      ]
    : [];

  const mtOn = Number(settings.aiMaxTokens) > 0;

  return (
    <div className="dashboard-container">
      <PageHeader
        showProfile={false}
        icon={<SettingsIcon size={22} />}
        title={t("settings.title")}
        subtitle={t("settings.subtitle")}
        accent="indigo"
      />
      <main id="page-content" className="page-main">
        <div className="dashboard-content">
          {savedFlash && (
            <div className="settings-flash">
              <Check size={14} /> {savedFlash}
            </div>
          )}

          <Tabs tabs={visibleTabs} active={tab} onChange={setTab} ariaLabel={t("settings.title")} />

          {/* GENERAL */}
          {tab === "general" && (
            <div className="ui-card settings-panel">
              <div className="settings-row">
                <label className="settings-label">{t("uiMode.label")}</label>
                <div className="settings-segment">
                  {[
                    { v: "simple", l: t("uiMode.essentials") },
                    { v: "advanced", l: t("uiMode.everything") },
                  ].map((o) => (
                    <button
                      key={o.v}
                      className={`settings-seg-btn${settings.uiMode === o.v ? " is-active" : ""}`}
                      onClick={() => set("uiMode", o.v)}
                    >
                      {o.l}
                    </button>
                  ))}
                </div>
              </div>
              <p className="settings-hint">
                {t(settings.uiMode === "simple" ? "uiMode.hintSimple" : "uiMode.hintAdvanced")}
              </p>

              <div className="settings-row">
                <label className="settings-label">{t("settings.general.theme")}</label>
                <div className="settings-segment">
                  {[
                    { v: "light", l: t("settings.theme_light") },
                    { v: "dark", l: t("settings.theme_dark") },
                    { v: "system", l: t("settings.theme_system") },
                  ].map((o) => (
                    <button
                      key={o.v}
                      className={`settings-seg-btn${settings.theme === o.v ? " is-active" : ""}`}
                      onClick={() => set("theme", o.v)}
                    >
                      {o.l}
                    </button>
                  ))}
                </div>
              </div>
              <p className="settings-hint">{t("settings.general.themeHint")}</p>

              <div className="settings-row">
                <label className="settings-label">{t("settings.general.density")}</label>
                <div className="settings-segment">
                  {DENSITIES.map((v) => (
                    <button
                      key={v}
                      type="button"
                      className={`settings-seg-btn${settings.density === v ? " is-active" : ""}`}
                      onClick={() => set("density", v)}
                    >
                      {t(`settings.general.densityOpt.${v}`)}
                    </button>
                  ))}
                </div>
              </div>
              <p className="settings-hint">{t("settings.general.densityHint")}</p>

              <div className="settings-row">
                <label className="settings-label">{t("settings.general.startupProfile")}</label>
                <div className="settings-segment">
                  {STARTUP_PROFILE_MODES.map((v) => (
                    <button
                      key={v}
                      type="button"
                      className={`settings-seg-btn${settings.startupProfile === v ? " is-active" : ""}`}
                      onClick={() => set("startupProfile", v)}
                    >
                      {t(`settings.general.startupProfileOpt.${v}`)}
                    </button>
                  ))}
                </div>
              </div>
              <p className="settings-hint">{t("settings.general.startupProfileHint")}</p>

              {/* Newcomer page hints (§76.5): auto = new accounts only. Turning
                  them back on also brings back the ones already dismissed. */}
              <div className="settings-row">
                <label className="settings-label">{t("settings.general.pageHints")}</label>
                <div className="settings-segment">
                  {["auto", "on", "off"].map((v) => (
                    <button
                      key={v}
                      type="button"
                      className={`settings-seg-btn${settings.pageHints === v ? " is-active" : ""}`}
                      onClick={() => {
                        set("pageHints", v);
                        if (v === "on") set("hintsSeen", "");
                      }}
                    >
                      {t(`settings.general.pageHintsOpt.${v}`)}
                    </button>
                  ))}
                </div>
              </div>
              <p className="settings-hint">{t("settings.general.pageHintsHint")}</p>

              <div className="settings-row">
                <label className="settings-label">{t("settings.general.language")}</label>
                <select
                  className="form-select"
                  value={settings.language}
                  onChange={(e) => set("language", e.target.value)}
                >
                  {LANGUAGES.map((l) => (
                    <option key={l.code} value={l.code}>
                      {l.native}
                    </option>
                  ))}
                </select>
              </div>
              {/* Sanskrit is hand-authored and has not been checked by a Sanskrit
                reader, and anything the engine translates falls back to Hindi.
                Say so rather than presenting it with the same confidence as the
                reviewed languages (owner decision, 2026-07-19). */}
              {settings.language === "sa" && (
                <p className="settings-hint">{t("settings.general.sanskritUnreviewed")}</p>
              )}

              <div className="settings-row">
                <label className="settings-label">{t("settings.general.chartStyle")}</label>
                <div className="settings-segment">
                  {[
                    { v: "north", l: t("settings.general.north") },
                    { v: "south", l: t("settings.general.south") },
                  ].map((o) => (
                    <button
                      key={o.v}
                      type="button"
                      className={`settings-seg-btn${settings.chartStyle === o.v ? " is-active" : ""}`}
                      onClick={() => set("chartStyle", o.v)}
                    >
                      {o.l}
                    </button>
                  ))}
                </div>
              </div>

              <div className="settings-row">
                <label className="settings-label">{t("settings.general.signLabel")}</label>
                <div className="settings-segment">
                  {SIGN_LABEL_MODES.map((v) => (
                    <button
                      key={v}
                      type="button"
                      className={`settings-seg-btn${settings.signLabel === v ? " is-active" : ""}`}
                      onClick={() => set("signLabel", v)}
                    >
                      {t(`settings.general.signLabelOpt.${v}`)}
                    </button>
                  ))}
                </div>
              </div>
              {/* The hint is a sibling of the row, not a third child: .settings-row
                is a two-child flex, so a hint inside it lands BESIDE the control
                and squeezes it. */}
              <p className="settings-hint">{t("settings.general.signLabelHint")}</p>

              <div className="settings-row">
                <label className="settings-label">{t("settings.general.ayanamsa")}</label>
                <select
                  className="form-select"
                  value={settings.ayanamsa}
                  onChange={(e) => set("ayanamsa", e.target.value)}
                >
                  {AYANAMSAS.map((a) => (
                    <option key={a.value} value={a.value}>
                      {a.label}
                    </option>
                  ))}
                </select>
              </div>

              {/* Default pravesha ladder for the period readings. Individual pages
                (Monthly, Varshaphal) can override it locally. */}
              <div className="settings-row settings-row--stack">
                <label className="settings-label">{t("settings.general.praveshaBasis")}</label>
                <div className="settings-segment">
                  {[
                    { v: "solar", l: t("settings.general.basisSolar") },
                    { v: "lunar", l: t("settings.general.basisLunar") },
                  ].map((o) => (
                    <button
                      key={o.v}
                      type="button"
                      className={`settings-seg-btn${settings.praveshaBasis === o.v ? " is-active" : ""}`}
                      onClick={() => set("praveshaBasis", o.v)}
                    >
                      {o.l}
                    </button>
                  ))}
                </div>
                <p className="settings-hint">{t("settings.general.praveshaBasisHint")}</p>
              </div>
            </div>
          )}

          {/* AI */}
          {tab === "ai" && (
            <div className="ui-card settings-panel">
              <div className="settings-row">
                <label className="settings-label">{t("settings.ai.provider")}</label>
                <select
                  className="form-select"
                  value={settings.aiProviderType}
                  onChange={(e) => set("aiProviderType", e.target.value)}
                >
                  {(providers.length
                    ? providers
                    : [{ type: settings.aiProviderType, label: settings.aiProviderType }]
                  ).map((p) => (
                    <option key={p.type} value={p.type}>
                      {p.label || p.type}
                      {p.available === false ? ` — ${t("settings.ai.unavailable")}` : ""}
                    </option>
                  ))}
                </select>
              </div>
              {activeProvider && activeProvider.available === false && activeProvider.reason && (
                <p className="settings-hint settings-hint--warn">{activeProvider.reason}</p>
              )}

              <div className="settings-row">
                <label className="settings-label">{t("settings.ai.model")}</label>
                {models.length ? (
                  <select
                    className="form-select"
                    value={settings.aiModel}
                    onChange={(e) => set("aiModel", e.target.value)}
                  >
                    <option value="">
                      {activeProvider?.default_model || t("settings.ai.defaultModel")}
                    </option>
                    {models.map((m) => (
                      <option key={m} value={m}>
                        {m}
                      </option>
                    ))}
                  </select>
                ) : (
                  <input
                    className="control-input"
                    type="text"
                    value={settings.aiModel}
                    placeholder={activeProvider?.default_model || t("settings.ai.modelPlaceholder")}
                    onChange={(e) => set("aiModel", e.target.value)}
                  />
                )}
              </div>
              {/* When left blank the server falls back to its configured default
                (OLLAMA_DEFAULT_MODEL), so surface it rather than making the user
                retype it — this survives redeploys since it lives server-side. */}
              {!settings.aiModel && activeProvider?.default_model && (
                <p className="settings-hint">
                  {t("settings.ai.serverDefault", { model: activeProvider.default_model })}
                </p>
              )}

              {isLocalProvider && (
                <div className="settings-row">
                  <label className="settings-label">{t("settings.ai.endpoint")}</label>
                  <input
                    className="control-input"
                    type="text"
                    value={settings.aiBaseUrl}
                    placeholder="http://localhost:11434"
                    onChange={(e) => set("aiBaseUrl", e.target.value)}
                  />
                </div>
              )}

              <div className="settings-row">
                <label className="settings-label">{t("settings.ai.answerMode")}</label>
                <div className="settings-segment">
                  {[
                    { v: "pass_all", l: t("settings.ai.modeFull") },
                    { v: "tools", l: t("settings.ai.modeSmart") },
                  ].map((o) => (
                    <button
                      key={o.v}
                      type="button"
                      className={`settings-seg-btn${settings.aiMode === o.v ? " is-active" : ""}`}
                      onClick={() => set("aiMode", o.v)}
                    >
                      {o.l}
                    </button>
                  ))}
                </div>
              </div>

              {/* Max response length */}
              <div className="settings-row settings-row--stack">
                <label className="settings-label">
                  {t("settings.ai.maxTokens")}
                  <span className="settings-mt-value">
                    {mtOn ? settings.aiMaxTokens : t("settings.ai.mtDefault")}
                  </span>
                </label>
                <label className="settings-check">
                  <input
                    type="checkbox"
                    checked={!mtOn}
                    onChange={(e) => set("aiMaxTokens", e.target.checked ? 0 : 2048)}
                  />
                  <span>{t("settings.ai.mtUseDefault")}</span>
                </label>
                <input
                  className="settings-slider"
                  type="range"
                  min={MT_MIN}
                  max={MT_MAX}
                  step={MT_STEP}
                  value={mtOn ? settings.aiMaxTokens : 2048}
                  disabled={!mtOn}
                  onChange={(e) => set("aiMaxTokens", parseInt(e.target.value, 10))}
                />
                <p className="settings-hint">{t("settings.ai.maxTokensHint")}</p>
              </div>

              {/* What a hosted model may see (§78). Enforced server-side for every
                reading; a self-hosted model is always sent everything. */}
              <div className="settings-row settings-row--stack">
                <label className="settings-label">{t("settings.ai.privacy.title")}</label>
                <p className="settings-hint">{t("settings.ai.privacy.intro")}</p>
                {[
                  { k: "aiShareBirthDate", l: t("settings.ai.privacy.date") },
                  { k: "aiShareBirthTime", l: t("settings.ai.privacy.time") },
                  { k: "aiShareBirthPlace", l: t("settings.ai.privacy.place") },
                  { k: "aiShareFullName", l: t("settings.ai.privacy.name") },
                ].map((o) => (
                  <label key={o.k} className="settings-check">
                    <input
                      type="checkbox"
                      checked={settings[o.k] === "true"}
                      onChange={(e) => set(o.k, e.target.checked ? "true" : "false")}
                    />
                    <span>{o.l}</span>
                  </label>
                ))}
                <p className="settings-hint">
                  {isLocalProvider
                    ? t("settings.ai.privacy.local")
                    : t("settings.ai.privacy.hosted")}
                </p>
                <p className="settings-hint">{t("settings.ai.privacy.alwaysSent")}</p>
                <p className="settings-hint">{t("settings.ai.privacy.connectedApps")}</p>
                {settings.aiProviderType === "gemini" && (
                  <p className="settings-hint settings-hint--warn">
                    {t("settings.ai.privacy.geminiFree")}
                  </p>
                )}
              </div>

              <div className="settings-links">
                <button type="button" className="settings-link" onClick={() => setTab("apiKeys")}>
                  <Key size={14} /> {t("settings.ai.manageKeys")}
                </button>
                <button
                  type="button"
                  className="settings-link"
                  onClick={() => navigate("/ai-tools")}
                >
                  <Sparkles size={14} /> {t("settings.ai.viewCapabilities")}
                </button>
              </div>
            </div>
          )}

          {/* API KEYS */}
          {tab === "apiKeys" && (
            <div className="ui-card settings-panel">
              <p className="settings-hint">{t("settings.apiKeys.hint")}</p>
              {KEYED_PROVIDERS.map((prov) => {
                const status = keyStatus[prov];
                const masked = status?.masked || status?.status;
                return (
                  <div key={prov} className="settings-key-row">
                    <div className="settings-key-head">
                      {/* The provider's own label ("OpenRouter", "OpenAI (ChatGPT)")
                        rather than the raw type, which capitalizes into
                        "Openrouter" / "Openai-Compatible". */}
                      <span className="settings-key-name">
                        {providers.find((p) => p.type === prov)?.label || prov}
                      </span>
                      <span className={`settings-key-status${masked ? " is-set" : ""}`}>
                        {masked || t("settings.apiKeys.notSet")}
                      </span>
                    </div>
                    <div className="settings-key-controls">
                      <input
                        className="control-input"
                        type="password"
                        value={keyInputs[prov] || ""}
                        placeholder={t("settings.apiKeys.placeholder")}
                        onChange={(e) => setKeyInputs((p) => ({ ...p, [prov]: e.target.value }))}
                      />
                      <button type="button" className="control-btn" onClick={() => saveKey(prov)}>
                        {t("settings.apiKeys.save")}
                      </button>
                      {masked && (
                        <button
                          type="button"
                          className="control-btn control-btn--ghost"
                          onClick={() => removeKey(prov)}
                        >
                          {t("settings.apiKeys.remove")}
                        </button>
                      )}
                    </div>
                  </div>
                );
              })}
            </div>
          )}

          {/* API ACCESS — public API + MCP tokens (§2.3) */}
          {tab === "apiAccess" && (
            <div className="ui-card settings-panel">
              <h3 className="settings-section-title">{t("settings.apiAccess.title")}</h3>
              <p className="settings-hint">{t("settings.apiAccess.intro")}</p>

              {apiTokError && <div className="settings-msg settings-msg--error">{apiTokError}</div>}

              {/* Freshly-created token — shown once */}
              {newApiToken && (
                <div className="settings-token-new">
                  <p className="settings-token-new__label">
                    {t("settings.apiAccess.newTokenLabel")}
                  </p>
                  {apiCopyRow("token", newApiToken)}
                  <p className="settings-hint settings-token-new__warn">
                    {t("settings.apiAccess.newTokenWarn")}
                  </p>
                </div>
              )}

              {/* Create */}
              <ApiProfileScope
                name="api-scope-new"
                value={apiTokScope}
                onChange={setApiTokScope}
                profiles={profiles}
              />
              <div className="settings-row settings-token-create">
                <input
                  className="settings-input"
                  type="text"
                  value={apiTokLabel}
                  placeholder={t("settings.apiAccess.labelPlaceholder")}
                  maxLength={80}
                  onChange={(e) => setApiTokLabel(e.target.value)}
                />
                <button
                  type="button"
                  className="ui-btn ui-btn--primary"
                  onClick={createApiToken}
                  disabled={apiTokBusy || (apiTokScope !== null && apiTokScope.length === 0)}
                >
                  <Plus size={16} />
                  {apiTokBusy ? t("settings.apiAccess.creating") : t("settings.apiAccess.create")}
                </button>
              </div>

              {/* Existing tokens */}
              {apiTokens.length === 0 ? (
                <p className="settings-hint">{t("settings.apiAccess.empty")}</p>
              ) : (
                <div className="settings-token-list">
                  {apiTokens.map((tk) => (
                    <div key={tk.id} className="settings-key-row settings-token-row">
                      <div className="settings-key-head">
                        <span className="settings-key-name">{tk.label}</span>
                        {tk.oauth && (
                          <span className="settings-token-badge">
                            {t("settings.apiAccess.oauthBadge")}
                          </span>
                        )}
                        <span className="settings-token-preview">{tk.preview}</span>
                      </div>
                      <p className="settings-hint settings-token-scope-summary">
                        {apiScopeSummary(tk.profile_ids)}
                      </p>
                      {apiScopeEdit?.id === tk.id && (
                        <>
                          <ApiProfileScope
                            name={`api-scope-${tk.id}`}
                            value={apiScopeEdit.scope}
                            onChange={(scope) => setApiScopeEdit({ id: tk.id, scope })}
                            profiles={profiles}
                          />
                          <div className="settings-row">
                            <button
                              type="button"
                              className="ui-btn ui-btn--primary"
                              onClick={saveApiTokenScope}
                              disabled={
                                apiScopeEdit.scope !== null && apiScopeEdit.scope.length === 0
                              }
                            >
                              {t("settings.apiAccess.scopeSave")}
                            </button>
                            <button
                              type="button"
                              className="control-btn control-btn--ghost"
                              onClick={() => setApiScopeEdit(null)}
                            >
                              {t("settings.apiAccess.scopeCancel")}
                            </button>
                          </div>
                        </>
                      )}
                      <div className="settings-token-meta">
                        <span className="settings-hint">
                          {t("settings.apiAccess.lastUsed")}:{" "}
                          {tk.last_used_at
                            ? formatDate(tk.last_used_at)
                            : t("settings.apiAccess.never")}
                        </span>
                        {apiScopeEdit?.id !== tk.id && (
                          <button
                            type="button"
                            className="control-btn control-btn--ghost"
                            onClick={() =>
                              setApiScopeEdit({ id: tk.id, scope: tk.profile_ids ?? null })
                            }
                          >
                            {t("settings.apiAccess.scopeEdit")}
                          </button>
                        )}
                        <button
                          type="button"
                          className="control-btn control-btn--ghost"
                          onClick={() => revokeApiToken(tk.id)}
                        >
                          {t("settings.apiAccess.revoke")}
                        </button>
                      </div>
                    </div>
                  ))}
                </div>
              )}

              {/* How to connect — plain-language steps for the hosted /mcp endpoint */}
              {(() => {
                const mcpUrl = `${window.location.origin}/mcp`;
                const tok = newApiToken || "jyd_…";
                const g = (k) => t(`settings.apiAccess.guide.${k}`);
                return (
                  <div className="settings-mcp-guide">
                    <h4 className="settings-mcp-guide__title">{g("title")}</h4>
                    <p className="settings-hint">{g("intro")}</p>
                    <div className="settings-mcp-oauth">
                      <strong>{g("oauthTitle")}</strong>
                      <p className="settings-hint">{g("oauthBody")}</p>
                      {apiCopyRow("oauthUrl", mcpUrl)}
                      <p className="settings-hint">{g("oauthAfter")}</p>
                      <p className="settings-hint">{g("tokenRoute")}</p>
                    </div>
                    <ol className="settings-mcp-steps">
                      <li>
                        <strong>{g("step1Title")}</strong>
                        <p className="settings-hint">{g("step1Body")}</p>
                      </li>
                      <li>
                        <strong>{g("step2Title")}</strong>
                        <p className="settings-hint">{g("step2Body")}</p>
                        <div className="settings-mcp-field">
                          <span className="settings-mcp-field__label">{g("fieldAddress")}</span>
                          {apiCopyRow("url", mcpUrl)}
                        </div>
                        <div className="settings-mcp-field">
                          <span className="settings-mcp-field__label">{g("fieldToken")}</span>
                          {newApiToken ? (
                            apiCopyRow("token2", newApiToken)
                          ) : (
                            <p className="settings-hint">{g("tokenHint")}</p>
                          )}
                        </div>
                        <div className="settings-mcp-field">
                          <span className="settings-mcp-field__label">{g("fieldHeader")}</span>
                          {apiCopyRow("header", "Authorization")}
                        </div>
                        <p className="settings-hint">{g("bearerHint")}</p>
                        {apiCopyRow("bearer", `Bearer ${tok}`)}
                      </li>
                      <li>
                        <strong>{g("step3Title")}</strong>
                        <p className="settings-hint">{g("step3Body")}</p>
                      </li>
                    </ol>

                    <details className="settings-mcp-dev">
                      <summary>{g("devSummary")}</summary>
                      <p className="settings-hint">{g("devClaudeCode")}</p>
                      {apiCopyRow(
                        "cc",
                        `claude mcp add --transport http jyotir-ai ${mcpUrl} \\\n  --header "Authorization: Bearer ${tok}"`,
                        { multiline: true }
                      )}
                      <p className="settings-hint">{g("devJson")}</p>
                      {apiCopyRow(
                        "json",
                        JSON.stringify(
                          {
                            mcpServers: {
                              "jyotir-ai": {
                                url: mcpUrl,
                                headers: { Authorization: `Bearer ${tok}` },
                              },
                            },
                          },
                          null,
                          2
                        ),
                        { multiline: true }
                      )}
                      <p className="settings-hint">{t("settings.apiAccess.docs")}</p>
                      {apiCopyRow(
                        "curl",
                        `curl -H "Authorization: Bearer ${tok}" ${window.location.origin}/api/v1/profiles`
                      )}
                    </details>

                    <p className="settings-hint settings-token-docs">{g("safety")}</p>
                  </div>
                );
              })()}
            </div>
          )}

          {/* ALMANAC */}
          {/* LOCATION — where you are NOW. Never birth data. */}
          {tab === "location" && (
            <div className="ui-card settings-panel">
              <p className="settings-hint" style={{ marginTop: 0 }}>
                {t("settings.location.intro")}
              </p>

              <div className="settings-row">
                <label className="settings-label">{t("settings.location.current")}</label>
                <div className="settings-location-current">
                  {location ? (
                    <>
                      {/* The TIMEZONE leads — it's what the user actually chose and
                        what "now" runs on. "Central Time (UTC−5)", not
                        "America/Chicago": the IANA name is a developer
                        identifier and reads as a city. Raw zone in the title. */}
                      <strong title={location.timezone}>
                        {zoneLabel(location.timezone, location.utc_offset, i18n.language)}
                      </strong>
                      {/* The place is secondary, and honest about itself. Set from
                        the browser's zone, it's the city that DEFINES the zone,
                        not one the user ever claimed to be in — so it's marked
                        approximate rather than asserted back at them. */}
                      <span className="settings-location-zone">
                        {location.source === "zone"
                          ? t("settings.location.approxPlace", { place: location.place })
                          : location.place}
                      </span>
                    </>
                  ) : (
                    <span className="settings-location-zone">{t("settings.location.unset")}</span>
                  )}
                </div>
              </div>

              <LocationSearch
                onLocationSelect={saveHere}
                placeholder={t("settings.location.searchPlaceholder")}
              />

              {locMsg && (
                <p className={`settings-hint${locMsg.type === "error" ? " is-error" : ""}`}>
                  {locMsg.text}
                </p>
              )}

              {location && (
                <button
                  type="button"
                  className="control-btn control-btn--ghost"
                  onClick={clearHere}
                  disabled={busy === "location"}
                >
                  {t("settings.location.clear")}
                </button>
              )}
              <p className="settings-hint">{t("settings.location.hint")}</p>
            </div>
          )}

          {tab === "almanac" && (
            <div className="ui-card settings-panel">
              <div className="settings-row">
                <label className="settings-label">{t("settings.almanac.engine")}</label>
                <div className="settings-segment">
                  {[
                    { v: "drik", l: t("settings.almanac.drik") },
                    { v: "surya_siddhanta", l: t("settings.almanac.surya") },
                  ].map((o) => (
                    <button
                      key={o.v}
                      type="button"
                      className={`settings-seg-btn${settings.panchangaSystem === o.v ? " is-active" : ""}`}
                      onClick={() => set("panchangaSystem", o.v)}
                    >
                      {o.l}
                    </button>
                  ))}
                </div>
              </div>
              <p className="settings-hint">{t("settings.almanac.hint")}</p>

              {/* Varnada lagna derivation. The four published methods genuinely
                disagree, so this is a real choice rather than a preference.
                Method 1 (Sanjay Rath) is the default because it is the one that
                reproduces Jagannatha Hora's V1..V12 exactly. */}
              <div className="settings-row">
                <label className="settings-label">{t("settings.almanac.varnada")}</label>
                <div className="settings-segment">
                  {[
                    { v: "1", l: t("settings.almanac.varnadaRath") },
                    { v: "2", l: t("settings.almanac.varnadaJha") },
                    { v: "3", l: t("settings.almanac.varnadaRaman") },
                    { v: "4", l: t("settings.almanac.varnadaSanthanam") },
                  ].map((o) => (
                    <button
                      key={o.v}
                      type="button"
                      className={`settings-seg-btn${
                        String(settings.varnadaMethod) === o.v ? " is-active" : ""
                      }`}
                      onClick={() => set("varnadaMethod", o.v)}
                    >
                      {o.l}
                    </button>
                  ))}
                </div>
              </div>
              <p className="settings-hint">{t("settings.almanac.varnadaHint")}</p>
            </div>
          )}

          {/* NOTIFICATIONS */}
          {tab === "notifications" && (
            <div className="ui-card settings-panel">
              <h3 className="settings-section-title">{t("settings.notifications.title")}</h3>
              <p className="settings-hint">{t("settings.notifications.intro")}</p>

              {notifMsg.text && (
                <div className={`settings-msg settings-msg--${notifMsg.type}`}>{notifMsg.text}</div>
              )}

              {/* Cadence switches: daily / fortnightly / monthly, each with its own
                schedule. The delivery channels + profile picks below are shared. */}
              {(() => {
                const eventKindKeys = notifMeta?.event_kinds || [];
                const hourOptions = Array.from({ length: 24 }, (_, h) => (
                  <option key={h} value={h}>
                    {String(h).padStart(2, "0")}:00
                  </option>
                ));
                const anyDigest = !!(notif?.daily_digest || notif?.fortnightly || notif?.monthly);
                return (
                  <>
                    {/* Daily */}
                    <div className="settings-row">
                      <label className="settings-label">
                        {t("settings.notifications.dailyDigest")}
                      </label>
                      <label className="settings-switch">
                        <input
                          type="checkbox"
                          aria-label={t("settings.notifications.dailyDigest")}
                          checked={!!notif?.daily_digest}
                          onChange={(e) => saveNotif({ daily_digest: e.target.checked })}
                        />
                        <span />
                      </label>
                    </div>
                    {notif?.daily_digest && (
                      <div className="settings-row">
                        <label className="settings-label">{t("settings.notifications.hour")}</label>
                        <select
                          className="form-select"
                          value={notif?.hour ?? 7}
                          onChange={(e) => saveNotif({ hour: parseInt(e.target.value, 10) })}
                        >
                          {hourOptions}
                        </select>
                      </div>
                    )}

                    {/* Fortnightly — the paksha boundary IS the schedule, so there's
                      no day picker: it fires when a new lunar fortnight opens. */}
                    <div className="settings-row">
                      <label className="settings-label">
                        {t("settings.notifications.fortnightlyDigest")}
                      </label>
                      <label className="settings-switch">
                        <input
                          type="checkbox"
                          aria-label={t("settings.notifications.fortnightlyDigest")}
                          checked={!!notif?.fortnightly}
                          onChange={(e) => saveNotif({ fortnightly: e.target.checked })}
                        />
                        <span />
                      </label>
                    </div>
                    {notif?.fortnightly && (
                      <>
                        <div className="settings-row">
                          <label className="settings-label">
                            {t("settings.notifications.hour")}
                          </label>
                          <select
                            className="form-select"
                            value={notif?.fortnightly_hour ?? 7}
                            onChange={(e) =>
                              saveNotif({ fortnightly_hour: parseInt(e.target.value, 10) })
                            }
                          >
                            {hourOptions}
                          </select>
                        </div>
                        <p className="settings-hint">
                          {t("settings.notifications.fortnightlyNote")}
                        </p>
                      </>
                    )}

                    {/* Monthly */}
                    <div className="settings-row">
                      <label className="settings-label">
                        {t("settings.notifications.monthlyDigest")}
                      </label>
                      <label className="settings-switch">
                        <input
                          type="checkbox"
                          aria-label={t("settings.notifications.monthlyDigest")}
                          checked={!!notif?.monthly}
                          onChange={(e) => saveNotif({ monthly: e.target.checked })}
                        />
                        <span />
                      </label>
                    </div>
                    {notif?.monthly && (
                      <>
                        <div className="settings-row">
                          <label className="settings-label">
                            {t("settings.notifications.dayOfMonth")}
                          </label>
                          <select
                            className="form-select"
                            value={notif?.monthly_dom ?? 1}
                            onChange={(e) =>
                              saveNotif({ monthly_dom: parseInt(e.target.value, 10) })
                            }
                          >
                            {Array.from({ length: 28 }, (_, i) => (
                              <option key={i + 1} value={i + 1}>
                                {i + 1}
                              </option>
                            ))}
                          </select>
                        </div>
                        <div className="settings-row">
                          <label className="settings-label">
                            {t("settings.notifications.hour")}
                          </label>
                          <select
                            className="form-select"
                            value={notif?.monthly_hour ?? 7}
                            onChange={(e) =>
                              saveNotif({ monthly_hour: parseInt(e.target.value, 10) })
                            }
                          >
                            {hourOptions}
                          </select>
                        </div>
                      </>
                    )}

                    {/* Event alerts (§70). Deliberately below the cadences and
                      visually separate: these are not a schedule. A digest
                      arrives because it is 7am; an alert arrives because
                      something in your chart actually changed. */}
                    <div className="settings-row">
                      <label className="settings-label">
                        {t("settings.notifications.eventAlerts")}
                      </label>
                      <label className="settings-switch">
                        <input
                          type="checkbox"
                          aria-label={t("settings.notifications.eventAlerts")}
                          checked={!!notif?.event_alerts}
                          onChange={(e) => saveNotif({ event_alerts: e.target.checked })}
                        />
                        <span />
                      </label>
                    </div>
                    <p className="settings-hint">{t("settings.notifications.eventAlertsHint")}</p>
                    {notif?.event_alerts && (
                      <>
                        <div className="settings-row settings-row--stack">
                          <label className="settings-label">
                            {t("settings.notifications.eventKinds")}
                          </label>
                          {eventKindKeys.map((k) => {
                            const on = (notif?.event_kinds || eventKindKeys).includes(k);
                            return (
                              <label className="settings-check" key={k}>
                                <input
                                  type="checkbox"
                                  checked={on}
                                  onChange={(e) => {
                                    const current = notif?.event_kinds || eventKindKeys;
                                    const next = e.target.checked
                                      ? [...new Set([...current, k])]
                                      : current.filter((x) => x !== k);
                                    saveNotif({ event_kinds: next });
                                  }}
                                />
                                <span>{t(`timeline.upcoming.kind.${k}`)}</span>
                              </label>
                            );
                          })}
                        </div>
                        <div className="settings-row">
                          <label className="settings-label">
                            {t("settings.notifications.eventLead")}
                          </label>
                          <select
                            className="form-select"
                            value={notif?.event_lead_days ?? 3}
                            onChange={(e) =>
                              saveNotif({ event_lead_days: parseInt(e.target.value, 10) })
                            }
                          >
                            {[0, 1, 2, 3, 5, 7, 14, 30].map((d) => (
                              <option key={d} value={d}>
                                {t("settings.notifications.eventLeadOption", { count: d })}
                              </option>
                            ))}
                          </select>
                        </div>
                        <div className="settings-row">
                          <label className="settings-label">
                            {t("settings.notifications.hour")}
                          </label>
                          <select
                            className="form-select"
                            value={notif?.event_hour ?? 8}
                            onChange={(e) =>
                              saveNotif({ event_hour: parseInt(e.target.value, 10) })
                            }
                          >
                            {hourOptions}
                          </select>
                        </div>
                      </>
                    )}

                    {!anyDigest && !notif?.event_alerts ? null : (
                      <>
                        {/* Which profiles — an "all" shortcut plus a per-profile pick list.
                    Falls back to the legacy single profile_id when neither is set. */}
                        <div className="settings-row settings-row--stack">
                          <label className="settings-label">
                            {t("settings.notifications.profiles")}
                          </label>
                          <label className="settings-check">
                            <input
                              type="checkbox"
                              checked={!!notif?.all_profiles}
                              onChange={(e) => saveNotif({ all_profiles: e.target.checked })}
                            />
                            <span>{t("settings.notifications.allProfiles")}</span>
                          </label>
                          {!notif?.all_profiles && (
                            <div className="settings-checklist">
                              {(profiles || []).map((p) => {
                                const selected = notif?.profile_ids || [];
                                const legacyOnly = selected.length === 0 && notif?.profile_id;
                                const isOn = selected.includes(p._id) || legacyOnly === p._id;
                                return (
                                  <label key={p._id} className="settings-check">
                                    <input
                                      type="checkbox"
                                      checked={!!isOn}
                                      onChange={(e) => {
                                        const base =
                                          selected.length === 0 && notif?.profile_id
                                            ? [notif.profile_id]
                                            : selected;
                                        const next = e.target.checked
                                          ? [...new Set([...base, p._id])]
                                          : base.filter((id) => id !== p._id);
                                        saveNotif({ profile_ids: next, profile_id: null });
                                      }}
                                    />
                                    <span>{p.profile_name || p.birth_details?.name}</span>
                                  </label>
                                );
                              })}
                              {(profiles || []).length === 0 && (
                                <p className="settings-hint">
                                  {t("settings.notifications.noProfiles")}
                                </p>
                              )}
                            </div>
                          )}
                        </div>

                        {/* Below here is digest-only. The profile picker above is
                          shared — it decides which charts are *watched* as well
                          as which are read — but a pravesha ladder and an AI
                          narrative belong to a delivered reading, and an alert
                          is neither. */}
                        {!anyDigest ? null : (
                          <>
                            {/* Which pravesha ladder the delivered readings are cast on. */}
                            <div className="settings-row settings-row--stack">
                              <label className="settings-label">
                                {t("settings.notifications.basis")}
                              </label>
                              <select
                                className="form-select"
                                value={notif?.basis || "solar"}
                                onChange={(e) => saveNotif({ basis: e.target.value })}
                              >
                                <option value="solar">
                                  {t("settings.notifications.basisSolar")}
                                </option>
                                <option value="lunar">
                                  {t("settings.notifications.basisLunar")}
                                </option>
                              </select>
                              <p className="settings-hint">
                                {t("settings.notifications.basisHint")}
                              </p>
                            </div>

                            {/* AI "how the day/fortnight/month looks" narrative */}
                            <div className="settings-row">
                              <label className="settings-label">
                                {t("settings.notifications.includeAi")}
                              </label>
                              <label className="settings-switch">
                                <input
                                  type="checkbox"
                                  aria-label={t("settings.notifications.includeAi")}
                                  checked={notif?.include_ai !== false}
                                  onChange={(e) => saveNotif({ include_ai: e.target.checked })}
                                />
                                <span />
                              </label>
                            </div>
                          </>
                        )}

                        {/* Email channel */}
                        <div className="settings-row">
                          <label className="settings-label">
                            {t("settings.notifications.email")}
                            {!notifMeta.email_available && (
                              <span className="settings-badge">
                                {t("settings.notifications.emailUnavailable")}
                              </span>
                            )}
                          </label>
                          <label className="settings-switch">
                            <input
                              type="checkbox"
                              disabled={!notifMeta.email_available}
                              aria-label={t("settings.notifications.email")}
                              checked={!!notif?.email}
                              onChange={(e) => saveNotif({ email: e.target.checked })}
                            />
                            <span />
                          </label>
                        </div>

                        {/* Push channel. Reason precedence: server not configured →
                    insecure page (needs HTTPS/localhost) → old browser. */}
                        {(() => {
                          const pushReason = !notifMeta.push_available
                            ? "server"
                            : pushUnavailableReason() || (!pushSupported() ? "unsupported" : "");
                          const pushBlocked = !!pushReason;
                          const reasonText = t(
                            `settings.notifications.pushReason.${pushReason || "unsupported"}`,
                            { brand: SITE_TITLE }
                          );
                          return (
                            <>
                              <div className="settings-row">
                                <label className="settings-label">
                                  {t("settings.notifications.push")}
                                  {pushBlocked && (
                                    <span className="settings-badge" title={reasonText}>
                                      {t("settings.notifications.pushUnavailable")}
                                    </span>
                                  )}
                                </label>
                                <label className="settings-switch">
                                  <input
                                    type="checkbox"
                                    disabled={pushBlocked}
                                    aria-label={t("settings.notifications.push")}
                                    checked={!!notif?.push}
                                    onChange={(e) => togglePush(e.target.checked)}
                                  />
                                  <span />
                                </label>
                              </div>
                              {pushBlocked && <p className="settings-hint">{reasonText}</p>}
                              {/* "Your answer is ready" (ai_ready_push.py). Only
                                  meaningful with push on, so only shown then. */}
                              {!pushBlocked && notif?.push && (
                                <>
                                  <div className="settings-row">
                                    <label className="settings-label">
                                      {t("settings.notifications.aiReady")}
                                    </label>
                                    <label className="settings-switch">
                                      <input
                                        type="checkbox"
                                        aria-label={t("settings.notifications.aiReady")}
                                        checked={notif?.ai_ready !== false}
                                        onChange={(e) => saveNotif({ ai_ready: e.target.checked })}
                                      />
                                      <span />
                                    </label>
                                  </div>
                                  <p className="settings-hint">
                                    {t("settings.notifications.aiReadyHint")}
                                  </p>
                                </>
                              )}
                            </>
                          );
                        })()}

                        {/* Per-cadence "send me one now" tests, only for enabled cadences. */}
                        <div className="settings-test-row">
                          {notif?.daily_digest && (
                            <button
                              type="button"
                              className="settings-link"
                              onClick={() => sendTestDigest("daily")}
                            >
                              {t("settings.notifications.sendTestDaily")}
                            </button>
                          )}
                          {notif?.fortnightly && (
                            <button
                              type="button"
                              className="settings-link"
                              onClick={() => sendTestDigest("fortnightly")}
                            >
                              {t("settings.notifications.sendTestFortnightly")}
                            </button>
                          )}
                          {notif?.monthly && (
                            <button
                              type="button"
                              className="settings-link"
                              onClick={() => sendTestDigest("monthly")}
                            >
                              {t("settings.notifications.sendTestMonthly")}
                            </button>
                          )}
                        </div>
                      </>
                    )}
                  </>
                );
              })()}
              <p className="settings-hint">{t("settings.notifications.note")}</p>
            </div>
          )}

          {/* SYSTEM HEALTH */}
          {/* CALENDAR (iCal feed) */}
          {tab === "calendar" && (
            <div className="ui-card settings-panel">
              <h3 className="settings-section-title">{t("settings.calendar.title")}</h3>
              <p className="settings-hint">{t("settings.calendar.intro")}</p>

              {calError && <div className="settings-msg settings-msg--error">{calError}</div>}

              {profiles?.length > 1 && (
                <div className="settings-row">
                  <label className="settings-label">{t("settings.calendar.profile")}</label>
                  <select
                    className="settings-input"
                    value={calProfileId}
                    onChange={(e) => setCalProfileId(e.target.value)}
                  >
                    {profiles.map((p) => (
                      <option key={p._id} value={p._id}>
                        {p.profile_name || p.birth_details?.name}
                      </option>
                    ))}
                  </select>
                </div>
              )}

              <label className="settings-label">{t("settings.calendar.url")}</label>
              <div className="settings-cal-url">
                <input
                  type="text"
                  readOnly
                  value={calBusy ? t("settings.calendar.loading") : calUrl}
                  onFocus={(e) => e.target.select()}
                />
                <button
                  type="button"
                  className="ui-btn ui-btn--ghost"
                  onClick={copyCalUrl}
                  disabled={!calUrl}
                >
                  {calCopied ? <Check size={16} /> : <Copy size={16} />}
                  {calCopied ? t("settings.calendar.copied") : t("settings.calendar.copy")}
                </button>
              </div>
              <p className="settings-hint">{t("settings.calendar.help")}</p>

              <h3 className="settings-section-title settings-section-title--spaced">
                {t("settings.calendar.periodsTitle")}
              </h3>
              <p className="settings-hint">{t("settings.calendar.periodsIntro")}</p>
              {location ? (
                <p className="settings-hint">
                  {t("settings.calendar.periodsAt", { place: location.place || location.timezone })}
                </p>
              ) : (
                <div className="settings-msg settings-msg--error">
                  {t("settings.calendar.periodsNoLocation")}{" "}
                  <button
                    type="button"
                    className="ui-btn ui-btn--ghost"
                    onClick={() => setTab("location")}
                  >
                    {t("settings.calendar.periodsSetLocation")}
                  </button>
                </div>
              )}
              <label className="settings-label">{t("settings.calendar.url")}</label>
              <div className="settings-cal-url">
                <input
                  type="text"
                  readOnly
                  aria-label={t("settings.calendar.periodsTitle")}
                  value={periodsUrl || t("settings.calendar.loading")}
                  onFocus={(e) => e.target.select()}
                />
                <button
                  type="button"
                  className="ui-btn ui-btn--ghost"
                  onClick={copyPeriodsUrl}
                  disabled={!periodsUrl}
                >
                  {periodsCopied ? <Check size={16} /> : <Copy size={16} />}
                  {periodsCopied ? t("settings.calendar.copied") : t("settings.calendar.copy")}
                </button>
              </div>
              <p className="settings-hint">{t("settings.calendar.periodsHelp")}</p>
              <p className="settings-hint">{t("settings.calendar.privacy")}</p>
            </div>
          )}

          {tab === "system" && (
            <div className="ui-card settings-panel">
              <div className="settings-key-head" style={{ marginBottom: 12 }}>
                <h3 className="settings-section-title" style={{ margin: 0 }}>
                  {t("settings.system.title")}
                </h3>
                <button
                  type="button"
                  className="settings-link"
                  onClick={loadHealth}
                  disabled={healthLoading}
                >
                  {healthLoading ? t("settings.system.checking") : t("settings.system.recheck")}
                </button>
              </div>

              {healthErr && (
                <p className="settings-hint settings-hint--warn">
                  <AlertTriangle size={14} style={{ verticalAlign: "-2px", marginRight: 4 }} />
                  {t("settings.system.unreachable")}
                </p>
              )}

              {!healthErr &&
                healthChecks.map((c) => (
                  <div className="settings-health-row" key={c.key}>
                    <span className="settings-health-name">
                      {c.label}
                      {c.value && <span className="settings-health-value">{c.value}</span>}
                      {c.hint && <span className="settings-health-value">{c.hint}</span>}
                    </span>
                    <span
                      className={`settings-health-badge${
                        c.busy ? " is-busy" : c.ok ? " is-ok" : c.optional ? " is-off" : " is-bad"
                      }`}
                    >
                      {c.busy
                        ? t("settings.system.busy")
                        : c.ok
                          ? t("settings.system.ok")
                          : c.optional
                            ? t("settings.system.disabled")
                            : t("settings.system.down")}
                    </span>
                  </div>
                ))}

              <p className="settings-hint">{t("settings.system.note")}</p>
            </div>
          )}

          {/* ACCOUNT */}
          {tab === "account" && (
            <div className="ui-card settings-panel">
              {/* Account overview */}
              <h3 className="settings-section-title">{t("settings.account.title")}</h3>
              <dl className="settings-account-info">
                <div>
                  <dt>{t("settings.account.name")}</dt>
                  <dd>{user?.name || "—"}</dd>
                </div>
                <div>
                  <dt>{t("settings.account.username")}</dt>
                  <dd>{user?.username || "—"}</dd>
                </div>
                <div>
                  <dt>{t("settings.account.memberSince")}</dt>
                  <dd>{formatDate(user?.created_at)}</dd>
                </div>
              </dl>

              {/* Name */}
              <hr className="settings-divider" />
              <h3 className="settings-section-title">{t("settings.account.name")}</h3>
              {nameMsg.text && (
                <div className={`settings-pw-msg settings-pw-msg--${nameMsg.type}`}>
                  {nameMsg.text}
                </div>
              )}
              <form onSubmit={submitName} className="settings-pw-form">
                <input
                  className="control-input"
                  type="text"
                  autoComplete="name"
                  placeholder={t("settings.account.namePlaceholder")}
                  value={nameInput}
                  onChange={(e) => setNameInput(e.target.value)}
                  required
                />
                <button
                  type="submit"
                  className="ui-btn ui-btn--primary settings-form-btn"
                  disabled={
                    busy === "name" || !nameInput.trim() || nameInput.trim() === (user?.name || "")
                  }
                >
                  <User size={14} /> {t("settings.account.updateName")}
                </button>
              </form>

              {/* Email */}
              <hr className="settings-divider" />
              <h3 className="settings-section-title">{t("settings.account.email")}</h3>
              {emailMsg.text && (
                <div className={`settings-pw-msg settings-pw-msg--${emailMsg.type}`}>
                  {emailMsg.text}
                </div>
              )}
              <form onSubmit={submitEmail} className="settings-pw-form">
                <input
                  className="control-input"
                  type="email"
                  autoComplete="email"
                  placeholder={t("settings.account.emailPlaceholder")}
                  value={emailInput}
                  onChange={(e) => setEmailInput(e.target.value)}
                  required
                />
                <button
                  type="submit"
                  className="ui-btn ui-btn--primary settings-form-btn"
                  disabled={
                    busy === "email" || !emailInput.trim() || emailInput.trim() === user?.email
                  }
                >
                  <Mail size={14} /> {t("settings.account.updateEmail")}
                </button>
              </form>

              {/* Change / set password */}
              <hr className="settings-divider" />
              <h3 className="settings-section-title">
                {t(
                  hasPassword ? "settings.account.changePassword" : "settings.account.setPassword"
                )}
              </h3>
              {pwMsg.text && (
                <div className={`settings-pw-msg settings-pw-msg--${pwMsg.type}`}>{pwMsg.text}</div>
              )}
              <form onSubmit={submitPassword} className="settings-pw-form">
                {hasPassword && (
                  <input
                    className="control-input"
                    type="password"
                    autoComplete="current-password"
                    placeholder={t("settings.account.current")}
                    value={pw.current}
                    onChange={(e) => setPw((p) => ({ ...p, current: e.target.value }))}
                    required
                  />
                )}
                <input
                  className="control-input"
                  type="password"
                  autoComplete="new-password"
                  placeholder={t("settings.account.new")}
                  value={pw.next}
                  onChange={(e) => setPw((p) => ({ ...p, next: e.target.value }))}
                  required
                />
                <input
                  className="control-input"
                  type="password"
                  autoComplete="new-password"
                  placeholder={t("settings.account.confirm")}
                  value={pw.confirm}
                  onChange={(e) => setPw((p) => ({ ...p, confirm: e.target.value }))}
                  required
                />
                <button type="submit" className="ui-btn ui-btn--primary settings-form-btn">
                  <Key size={14} />{" "}
                  {t(hasPassword ? "settings.account.changeBtn" : "settings.account.setBtn")}
                </button>
              </form>
              <p className="settings-hint">
                {t(hasPassword ? "settings.account.changeNote" : "settings.account.setNote")}
              </p>

              {/* Sessions */}
              <hr className="settings-divider" />
              <h3 className="settings-section-title">{t("settings.account.sessions")}</h3>
              {acctMsg.text && (
                <div className={`settings-pw-msg settings-pw-msg--${acctMsg.type}`}>
                  {acctMsg.text}
                </div>
              )}
              <div className="settings-account-actions">
                <button
                  type="button"
                  className="ui-btn ui-btn--secondary"
                  onClick={handleLogoutOthers}
                  disabled={busy === "logoutOthers"}
                >
                  <ShieldOff size={14} /> {t("settings.account.logoutOthers")}
                </button>
                <button
                  type="button"
                  className="ui-btn ui-btn--secondary"
                  onClick={async () => {
                    await logout();
                    navigate("/login");
                  }}
                >
                  <LogOut size={14} /> {t("settings.account.logout")}
                </button>
              </div>
              <p className="settings-hint">{t("settings.account.logoutOthersNote")}</p>

              {/* Danger zone: delete account */}
              <hr className="settings-divider" />
              <div className="settings-danger">
                <h3 className="settings-section-title settings-danger-title">
                  {t("settings.account.deleteTitle")}
                </h3>
                <p className="settings-hint settings-hint--warn">
                  {t("settings.account.deleteWarn")}
                </p>
                {!delConfirm.open ? (
                  <button
                    type="button"
                    className="ui-btn ui-btn--danger"
                    onClick={() => {
                      setAcctMsg({ type: "", text: "" });
                      setDelConfirm({ open: true, password: "" });
                    }}
                  >
                    <Trash2 size={14} /> {t("settings.account.deleteBtn")}
                  </button>
                ) : (
                  <form onSubmit={handleDeleteAccount} className="settings-pw-form">
                    <input
                      className="control-input"
                      type="password"
                      autoComplete="current-password"
                      placeholder={t("settings.account.deleteConfirmPrompt")}
                      value={delConfirm.password}
                      onChange={(e) => setDelConfirm((p) => ({ ...p, password: e.target.value }))}
                      required
                    />
                    <div className="settings-account-actions">
                      <button
                        type="submit"
                        className="ui-btn ui-btn--danger"
                        disabled={!delConfirm.password || busy === "delete"}
                      >
                        <Trash2 size={14} /> {t("settings.account.deleteConfirmBtn")}
                      </button>
                      <button
                        type="button"
                        className="ui-btn ui-btn--ghost"
                        onClick={() => setDelConfirm({ open: false, password: "" })}
                      >
                        {t("settings.account.deleteCancel")}
                      </button>
                    </div>
                  </form>
                )}
              </div>
            </div>
          )}
        </div>
      </main>
    </div>
  );
};
