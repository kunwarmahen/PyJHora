import React, { useState, useEffect, useMemo, useCallback } from "react";
import { useNavigate } from "react-router-dom";
import { useTranslation } from "react-i18next";
import { BookText, Plus, Pencil, Trash2, Clock, BarChart3 } from "lucide-react";
import { useProfile } from "../contexts/ProfileContext";
import { astrologyService } from "../services/api";
import { PageHeader } from "../components/PageHeader";
import { ProfileBanner } from "../components/ProfileBanner";
import { Card } from "../components/Card";
import { ErrorBanner } from "../components/ErrorBanner";
import { LoadingState } from "../components/LoadingState";
import { useSettings } from "../contexts/SettingsContext";
import { intlLocale, todayISO } from "../utils/format";
import "../styles/Dashboard.css";
import "../styles/Shared.css";
import "../styles/Journal.css";
import { returnHere } from "../utils/returnTo";
import { useLocalizeName } from "../i18n/localizeName";

const fmt = (dateStr, locale) => {
  try {
    return new Date(`${dateStr}T00:00:00`).toLocaleDateString(locale, {
      day: "numeric",
      month: "short",
      year: "numeric",
    });
  } catch {
    return dateStr;
  }
};

const CATEGORIES = [
  "career",
  "relationship",
  "family",
  "health",
  "finance",
  "move",
  "education",
  "spiritual",
  "loss",
  "milestone",
  "other",
];

const emptyForm = () => ({
  id: null,
  // The viewer's calendar day — an entry written at 10pm is about today, not
  // tomorrow (which is what the UTC date says from the Americas).
  date: todayISO(),
  title: "",
  category: "milestone",
  notes: "",
});

