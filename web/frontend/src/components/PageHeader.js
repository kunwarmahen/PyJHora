import React from "react";
import { useNavigate } from "react-router-dom";
import { useTranslation } from "react-i18next";
import { ArrowLeft } from "lucide-react";
import { NavDrawer } from "./NavDrawer";
import { AdvancedNotice } from "./AdvancedOnly";
import { ProfileChip } from "./ProfileChip";
import { useProfile } from "../contexts/ProfileContext";
import { AiActivityPill } from "./AiActivity";
import { HubNav } from "./HubNav";
import { PageHint } from "./PageHint";
import "../styles/Shared.css";

/**
 * Shared page navbar: optional back button, an accent icon, a title + subtitle,
 * and an optional `right` slot. Replaces the inline-styled <nav> copy-pasted
 * across BirthChart / Dhasa / Transit / Compatibility / Ask.
 *
 * accent: "saffron" | "indigo" | "terracotta" | "gold"
 * showProfile: the active-chart chip (§94). On by default; pages that aren't
 * about the selected chart (Settings, Help, Compatibility's two people, the
 * chart of the moment…) turn it off.
 *
 * Kept deliberately short: [page actions] [AI pill — only while working]
 * [chart chip] [☰]. Help, theme, Settings and Logout live in the drawer.
 */
export const PageHeader = ({
  icon,
  title,
  subtitle,
  accent = "saffron",
  backTo = "/dashboard",
  right,
  showProfile = true,
}) => {
  const navigate = useNavigate();
  const { t } = useTranslation();
  const { selectedProfile } = useProfile();
  return (
    <>
      {/* Bypass block (WCAG 2.4.1). The drawer behind the hamburger is ~40
          entries; without this a keyboard or screen-reader user walks all of it
          on every page. `.skip-link` is off-screen until focused. The target is
          the <main> each page wraps its content in. */}
      <a className="skip-link" href="#page-content">
        {t("common.skipToContent")}
      </a>
      <header className="navbar" role="banner">
        <div className="navbar-brand">
          {backTo && (
            <button type="button" className="page-back-btn" onClick={() => navigate(backTo)}>
              <ArrowLeft size={20} />
              <span>{t("common.back")}</span>
            </button>
          )}
          <div className="page-header-title">
            {icon && <div className={`page-header-icon page-header-icon--${accent}`}>{icon}</div>}
            <div>
              <h1>{title}</h1>
              {subtitle && <p>{subtitle}</p>}
            </div>
          </div>
        </div>
        <div className="nav-right">
          {right}
          {/* What the AI is writing for you, from any page — a question left
              mid-answer is otherwise invisible until it's saved. */}
          <AiActivityPill />
          {/* Whose chart this is — replaced the full-width profile banner. */}
          {showProfile && <ProfileChip profile={selectedProfile} />}
          <NavDrawer />
        </div>
      </header>
      {/* The hub's section strip (§79) — the other pages that are part of the
          same idea. Rendered here so no member page has to remember it. */}
      <HubNav />
      {/* "What am I looking at?" on a newcomer's first visit (§76.5). */}
      <PageHint />
      {/* One mount point covers every feature page: PageHeader is on all of
          them, and the notice renders itself only on an advanced route reached
          while in Essentials mode. */}
      <AdvancedNotice />
    </>
  );
};

export default PageHeader;
