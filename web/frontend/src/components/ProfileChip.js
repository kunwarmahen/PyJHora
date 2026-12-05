import React, { useCallback, useRef, useState } from "react";
import { useNavigate } from "react-router-dom";
import { useTranslation } from "react-i18next";
import { User, ChevronDown, Star } from "lucide-react";
import { PortalMenu } from "./PortalMenu";
import { formatDate, orDash } from "../utils/format";
import { returnHere } from "../utils/returnTo";
import { useProfile } from "../contexts/ProfileContext";
import { profileInitial } from "../utils/profileInitial";

/**
 * The active chart, as a chip in the navbar. It replaced the full-width
 * profile banner that sat under the header on every chart page: that took
 * ~85px of height to say one thing, whose chart this is. The birth details and
 * "Change Chart" are one click away in the popover.
 *
 * With more than one profile in the account the avatar shows the profile's
 * first letter instead of the generic person icon (§94a), so you can tell at a
 * glance whose chart you're on. With one profile there is nothing to tell
 * apart, and the icon stays.
 *
 * onChangeProfile: optional override (Dashboard clears the profile first;
 * every other page just goes to the picker and comes back).
 */
export const ProfileChip = ({ profile, onChangeProfile, changeIcon }) => {
  const navigate = useNavigate();
  const { t } = useTranslation();
  const anchorRef = useRef(null);
  const [open, setOpen] = useState(false);
  const { profiles } = useProfile();
  const close = useCallback(() => setOpen(false), []);
  if (!profile) return null;

  const details = profile.birth_details || {};
  const initial = (profiles?.length || 0) > 1 ? profileInitial(profile.profile_name) : "";
  const avatar = (size) =>
    initial ? <span className="profile-chip__initial">{initial}</span> : <User size={size} />;
  const handleChange = () => {
    setOpen(false);
    if (onChangeProfile) onChangeProfile();
    else navigate("/profile-selection", returnHere());
  };

  return (
    <>
      <button
        type="button"
        ref={anchorRef}
        className="profile-chip"
        onClick={() => setOpen((v) => !v)}
        aria-haspopup="dialog"
        aria-expanded={open}
        aria-label={t("profileChip.label", { name: profile.profile_name })}
        title={t("profileChip.label", { name: profile.profile_name })}
      >
        <span className="profile-chip__avatar" aria-hidden="true">
          {avatar(14)}
        </span>
        <span className="profile-chip__name">{profile.profile_name}</span>
        <ChevronDown size={14} className="profile-chip__caret" aria-hidden="true" />
      </button>
      <PortalMenu
        anchorRef={anchorRef}
        open={open}
        onClose={close}
        align="right"
        width={260}
        role="dialog"
        label={t("profileChip.label", { name: profile.profile_name })}
        className="profile-chip__panel"
      >
        <div className="profile-chip__head">
          <span className="profile-chip__avatar profile-chip__avatar--lg" aria-hidden="true">
            {avatar(20)}
          </span>
          <div className="profile-chip__who">
            <strong>{profile.profile_name}</strong>
            <span>{details.name || t("common.anonymous")}</span>
          </div>
        </div>
        <dl className="profile-chip__facts">
          <dt>{t("common.dateOfBirth")}</dt>
          <dd>{formatDate(details.dob)}</dd>
          <dt>{t("common.timeOfBirth")}</dt>
          <dd>{orDash(details.tob)}</dd>
          <dt>{t("common.place")}</dt>
          <dd>{orDash(details.place)}</dd>
        </dl>
        <button type="button" className="profile-chip__change" onClick={handleChange}>
          {changeIcon || <Star size={15} />}
          <span>{t("common.changeChart")}</span>
        </button>
      </PortalMenu>
    </>
  );
};

export default ProfileChip;
