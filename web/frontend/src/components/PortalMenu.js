import React, { useLayoutEffect, useState } from "react";
import { createPortal } from "react-dom";

/**
 * A dropdown menu rendered in a portal on document.body with fixed positioning,
 * anchored to a trigger element. This escapes every ancestor stacking context /
 * overflow on the page (the chart cards below the header create stacking
 * contexts via their fade-in transform, which otherwise hide an in-flow menu).
 * Auto-flips above the anchor when there isn't room below.
 *
 * role: "menu" for a list of actions (Export), "dialog" for a small panel of
 * information with a button in it (the profile chip's popover).
 */
export const PortalMenu = ({
  anchorRef,
  open,
  onClose,
  align = "left",
  width = 220,
  role = "menu",
  label,
  className = "",
  children,
}) => {
  const [pos, setPos] = useState(null);

  useLayoutEffect(() => {
    if (!open || !anchorRef.current) {
      setPos(null);
      return;
    }
    const place = () => {
      const r = anchorRef.current.getBoundingClientRect();
      const openUp = window.innerHeight - r.bottom < 300;
      setPos({
        left: Math.max(8, align === "right" ? r.right - width : r.left),
        top: openUp ? undefined : r.bottom + 4,
        bottom: openUp ? window.innerHeight - r.top + 4 : undefined,
      });
    };
    place();
    window.addEventListener("resize", place);
    window.addEventListener("scroll", place, true);
    return () => {
      window.removeEventListener("resize", place);
      window.removeEventListener("scroll", place, true);
    };
  }, [open, align, width, anchorRef]);

  // Escape closes it, as every popover should.
  useLayoutEffect(() => {
    if (!open) return undefined;
    const onKey = (e) => {
      if (e.key === "Escape") onClose();
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [open, onClose]);

  if (!open || !pos) return null;
  return createPortal(
    <>
      {/* Closes the menu on an outside click; the menu itself is the control. */}
      {/* eslint-disable-next-line jsx-a11y/no-noninteractive-element-interactions, jsx-a11y/click-events-have-key-events */}
      <div className="menu-backdrop" onClick={onClose} aria-hidden="true" />
      <div
        className={`portal-menu ${className}`.trim()}
        role={role}
        aria-label={label}
        style={{ top: pos.top, bottom: pos.bottom, left: pos.left, minWidth: width }}
      >
        {children}
      </div>
    </>,
    document.body
  );
};

export default PortalMenu;