export const JournalPage = () => {
  const navigate = useNavigate();
  const { t, i18n } = useTranslation();
  const ln = useLocalizeName();
  const locale = intlLocale(i18n.language);
  const { selectedProfile } = useProfile();
  const { settings } = useSettings();
  const ayanamsa = settings.ayanamsa;

  const [entries, setEntries] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [form, setForm] = useState(emptyForm());
  const [saving, setSaving] = useState(false);
  const [patterns, setPatterns] = useState(null);

  const birthDetails = useMemo(
    () =>
      selectedProfile
        ? {
            name: selectedProfile.birth_details.name,
            dob: selectedProfile.birth_details.dob,
            tob: selectedProfile.birth_details.tob,
            place: selectedProfile.birth_details.place,
            latitude: selectedProfile.birth_details.latitude,
            longitude: selectedProfile.birth_details.longitude,
            timezone: selectedProfile.birth_details.timezone,
          }
        : null,
    [selectedProfile]
  );

  const load = useCallback(async () => {
    setLoading(true);
    setError("");
    try {
      const res = await astrologyService.listJournal(selectedProfile?._id);
      setEntries(res.data?.entries || []);
    } catch (err) {
      setError(err.response?.data?.detail || t("journal.loadError"));
    } finally {
      setLoading(false);
    }
  }, [selectedProfile, t]);

  useEffect(() => {
    if (!selectedProfile) {
      navigate("/profile-selection", returnHere());
      return;
    }
    load();
  }, [selectedProfile, navigate, load]);

  // §93 — what the logged events had in common, recomputed whenever the list
  // changes. Best-effort: the journal still works if this fails.
  useEffect(() => {
    if (!birthDetails || !entries.length) {
      setPatterns(null);
      return;
    }
    let live = true;
    astrologyService
      .journalPatterns({ birth_details: birthDetails, profile_id: selectedProfile?._id, ayanamsa })
      .then((r) => live && setPatterns(r.data))
      .catch(() => live && setPatterns(null));
    return () => {
      live = false;
    };
  }, [entries, birthDetails, selectedProfile, ayanamsa]);

  const save = async (e) => {
    e.preventDefault();
    if (!form.title.trim()) return;
    setSaving(true);
    setError("");
    try {
      const payload = {
        profile_id: selectedProfile?._id,
        birth_details: birthDetails,
        date: form.date,
        title: form.title,
        category: form.category,
        notes: form.notes,
        ayanamsa,
      };
      if (form.id) {
        await astrologyService.updateJournal(form.id, payload);
      } else {
        await astrologyService.createJournal(payload);
      }
      setForm(emptyForm());
      await load();
    } catch (err) {
      setError(err.response?.data?.detail || t("journal.saveError"));
    } finally {
      setSaving(false);
    }
  };

  const edit = (entry) => {
    setForm({
      id: entry.id,
      date: entry.date,
      title: entry.title,
      category: entry.category,
      notes: entry.notes || "",
    });
    window.scrollTo({ top: 0, behavior: "smooth" });
  };

  const remove = async (entry) => {
    if (!window.confirm(t("journal.deleteConfirm"))) return;
    setError("");
    try {
      await astrologyService.deleteJournal(entry.id);
      await load();
    } catch (err) {
      setError(err.response?.data?.detail || t("journal.deleteError"));
    }
  };

  if (!selectedProfile) return null;

  const dashaText = (d) => (d && d.maha ? d.maha + (d.bhukti ? `/${d.bhukti}` : "") : null);

  return (
    <div className="dashboard-container mandala-bg">
      <PageHeader
        icon={<BookText size={24} />}
        title={t("journal.title")}
        subtitle={t("journal.subtitle")}
        accent="terracotta"
      />
      <main id="page-content" className="page-main">
        <div className="dashboard-content">
          <ProfileBanner profile={selectedProfile} />
          <p className="card-note">{t("journal.intro")}</p>

          <ErrorBanner message={error} />

          {/* Editor */}
          <Card
            title={form.id ? t("journal.editTitle") : t("journal.addTitle")}
            icon={<Plus size={22} />}
            accent="terracotta"
          >
            <form className="jrn-form" onSubmit={save}>
              <div className="jrn-form__row">
                <label className="jrn-field">
                  <span>{t("journal.fieldDate")}</span>
                  <input
                    type="date"
                    value={form.date}
                    onChange={(e) => setForm({ ...form, date: e.target.value })}
                    required
                  />
                </label>
                <label className="jrn-field">
                  <span>{t("journal.fieldCategory")}</span>
                  <select
                    value={form.category}
                    onChange={(e) => setForm({ ...form, category: e.target.value })}
                  >
                    {CATEGORIES.map((c) => (
                      <option key={c} value={c}>
                        {t(`journal.cat.${c}`)}
                      </option>
                    ))}
                  </select>
                </label>
              </div>
              <label className="jrn-field">
                <span>{t("journal.fieldTitle")}</span>
                <input
                  type="text"
                  value={form.title}
                  placeholder={t("journal.titlePlaceholder")}
                  onChange={(e) => setForm({ ...form, title: e.target.value })}
                  required
                />
              </label>
              <label className="jrn-field">
                <span>{t("journal.fieldNotes")}</span>
                <textarea
                  rows={3}
                  value={form.notes}
                  placeholder={t("journal.notesPlaceholder")}
                  onChange={(e) => setForm({ ...form, notes: e.target.value })}
                />
              </label>
              <div className="jrn-form__actions">
                {form.id && (
                  <button
                    type="button"
                    className="ui-btn ui-btn--ghost"
                    onClick={() => setForm(emptyForm())}
                  >
                    {t("journal.cancel")}
                  </button>
                )}
                <button type="submit" className="ui-btn" disabled={saving}>
                  {saving ? t("journal.saving") : t("journal.save")}
                </button>
              </div>
            </form>
          </Card>

          {patterns && patterns.entries_used > 0 && (
            <Card
              title={t("journal.patterns.title")}
              icon={<BarChart3 size={22} />}
              accent="terracotta"
              className="mt-xl"
            >
              <p className="card-note">{t("journal.patterns.intro")}</p>
              <div className="jrn-patterns">
                {[
                  ["by_dasha_period", "byDasha"],
                  ["by_saturn_house_from_moon", "bySaturn"],
                  ["by_jupiter_house_from_lagna", "byJupiter"],
                ].map(([key, label]) => (
                  <div key={key} className="jrn-patterns__group">
                    <h3 className="jrn-patterns__head">{t(`journal.patterns.${label}`)}</h3>
                    <ul>
                      {patterns[key].slice(0, 6).map((g) => (
                        <li key={g.key}>
                          <b>
                            {key === "by_dasha_period"
                              ? String(g.key)
                                  .split("/")
                                  .map((l) => ln(l, "graha"))
                                  .join("/")
                              : t("journal.patterns.house", { count: g.key, ordinal: true })}
                          </b>{" "}
                          · {t("journal.patterns.events", { count: g.count })} (
                          {Object.entries(g.categories)
                            .map(([c, n]) => `${t(`journal.cat.${c}`)} ${n}`)
                            .join(", ")}
                          )
                        </li>
                      ))}
                    </ul>
                  </div>
                ))}
              </div>
              <p className="card-note">
                {patterns.entries_used < 8
                  ? t("journal.patterns.tooFew")
                  : t("journal.patterns.caution")}
              </p>
            </Card>
          )}

          {/* Timeline list */}
          <div className="mt-xl">
            {loading ? (
              <Card>
                <LoadingState message={t("journal.loading")} />
              </Card>
            ) : entries.length === 0 ? (
              <p className="card-note">{t("journal.empty")}</p>
            ) : (
              <div className="jrn-list">
                {entries.map((e) => (
                  <div className="jrn-entry" key={e.id}>
                    <div className="jrn-entry__date">{fmt(e.date, locale)}</div>
                    <div className="jrn-entry__body">
                      <div className="jrn-entry__top">
                        <span className={`jrn-cat jrn-cat--${e.category}`}>
                          {t(`journal.cat.${e.category}`)}
                        </span>
                        <span className="jrn-entry__title">{e.title}</span>
                      </div>
                      {e.notes && <p className="jrn-entry__notes">{e.notes}</p>}
                      {dashaText(e.dasha) && (
                        <div className="jrn-entry__dasha">
                          <Clock size={14} />
                          {t("journal.running", { dasha: dashaText(e.dasha) })}
                        </div>
                      )}
                    </div>
                    <div className="jrn-entry__actions">
                      <button
                        className="jrn-icon-btn"
                        onClick={() => edit(e)}
                        aria-label={t("journal.edit")}
                      >
                        <Pencil size={16} />
                      </button>
                      <button
                        className="jrn-icon-btn jrn-icon-btn--danger"
                        onClick={() => remove(e)}
                        aria-label={t("journal.delete")}
                      >
                        <Trash2 size={16} />
                      </button>
                    </div>
                  </div>
                ))}
              </div>
            )}
          </div>
        </div>
      </main>
    </div>
  );
};

export default JournalPage;
