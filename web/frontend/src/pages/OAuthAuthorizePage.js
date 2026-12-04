/**
 * "Connect an app" — the OAuth authorization page for the hosted MCP endpoint
 * (§92). An AI app (Gemini, claude.ai, ChatGPT…) sends the browser here; the
 * user signs in if needed, sees which app is asking and where it will send them,
 * picks the profiles it may read, and approves or declines.
 *
 * The backend does the deciding: `check` validates the request (an unknown app
 * or an unregistered redirect is shown as an error here, never redirected to),
 * and `decision` mints the one-time code and returns the URL to go to next.
 * What the app finally receives is an ordinary API token, listed under
 * Settings → API access, where it can be narrowed or revoked.
 */
import React, { useEffect, useMemo, useRef, useState } from "react";
import { useNavigate } from "react-router-dom";
import { useTranslation } from "react-i18next";
import { AlertCircle, ShieldCheck } from "lucide-react";
import { useAuth } from "../contexts/AuthContext";
import { useProfile } from "../contexts/ProfileContext";
import ApiProfileScope from "../components/ApiProfileScope";
import { oauthService } from "../services/api";
import { SITE_TITLE } from "../config/branding";
import "../styles/Auth.css";
import "../styles/Settings.css";

const errorText = (err, fallback) => err?.response?.data?.detail || err?.message || fallback;

export const OAuthAuthorizePage = () => {
  const { t } = useTranslation();
  const navigate = useNavigate();
  const { user, isLoading } = useAuth();
  const { profiles, loadProfiles } = useProfile();
  const params = useMemo(() => Object.fromEntries(new URLSearchParams(window.location.search)), []);
  const [check, setCheck] = useState(null);
  const [checkError, setCheckError] = useState("");
  const [scope, setScope] = useState(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const loadedFor = useRef(null);

  useEffect(() => {
    let cancelled = false;
    oauthService
      .check(params)
      .then((res) => {
        if (cancelled) return;
        const data = res.data || {};
        // A recoverable error goes straight back to the app, as OAuth expects.
        if (!data.ok && !data.fatal && data.redirect) {
          window.location.assign(data.redirect);
          return;
        }
        setCheck(data);
      })
      .catch((err) => !cancelled && setCheckError(errorText(err, t("oauth.checkFailed"))));
    return () => {
      cancelled = true;
    };
  }, [params, t]);

  // The profile picker needs the list; load it once per signed-in user.
  useEffect(() => {
    if (!user || loadedFor.current === user.username) return;
    loadedFor.current = user.username;
    Promise.resolve(loadProfiles?.()).catch(() => {});
  }, [user, loadProfiles]);

  const signIn = () =>
    navigate("/login", {
      state: { returnTo: window.location.pathname + window.location.search },
    });

  const decide = async (approve) => {
    setBusy(true);
    setError("");
    try {
      const res = await oauthService.decide(params, approve, scope);
      window.location.assign(res.data.redirect);
    } catch (err) {
      setError(errorText(err, t("oauth.decisionFailed")));
      setBusy(false);
    }
  };

  const body = () => {
    if (checkError) {
      return (
        <div className="error-message" role="alert">
          <AlertCircle size={16} />
          <span>{checkError}</span>
        </div>
      );
    }
    if (!check || isLoading) return <p className="auth-note">{t("oauth.checking")}</p>;
    if (!check.ok) {
      return (
        <div className="error-message" role="alert">
          <AlertCircle size={16} />
          <span>
            {t("oauth.badRequest")} {check.error_description}
          </span>
        </div>
      );
    }
    if (!user) {
      return (
        <>
          <p>{t("oauth.signInFirst", { app: check.client_name })}</p>
          <button type="button" className="submit-btn" onClick={signIn}>
            {t("oauth.signIn")}
          </button>
        </>
      );
    }
    return (
      <>
        <p>
          <strong>{check.client_name}</strong> {t("oauth.wantsAccess", { site: SITE_TITLE })}
        </p>
        <ul className="oauth-facts">
          <li>{t("oauth.factReadOnly")}</li>
          <li>{t("oauth.factPrivacy")}</li>
          <li>{t("oauth.factRevoke")}</li>
        </ul>
        <p className="auth-note">
          {t("oauth.sendsTo")} <code>{check.redirect_host}</code>
          {!check.verified_client && <> — {t("oauth.unverified")}</>}
        </p>
        <ApiProfileScope name="oauth-scope" value={scope} onChange={setScope} profiles={profiles} />
        {error && (
          <div className="error-message" role="alert">
            <AlertCircle size={16} />
            <span>{error}</span>
          </div>
        )}
        <button
          type="button"
          className="submit-btn"
          onClick={() => decide(true)}
          disabled={busy || (scope !== null && scope.length === 0)}
        >
          {busy ? t("oauth.connecting") : t("oauth.allow")}
        </button>
        <p className="auth-link">
          <button
            type="button"
            className="oauth-deny"
            onClick={() => decide(false)}
            disabled={busy}
          >
            {t("oauth.deny")}
          </button>
        </p>
        <p className="auth-note">{t("oauth.signedInAs", { name: user.name || user.username })}</p>
      </>
    );
  };

  return (
    <main className="auth-container">
      <div className="auth-card">
        <h1>
          <ShieldCheck size={28} aria-hidden="true" /> {t("oauth.title")}
        </h1>
        <p className="subtitle">{SITE_TITLE}</p>
        {body()}
      </div>
    </main>
  );
};

export default OAuthAuthorizePage;
