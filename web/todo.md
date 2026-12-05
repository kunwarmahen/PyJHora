# PyJHora Web — Modernization & Feature Plan

> **Reading note (2026-07-16).** This file is a **living plan + build log**: entries
> describe the code as it stood when they were written, so older ones name files
> that have since moved. The §4 backend split (see `improvements-2026-07.md`) was a
> pure file move — behaviour is unchanged, only locations:
> - `backend/astrology.py` → the **`backend/astrology/`** package (`engine.py` +
>   14 `compute_*.py` mixins + `core.py`); `AstrologyCompute` and the import
>   surface are identical, so every code reference below still resolves.
> - `backend/main.py` → app wiring only; the ~160 handlers are in **`backend/routes/*`**,
>   request models in **`backend/models.py`**, shared helpers in **`backend/deps.py`**.
> - `backend/llm_service.py` → keeps the tool loop; provider adapters are in
>   **`backend/llm/providers/*`** and all `_build_*_prompt` + `_render_context_block`
>   in **`backend/llm/prompts.py`**.
>
> The "Status: planning" line below is likewise historical — nearly everything here
> has since shipped (§1–§26 plus the whole of `improvements-2026-07.md`).

## Open work — start here (index kept current, §79.4)

This file is ~8,000 lines because it is the **build log**: code comments cite its section
numbers (`todo.md §52`), so finished sections stay where they are. What is still open:

| § | Item | Status |
|---|---|---|
| §85.1 | Owner calls: Manglik alignment ✅ done (§86) · Hindi typo `म्रृगशीर्षा` (parked) · Vite (parked) | ⏸ parked |
| §85.2 | Translation: Hindi UI + Help + compat verdict ✅ done (§88). Left: raja-yoga/panchanga/koota names (English by design), Sanskrit (deferred) | P2 |
| §85.3 | Product follow-ups: upstream Pitru bug report, AI-reading check of the new Topic Reading topics | P2 |
| §85.4 | Upkeep: re-record harness fixtures on payload changes; re-run dosha prevalence on any rule change | ongoing |
| §85.5 | Hardening, only if conditions change: Redis rate limit, Cloudflare-only forwarded IPs, beacon dedupe (zero-coordinate fallback ✅ §89; conditions re-checked 2026-10-06: one worker, tunnel-only origin, owner not changing the deployment) | P3 |

§82 (collected 2026-10-06) was worked through in §83–§84; §85 is what remains.

Product docs are in [`docs/`](docs/) — start at [`README.md`](README.md). A ready-to-paste prompt for
picking this list up in a fresh session is [`docs/NEXT_WORK_PROMPT.md`](docs/NEXT_WORK_PROMPT.md).

---

Status: planning. No app code changed yet. Direction agreed: **Refined Vedic** —
keep the spiritual/Indian-astrology identity, but calm it down (drop rotating
mandala / glow-pulse / gradient-text-everywhere), give it real typographic
hierarchy, make it mobile-first, and clean up the code.

Legend: **P0** = correctness/blocking, **P1** = high value, **P2** = nice to have.
🔴 = **still open / not done** (spot-marker for the owner — every unchecked item carries it).

---

## Standing rule — a change isn't done until the Help/FAQ says so

**Every implementation ends with a pass over the Help / FAQ.** Not only new pages:
a renamed tab, a moved control, a changed default, a capability that now answers a
question it couldn't before — each one dates an answer that a beginner is still
reading as current. A stale FAQ is worse than a missing one, because it is trusted.

The mechanics (also row 9 of the `wire-a-feature` skill, which the checklist walks
in full):

- `frontend/src/config/help.js` — the outline: one `{ id }` in the right section,
  with `to: "/where"` when the answer has somewhere to send the reader.
- `en.json` — `help.q.<id>` + `help.a.<id>`. hi/sa fall back to English until
  translated, so English alone is enough to ship.
- `help.test.js` fails on a half-added entry, so a blank accordion row can't reach
  the user — but nothing fails when an *existing* answer quietly goes out of date.
  That part is the author's job, and it is the part that actually rots.
- A new **page** also needs its `feat*` tour entry, or its "?" lands nowhere.

Write it for someone who has never read a chart: no assumed jargon, and every term
that has to appear explained where it appears. If a change genuinely needs no FAQ
edit, say so in that change's todo section ("Help/FAQ: n/a — <reason>") rather than
leaving it unmentioned; an unstated skip and a forgotten one look identical later.

---

## 1. Bugs & correctness (P0 — fix first)

- [x] **(P1) Notifications — digest email "never came" & push shows "unavailable"** (owner report
      2026-07-04): two independent, environmental causes, each with a fix:
      - **Email.** SMTP + the digest pipeline both work (verified end-to-end: `send_digest_for_user`
        returns `email:True`). The *scheduled* mail never fired because `scheduler.py` only sent when
        the local hour *exactly* equalled the preferred hour (7am IST) **and** the process happened to
        be running during that single hour — a restart/downtime skipped the whole day. FIXED
        2026-07-04: send at **or after** the preferred hour (`local.hour >= hour`), still once-per-day
        via the atomic `last_sent_date` claim, so a missed hour is delivered later the same day.
        (The "Send me a test now" button was and is the immediate path.)
      - **Browser push.** Server VAPID keys *are* configured; the badge reads "unavailable" because
        the app was opened over a plain-HTTP LAN hostname (`http://…:3000`). Service Workers + Push
        only exist in a **secure context** (HTTPS or `http://localhost`) — a browser rule, unfixable
        in JS. FIXED 2026-07-04 (UX): `push.js` gains `pushUnavailableReason()` (`isSecureContext`
        check), and Settings → Notifications now shows a tooltip + hint distinguishing the three cases
        (server not configured / insecure page / unsupported browser) instead of a bare "unavailable".
        To actually enable push: serve over HTTPS or use `localhost`. README + `.env.example` document
        the secure-context requirement.
- [x] **(P1) Today / Daily Digest — label/value run together** (owner report 2026-07-03):
      the panchanga & dasha detail rows rendered "TithiKrishna Tritiya", "MahadashaRahu" etc —
      the shared `.kv-label`/`.kv-value` spans had no separator/layout (the inline pattern elsewhere
      bakes a `": "` into the label text). FIXED 2026-07-03: the digest detail-lists now use a
      `.digest-details` flex layout (label left, value right) in `Dashboard.css`, so pairs are spaced
      cleanly on the Today, panchanga, dasha and transit-ingress rows.
- [x] **Wrong ayanamsa (planets one house off vs JHora).** FIXED 2026-06-27 (default set
      to `LAHIRI`), REVISED 2026-06-28: the real JHora default is **True Chitra Paksha**
      ("Spica in middle of Chitra always" = swe `TRUE_CITRA`), not traditional Lahiri.
      PyJHora defaults to `TRUE_PUSHYA`. Backend + frontend defaults are now `TRUE_CITRA`,
      which matches a verified JHora chart to ~0.02 arc-min on every body. Traditional
      Lahiri differs by only ~1', but that flips a body sitting on a navamsa/varga cusp
      (e.g. this chart's Sun at Taurus ~20°00' → Gemini vs Cancer navamsa).
- [x] **User-selectable ayanamsa.** DONE 2026-06-28: backend `calculate_birth_chart`
      takes an `ayanamsa` arg (default Lahiri) + resets after each request so endpoints
      don't leak; `GET /api/astrology/ayanamsas` lists the curated options; Birth Chart
      page has a dropdown (Lahiri/True Chitra/KP/Raman/Yukteshwar/True Pushya/Fagan),
      persisted in localStorage, refetches on change. FOLLOW-UP: thread the selected
      ayanamsa through the Dasha/Compatibility pages too (they currently use Lahiri).
- [x] **North Indian chart clutter.** FIXED 2026-06-27: crowded houses now use a
      compact one-line-per-planet layout (name + inline degree) with adaptive
      spacing/size, instead of two stacked lines that overflowed the triangles.
- [x] **Timezone hardcoded to IST.** ~~`/api/astrology/birth-chart` passes `tz=5.5`~~
      FIXED 2026-06-27: birth-chart, predict, and compatibility-analysis now pass the
      profile's `timezone` (compute layer falls back to 5.5 only when it's None).
      Audited all endpoints — horoscope/doshas/yogas/dhasa/transit/ask already correct.
- [x] **Navamsa (D9) never rendered.** FIXED 2026-06-27: backend now returns D9 with
      1-based `house` + a `d9_lagna`; `NorthIndianChart` is reusable (`planets`/`lagna`/
      `title` props); Birth Chart page renders both Rasi (D1) and Navamsa (D9).
- [x] **Hover sign-name uses raw DOM `setAttribute`.** FIXED 2026-06-27: replaced with
      React `useState` (`hoveredHouse`); added tap-to-toggle for touch devices.
- [x] **Lat/Long required even after LocationSearch.** FIXED 2026-06-27: LocationSearch
      is now the source of truth; manual lat/long/timezone moved into a collapsible
      "Advanced" override and are no longer `required`. Save validates that coordinates
      exist (from search or manual override).
- [x] **`search_location` was a stub → LocationSearch broken.** FIXED 2026-06-28:
      `AstrologyCompute.search_location` returned `{"error": "Not implemented yet"}`,
      so `/api/location/search` (which indexes `result[0..3]`) 500'd on every query.
      Implemented it with geopy Nominatim (OpenStreetMap) for coordinates +
      timezonefinder for the UTC offset (both already PyJHora deps); returns
      `[display_name, lat, lon, tz]` or `None` (→ friendly "not found"). Verified
      Chennai/Mumbai/NYC/London/Tokyo resolve with correct tz. NOTE: tz reflects the
      place's *current* DST rules — fine for picking a location, a known limitation for
      historical births (the app stores a single tz offset anyway).
- [x] **Date/field robustness.** DONE 2026-06-27: added `src/utils/format.js`
      (`formatDate`, `orDash`) and routed all `dob.split('T')[0]` renders + raw
      `tob`/`place` through them across Dashboard, ProfileSelection, BirthChart,
      AskAstrologer, Compatibility (DhasaPage already had a safe local `formatDate`).
      Missing values now show "—" instead of crashing on `.split` of undefined.
- [x] **Docker can't import PyJHora.** FIXED 2026-06-28: the backend build context is now
      the **repo root** (`web/docker-compose.yml`: `context: ..`, `dockerfile:
      web/backend/Dockerfile`) so the image can vendor the PyJHora library. The Dockerfile
      `COPY src /src` lands it exactly where `astrology.py`'s `../../src` import resolves
      inside the container (`/app/../../src` → `/src`), so `from jhora...` works with zero
      code changes. Added a repo-root `.dockerignore` (excludes the ~712MB `.git`,
      node_modules, venvs, `*.log`, `.env`) to keep the context lean. VERIFIED with podman:
      image builds, container imports jhora (`PYJHORA_AVAILABLE: True`), computes a chart,
      and `/health` returns `pyjhora_available:true` (run on an isolated port against the
      host Mongo). The build also surfaced a **dependency conflict** that only bit on a
      clean install: `pymongo==4.6.0` vs `motor==3.7.1` (needs pymongo>=4.9) — bumped
      `requirements.txt` to `pymongo==4.15.4` (the version the working venv already had).
- [x] **Bump PyJHora to latest (4.8.7).** DONE 2026-06-27: overlaid upstream `src/` +
      `pyproject.toml` (we had zero local `src/` edits, so no conflicts). Verified the
      backend imports it and computes Rasi/D9/dashas correctly with the right timezone.
      Updated `web/backend/requirements.txt` with the actual PyJHora runtime deps; left
      root `requirements.txt` as-is (already complete and newer than upstream's, which
      is missing pandas/Pillow/pyephem that the code still imports).
- [x] **Remove committed artifacts.** DONE 2026-06-27: deleted `backend.log` (also
      already gitignored), dead `backend/astrology_fixed.py`, and `ChartTestPage.js`
      + its `/chart-test` route/import. Stale div-based CSS in `NorthIndianChart.css`
      replaced with the SVG card styles actually in use.

- [x] **Rahu/Ketu off by one house in vargas vs JHora.** FIXED 2026-06-28: PyJHora
      defaults to TRUE nodes; Jagannatha Hora defaults to MEAN. The ~1.6° true/mean gap
      is invisible in wide D1 signs but straddles a 3° Dasamsa (D10) cusp, flipping
      Rahu/Ketu one house off (slower planets unaffected). Backend now calls
      `drik.set_planet_list(set_rahu_ketu_as_true_nodes=False)` once at import to match
      JHora. (Aligns nodes everywhere, same spirit as the Lahiri ayanamsa default.)

## 2. Code quality / refactor (P1)

- [x] **Health endpoint 500.** FIXED 2026-06-27: `/health` read `AstrologyCompute.PYJHORA_AVAILABLE`
      but the flag was module-level only → AttributeError → 500. Exposed it as a class
      attribute. Verified `/health` now returns 200 with `pyjhora_available: true`.
- [x] **Kill inline styles.** Phase 1 (2026-06-28) removed the copy-pasted inline-styled
      navbars + profile banners + error blocks via shared components. BROAD SWEEP DONE
      2026-06-30: added a "Page-level shared utilities" section to `Shared.css`
      (`.page-controls`/`.controls-group`/`.control-input`/`.control-btn`, the North/South
      `.chart-toggle`, `.stepper`, `.info-pills`/`.info-pill`, `.chart-grid`/`.card-grid`,
      light `.data-table`, `.detail-list`, `.form-select`, `.ai-panel` (+`.ui-btn--ai`),
      `.score-box`/`.koota-*`/`.compat-person*`, `.kv-label`/`.kv-value`, `.card-intro`/
      `.card-note`/`.readonly-banner`, `.fade-in`, `.mt-xl`, `.ui-card--pad-lg`/`--flush`,
      `.ui-card-header--sm`, and text/weight helpers) plus page-specific classes in
      `Dashboard.css` (nakshatra cards, dhasa tree/badges/current-period, compat). Converted
      pages off inline styles: Transit 51→3, BirthChart 40→1, Compatibility 49→3, Dhasa
      44→14, Sarvatobhadra 38→26, Compare 13→4, Advanced 10→1, SharedChart 3→1, and
      **AskAstrologer 99→13** — the dense modal/tool-trace/settings clusters were swept in a
      follow-up pass (2026-06-30): TraceNode timeline (`.trace-node*`), tool-call pills + trace
      panel (`.tool-pill*`/`.tool-trace-*`/`.trace-*`), settings cards/toggles (`.ask-card*`/
      `.ask-toggle-btn`/`.ask-grid`/`.ask-warning`/`.ask-link-btn`/`.ask-viewdata-btn`), the
      history panel (`.history-*`, reusing `.ui-card`), the chat area/error banner/info button,
      and BOTH modals onto shared `.modal-overlay`/`.modal-panel`/`.modal-header`/`.modal-title`/
      `.modal-close`/`.modal-body` (+ info-modal inner blocks), plus staggered `.fade-in--d2/d4/d6`.
      App-wide ~398→~95 `style={{}}` sites removed (~300). What REMAINS inline is intentional:
      genuinely **data-driven** styles (Dhasa per-level `--lvl-accent`/avatar, the TraceNode dot
      colour, PortalMenu positioning, Sarvatobhadra chakra-cell colours, Ashtakavarga heatmap
      tint, Learn progress-bar widths, Dashboard per-feature gradient, comparison-match
      highlight), **lucide icon colour props**, and trivial one-off single-property overrides
      (a font-size/margin layered on a utility class). Hover effects that were JS
      `onMouseOver/onMouseOut` handlers are now CSS `:hover`. Lint clean, prod build green
      throughout. See also the shared chat component below (TransitChat + AskAstrologer now
      share `components/chat/*`).
- [x] **Shared `<PageHeader>` / `<ProfileBanner>`.** DONE 2026-06-28: extracted the
      copy-pasted navbar (back button + accent icon + title/subtitle) into
      `components/PageHeader.js` (accent variants: saffron/indigo/terracotta/gold) and the
      profile banner into `components/ProfileBanner.js` (renders nothing without a profile;
      optional `actions` slot for the Ask page's New Chat/History/Export/Keys group, and
      `onChangeProfile`/`changeIcon` for Dashboard's clear-then-navigate). Rolled across
      Dashboard, BirthChart, Dhasa, Transit, Compatibility, Ask. (No separate `<AppLayout>`/
      `<Navbar>` — `PageHeader` + the existing `.dashboard-container`/`.dashboard-content`
      cover it; Dashboard keeps its own brand+logout navbar.)
- [x] **Shared primitives.** DONE 2026-06-28: `<ErrorBanner>`, `<LoadingState>`, plus
      `<Card>`/`<Button>`/`<DataField>` (`components/*.js`, `ui-*` classes in `Shared.css`)
      in the saffron Vedic style with accent variants. Full-page spinner blocks on
      BirthChart/Transit/Dhasa/Compatibility now render `<Card><LoadingState/></Card>`;
      BirthChart's "Chart Details" rebuilt as `<Card>` + `<DataField>` grid (~140 inline-
      style lines removed) as the exemplar. `<Button>` is available but not yet adopted
      everywhere. Remaining: route the rest of the per-page loading/content blocks through
      these (incremental).
- [x] Centralize the planet/rasi constants — `src/constants/jyotish.js` (PLANET_ABBR,
      RASI_NAMES, RASI_ABBR); used by both chart components. (2026-06-27)
- [x] Add an ESLint/Prettier pass. DONE 2026-06-28: added `prettier` (devDep) +
      `.prettierrc`/`.prettierignore`, `lint`/`format`/`format:check` npm scripts, and ran
      prettier over all of `src/` (also cleared a pre-existing `no-useless-concat`). CI=true
      build (warnings-as-errors) passes. Vite migration still noted as a future option.
- [x] Add a `.env.example`-driven config check so a missing API base URL fails loudly.
      DONE 2026-06-28: `api.js` throws at startup in production builds when
      `REACT_APP_API_URL` is unset (was a silent localhost fallback → confusing CORS
      errors); warns in dev. Documented both vars in `web/frontend/.env.example`.

## 3. Visual redesign (P1) — REVERTED, keep the original look

**Decision 2026-06-27:** the "Jyotisha Ledger" redesign (indigo/brass/parchment, then a
warm-saffron variant) was built on the Birth Chart page + Dashboard, but the owner
preferred the **original saffron/cream Vedic design** (the look still on the Dasha,
Compatibility, etc. pages). Reverted Dashboard + Birth Chart to the original; deleted
the ledger design system (`ledger.css`, `LedgerLayout.js`, `GrahaTable.js`, preview HTML).

**Kept from the effort (functional, look-agnostic):**
- Timezone bug fix, /health fix, PyJHora 4.8.7, backend requirements (all backend).
- Navamsa (D9) chart now rendered alongside Rasi on Birth Chart — in the original style.
- `NorthIndianChart` is reusable (props for D9) with React-state hover (no raw DOM);
  colors reverted to the original saffron/indigo.
- Profile form: LocationSearch is source of truth, lat/long/tz an optional override.
- Dead code removed (ChartTestPage, astrology_fixed.py).

**If the design is revisited later:** the original `App.css` token system is the basis;
do incremental cleanups (kill inline styles, shared navbar) WITHOUT changing the visual
identity. Don't reintroduce a wholesale new theme unless the owner asks.

> Lesson learned: the owner likes the existing saffron/cream Vedic identity — modernize
> by cleaning it up, not replacing it.

## 4. Mobile / responsive (P1) — DONE 2026-06-28

- [x] **Audit + SVG charts.** The chart SVGs already scale (`viewBox` + `width:100%` +
      `max-width:600px; height:auto`), so labels scale proportionally and stay legible.
      `<meta viewport>` was already present. Added a global `Responsive.css` (loaded last)
      so stray wide elements (`img/svg/table`) can't cause horizontal scroll.
- [x] **Hamburger/drawer nav.** New `components/NavDrawer.js` (+ `NavDrawer.css`): a
      slide-in drawer with links to every feature (Dashboard/Birth Chart/Dhasa/Transit/
      Advanced/Compatibility/Ask) + Change Chart + Logout. The hamburger shows only on
      ≤768px (desktop still navigates via dashboard cards); wired into `PageHeader`
      (every inner page) and the Dashboard navbar. (The app has no link-heavy desktop
      navbar to "collapse", so the drawer is an *additive* mobile convenience.)
- [x] **Single-column reflow + tap targets.** Feature grid / cards / forms already use
      `auto-fit` + the existing 768px queries (single-column, profile-banner stacks).
      Added: edit/delete icon buttons → 44px touch targets; form inputs/selects → 16px
      font (stops iOS focus-zoom) + 44px min-height; per-chart controls stack full-width;
      display headings tuned down.
- [x] **AI chat on mobile.** `.chat-main` becomes a `72vh` panel so messages scroll
      internally and the input stays reachable; chat input is 16px; input bar respects the
      iOS home-indicator safe area; messages go full-width on very small screens.
- [x] `<meta viewport>` already present. **PWA/installable DONE 2026-06-28**: added
      `public/manifest.json` (standalone, saffron theme), generated saffron app icons
      (192/512 + maskable + apple-touch), linked them + theme-color/apple meta in
      `index.html`, and a conservative `public/sw.js` (network-first navigations, SWR for
      static assets, **never caches `/api`**) registered in `index.js` for production builds.

## 5. New features (P1/P2) — grounded in what the PyJHora engine already supports

The engine (`src/jhora/...`, see `features_per_book.txt`) supports far more than the
web exposes. High-value additions:

- [x] **Chart style toggle: North vs South Indian** (P1). DONE 2026-06-27: new
      `SouthIndianChart.js` (fixed-sign 4x4 grid); toggle on Birth Chart page switches
      both Rasi + Navamsa, preference saved to localStorage. Lagna cell marked with a
      saffron corner. Reuses the same data (planet `house` = sign number).
- [x] **North/South chart visual parity** (P2). DONE 2026-06-29: North diamond now
      drawn at `size=580` inside the 600 viewBox (was 480 — 60px of dead padding made
      it render smaller than the South grid); South grid `max-width` 560→580 so both
      render at the same ~580px. North houses gained an always-on rāśi abbreviation in
      the header line (expands to the full sign name on hover), matching the South
      cells. Typography unified (planets ~13px/700, degrees ~10px in `--text-secondary`,
      lagna saffron). Crowded-house handling brought to parity: North uses graduated
      sizing (≤3 / 4–5 / 6+ planets) with degree floored at 8px; South gains a
      `si-crowded` class (4+ items) that tightens type + spacing to stay inside the cell.
- [x] **Divisional charts D1–D60** (P1). DONE 2026-06-28: backend
      `calculate_divisional_chart(varga_factor=N)` + `SUPPORTED_VARGAS` (Parashara's
      16 Shodasavarga: D1/2/3/4/7/9/10/12/16/20/24/27/30/40/45/60, each with
      code/name/significance); `POST /api/astrology/divisional-chart?varga=N&ayanamsa=X`
      and `GET /api/astrology/vargas`. Birth Chart page now has a varga picker below the
      Rasi chart (default D9); Rasi/Navamsa reuse the main birth-chart response, others
      fetch on demand. Renders through the same North/South `Kundali` component, respects
      the chart-style toggle + selected ayanamsa, choice persisted in localStorage.
- [x] **Panchanga / daily almanac** (P1). DONE 2026-06-28: backend
      `AstrologyCompute.get_panchanga(date, place, lat, lon, tz)` resolves the five
      limbs at sunrise (tithi w/ paksha, vaara, nakshatra+pada, yoga, karana — each
      with end time), plus sunrise/sunset and the day's periods (rahu kalam, yamaganda,
      gulika, abhijit muhurta, durmuhurtam). Standard Sanskrit name tables + helpers
      (`_tithi_name`, `_karana_name`, `_fmt_hours`) live in `astrology.py`; `date`
      defaults to "today" in the place's own timezone. `GET /api/astrology/panchanga`
      (query params, auth-protected). Frontend: self-contained `PanchangaPanel`
      component (own fetch, won't blank the page on failure) with a date picker,
      rendered on the Birth Chart page; styled in `Dashboard.css` in the original
      saffron/gold identity. UPDATED 2026-06-28: location toggle — "Birth place"
      (profile) vs "Current location" (browser geolocation → lat/lon, tz from
      `getTimezoneOffset`, reverse-geocoded name via BigDataCloud, graceful
      fallback). Fixed a vaara bug exposed by western longitudes: reading the
      weekday exactly at sunrise hit a float boundary that flipped to the prior
      vedic day (NYC/London showed Sat for a Sun) — now read at local noon.
- [x] **Vimsottari Dasa with drill-down** (P1). DONE 2026-06-28: the Dhasa page is now
      a nested Maha→Bhukti→Antara→Sookshma tree. Maha+Bhukti ship in the initial
      `/dhasa` payload; deeper levels lazy-load via a new `get_dasha_children`
      (`POST /api/astrology/dhasa/children?lords=Venus,Saturn`) which walks the lord-path
      from the natal chart with PyJHora's `vimsottari_immediate_children` so every level
      is recomputed at full sub-day precision (not from rounded dates). The current
      period auto-expands the whole live chain (each node opens itself when it's the
      running one, cascading the fetch down to Sookshma). Frontend rebuilt around a
      recursive `DashaNode` (level-aware label/accent/indent). Scoped the page to
      Vimsottari only — the old multi-system dropdown was misleading (`get_dashas`
      ignored `dhasa_type` and always computed Vimsottari); other systems remain the
      separate P2 below. Also fixed `getDhasa`/`getTransits` in api.js to pass
      `dhasa_type`/`current_date` as query params (they were sent in the body and
      silently ignored).
- [x] **More dasha systems** (P2). DONE 2026-06-28: `get_dasha_periods` + `SUPPORTED_DASHAS`
      add Ashtottari, Yogini (graha) and Narayana, Kalachakra (raasi), normalized to a flat
      maha-period list (graha lords vs rasi signs) with ISO start/end dates. Endpoints
      `GET /dasha-systems`, `POST /dasha-periods`. DhasaPage gained an "Other Dasha Systems"
      picker + period table (current period highlighted). (Engine has more under `dhasa/` if
      we want to expand the list.)
- [x] **Ashtakavarga** (P2). DONE 2026-06-28: `get_ashtakavarga` returns Bhinna (8×12) +
      Sarva (12, total 337). `POST /ashtakavarga`. Shown on the new Advanced page as a SAV
      heatmap row + BAV table.
- [x] **Yogas & Doshas surfaced as cards** (P1). DONE 2026-06-28: both compute paths
      were stubs — implemented `get_doshas` (8 doshas, present/absent + descriptions)
      and `get_yogas` (via PyJHora `yoga.get_yoga_details`, ~34/284 present for a sample
      chart, each with name/description/benefits). Both endpoints take `ayanamsa`.
      Birth Chart page shows a Yogas card grid (golden accent, count header) and a
      Doshas card grid (present = vermillion); both refetch on ayanamsa change and
      load independently so a failure won't blank the chart.
- [x] **Arudha Padas, Karakas, Special Lagnas, Upagrahas** (P2). DONE 2026-06-28:
      `get_chart_details` returns Arudha padas (A1..A12, AL/UL labelled), Chara karakas
      (8, Jaimini), Special lagnas (Sree/Indu/Bhrigu Bindu/Pranapada/Kunda) and Upagrahas
      (Gulika/Maandi + the 5 solar: Dhuma/Vyatipata/Parivesha/Indrachapa/Upaketu).
      `POST /chart-details`. Rendered as DataField grids in the Advanced page's "Chart
      Factors" card.
- [x] **Transits / Gochara** (P1). DONE 2026-06-28: implemented `get_transits` (was a
      stub) — current graha positions (sign/deg/nakshatra+pada/retrograde) for today or
      a chosen date, each with the house counted from the natal Lagna AND natal Moon
      (classic gochara reference), plus the next sign-ingress dates for Jupiter & Saturn
      (the headline Sade-Sati/Jupiter-transit events). Lunar-node ingresses are skipped:
      PyJHora's retrograde node-entry search returns a full ~18yr nodal cycle, not the
      next boundary, so its dates aren't trustworthy. New `TransitPage` (route `/transit`,
      dashboard card) renders transits on the natal Lagna via the shared North/South
      `Kundali`, respecting the chart-style toggle + selected ayanamsa, with a date
      picker and a graha table. `POST /api/astrology/transit` now takes `ayanamsa` and
      validates the result.
  - **Live "now" anchoring** (DONE 2026-06-29): the default snapshot now uses the
    *viewer's* current wall-clock and timezone instead of birthplace noon. Fixed two
    bugs: (1) the frontend "today" default used `toISOString()` (UTC), rolling over to
    tomorrow for users west of UTC — now uses local calendar fields; (2) the backend
    hardcoded `swe.julday(..., 12.0)` against the birth `Place`, so the Moon (~0.5°/hr)
    was placed at birthplace noon rather than the present instant. The endpoint now
    accepts `current_time` + `current_tz`; `get_transits` builds a separate
    `transit_place` carrying the viewer's tz and computes the JD at the actual time
    (falls back to local-noon + birth tz when absent, so older callers are unaffected).
    Response includes `transit_time`; the page shows an "As of {date}, {time}" badge.
  - **Time-travel steppers** (DONE 2026-06-29): the page now tracks the full transit
    *moment* (epoch ms, default = now) instead of just a date. Added a time input plus
    ±1 steppers for minute / hour / day / year (DST- and rollover-aware via the JS
    `Date` setters) and a "Now" reset. Every refresh sends the chosen `current_time` +
    DST-correct `current_tz`, so nudging by an hour visibly moves the Moon.
- [x] **Strength tables** (P2). DONE 2026-06-28: `get_shadbala` returns the six-fold
      strength (sthana/kaala/dig/cheshta/naisargika/drik) plus total rupa, required rupa,
      ratio and rank for Sun..Saturn. `POST /shadbala`. Shown as a table in the Advanced
      page (ratio ≥ 1.0 highlighted). (Rasi-strength not included yet.)
- [x] **Export / share** (P1). DONE 2026-06-28:
      - **Export**: `utils/exportChart.js` rasterizes a chart to PNG (SVG charts are
        serialized with computed styles inlined so `var(--…)` paints resolve; the South
        Indian DOM-grid falls back to html2canvas) and to PDF (jsPDF). Both libs are
        dynamically imported so they stay out of the main bundle (separate chunks).
        `ChartExportButtons` (PNG/PDF) shows via an `exportable` prop on the North/South
        chart components — enabled on Birth Chart (Rasi + varga), Compare, Transit, and
        the shared view.
      - **Share**: `shares.py` (`shared_charts` collection) + `POST /api/astrology/share`
        (auth → token, idempotent per user+details+ayanamsa) and public, no-auth
        `GET /api/astrology/share/{token}` (recomputes the chart). Frontend: a **Share**
        button on Birth Chart creates the link + copies it; a public `/share/:token`
        `SharedChartPage` renders the Rasi + Navamsa read-only with a "create a free
        account" CTA. Verified create/get round-trip against Mongo.
- [x] **Compare two profiles side by side** (P2). DONE 2026-06-28: new `ComparePage`
      (route `/compare`, dashboard card + drawer link). Person 1 = selected profile,
      Person 2 picked from a dropdown; computes both charts (reusing `calculateBirthChart`
      at the selected ayanamsa) and shows the two Kundalis side by side + a placements
      table (Lagna/Moon/Sun + all 9 grahas) with shared-sign rows highlighted.
- [x] **AI astrologer upgrades** (P1): see the dedicated plan in **§8** below
      (model selection, varga context, saved history, full dasha tree, streaming,
      multi-turn, richer context). Supersedes this one-liner. DONE — all of §8.1–§8.9
      shipped (2026-06-28 → 2026-06-30); this umbrella item was stale, ticked 2026-07-03.
- [x] **Multi-language / Sanskrit term glossary tooltips** (P2). Glossary tooltips DONE
      2026-06-28: `constants/glossary.js` (~30 Jyotish terms) + a reusable `<GlossaryTerm>`
      (dotted underline, hover/tap/focus popover, case-insensitive lookup, renders plainly
      if unknown). Wired into the Advanced page's section titles/labels; reusable anywhere.
      Full UI multi-language (i18n) INFRA + FIRST PAGES DONE 2026-06-28: added
      `react-i18next`/`i18next`/`i18next-browser-languagedetector` (pinned i18next@23 /
      react-i18next@14 — i18next@26 pulls a TS6 peer that conflicts with CRA's TS4.9),
      `src/i18n/index.js` config + `locales/{en,hi,sa}.json` (English/Hindi/Sanskrit;
      `escapeValue:false`, language persisted in localStorage key `lang` via the detector).
      `<LanguageSwitcher>` (globe + native-name `<select>`, saffron-styled) added to the
      Dashboard navbar and the shared `PageHeader` nav-right, so it shows on every inner
      page. Fully translated: NavDrawer + PageHeader + ProfileBanner (nav chrome),
      DashboardPage (feature cards via `dashboard.features.*` keys), BirthChartPage
      (header, chart-details, controls, nakshatra/lagna labels, yogas/doshas, errors).
      Interpolation used for `{{code}}`/`{{name}}`/`{{count}}`. CI build passes (+~22kB gz
      for i18next + locale JSON). FULL UI ROLLOUT DONE 2026-06-29: all 13 pages + shared
      components now translated (Login/Register/ProfileSelection/SharedChart/Dhasa/Transit/
      Advanced/Compatibility/Compare/Predictions/Ask + NavDrawer/PageHeader/ProfileBanner/
      LoadingState/PanchangaPanel). Namespaces: common/auth/profile/shared/nav/dashboard/
      birthChart/dhasa/transit/advanced/compare/compat/predictions/ask/panchanga. Added
      `utils/format.js → intlLocale(lang)` (en→en-US, hi→hi-IN, sa→en-IN) for localized
      `toLocaleDateString`; Dhasa/Transit dates now follow the language. Module-level helpers
      (Dhasa `formatDuration`/`LEVELS`) take `t`; Ask example questions use i18next
      `returnObjects` arrays. `LanguageSwitcher` also pinned top-right on the navless
      Login/Register/ProfileSelection/SharedChart screens. CI build green.
      NOT TRANSLATED at that point (data layer): engine-returned names/values —
      planet/sign/nakshatra/yoga/dosha/koota/dhasa-lord names, AI answers. Being addressed
      since 2026-07-16 as a **hybrid** of frontend mapping + PyJHora's per-call `language=`;
      see the P3 item below and 📖 [`docs/I18N_DATA_LAYER_DESIGN.md`](docs/I18N_DATA_LAYER_DESIGN.md)
      for the design (this note used to sketch the two options and got B's cost wrong — the
      doc supersedes it).

- [x] ✅ **Localize engine-returned chart-data names (i18n data layer)** — **SHIPPED 2026-07-19.**

      📖 Full design, decisions and traps: [`docs/I18N_DATA_LAYER_DESIGN.md`](docs/I18N_DATA_LAYER_DESIGN.md).

      Hybrid as designed: frontend mapping (A) owns the fixed enumerations
      (rasis / nakshatras / grahas), PyJHora's per-call `language=` (B) owns the engine free
      text. **A is now rolled out across all 38 files** that render engine names — signs,
      nakshatras and graha abbreviations follow the selected language everywhere a human
      reads them. B covers yogas, raja yogas and (new) doshas.

      **Two places deliberately NOT localized**, both recorded in the doc so they aren't
      "fixed" later:
      - `AskAstrologerPage` — its `sign_name`/`nakshatra` sites build the chart context
        **sent to the model**, not rendered text. The prompts and tool schemas are English;
        translating the payload would hand the AI Hindi names to reason over.
      - The §4.4 identity sites — `PlanetExplorer`'s `name` (keys `flagsByPlanet`, passed to
        `onSelectPlanet`) and `MarriageTimeline`'s `p.lord`. Only their visible labels are
        wrapped; localizing the identity would break planet selection silently.

      **Bonus cleanup:** four page-local copies of the abbreviation tables were retired
      (`SIGN_ABBR` in Ephemeris, `PLANET_ABBR3` + a `RASI_ABBR` array in Advanced, plus
      direct `PLANET_ABBR` imports in six pages) — exactly the drift the generated tables
      exist to prevent.

      **Owner decisions (2026-07-19):** keep the sa→hi stopgap (upstream Sanskrit files
      deferred) · ship the hand-authored Sanskrit but **flag it as unreviewed in Settings** ·
      doshas take the engine's text for hi/sa while English keeps our better descriptions.

      **Still English by design** (open in doc §6): Kendra-Trikona raja yoga labels,
      panchanga limb values, Ashtakoot koota names. Also open: the `म्रृगशीर्षा` typo in
      upstream `list_values_hi.txt`, and whether new-page UI strings stay English-only.

## 6. Suggested execution order

1. P0 bug fixes (timezone first — it makes every other chart correct).
2. Redesign **one** page end-to-end (recommend Birth Chart) using new tokens +
   shared components, as the visual standard to approve.
3. Roll the design system + shared layout across remaining pages.
4. Mobile pass.
5. Layer in new features by priority (chart-style toggle, panchanga, D9/D10,
   yogas/doshas cards, transits, export).

## 7. Open questions for the owner

- Default chart style: North or South Indian? (engine has both)
- Is `astrology_fixed.py` the canonical compute path or dead code?
- Target devices: is this mobile-first, or desktop-primary with mobile support?
- Auth/data: stick with current JWT + Mongo, or is that out of scope for now?
- Any branding (name other than "PyJHora", logo, colors) you want for the public face?

---

## 8. Ask AI Astrologer — make it professional (P1)

Goal: turn the current 3-button demo into a serious, configurable AI-prediction
workspace. **Decisions captured 2026-06-28** (owner answered the clarifying round):

- **Local models:** auto-detect installed Ollama models **+** support a generic
  OpenAI-compatible local endpoint (LM Studio / llama.cpp / vLLM / text-gen-webui).
- **Divisional charts:** **multi-select** vargas to include in the AI context.
- **Saved responses:** save every Q&A to MongoDB tied to the profile, **with a
  history view** to revisit past conversations.
- **Context depth:** include the **full dasha tree** (Maha→Antar→Pratyantar),
  **yogas & doshas**, **current transits (Gochara)**, and **Ashtakavarga / house
  strengths**.
- **Streaming:** yes — stream answers token-by-token (SSE).
- **Multi-turn:** yes — conversation memory so follow-ups work.
- **Scope:** multi-user / shareable — plan for per-user isolation, per-user API
  keys, and rate limiting (not just personal/local).

### Current state (audit, 2026-06-28)

- `llm_service.py` hardcodes 3 providers and model IDs: Ollama `qwen2.5:14b`,
  Gemini `gemini-1.5-flash`, OpenAI `gpt-4o-mini`. No per-model selection.
- `/api/astrology/ask` ([main.py:545]) recomputes chart + dashas server-side
  (frontend also computes them on the page — duplicated work) and sends only:
  Lagna, Sun, Moon, **D1** planetary positions, and a **partial** dasha view
  (current Maha + its Antardashas + next Maha). No Pratyantar, no other vargas,
  no yogas/doshas/transits/ashtakavarga.
- Nothing is persisted. `database.py` has an unused `Prediction` model.
- No streaming, no conversation memory. Each question is single-shot.
- Frontend `AskAstrologerPage.js` has a static 3-option radio list; provider
  availability (is a key set? is Ollama up?) is not surfaced until a call fails.

### 8.1 Provider & model selection (P1) — DONE 2026-06-28

- [x] Generalized the LLM layer beyond the 3-value enum. `llm_service.py` now has a
      `ProviderType` (`ollama` | `openai-compatible` | `gemini` | `openai`) + a
      `ModelConfig` (provider_type + model + optional base_url + api_key).
      `resolve_config()` builds it from explicit fields or a legacy provider string
      (`qwen`/`gemini`/`chatgpt` still map correctly). Dispatch routes to
      `_call_ollama` / `_call_openai_style` / `_call_gemini`.
- [x] `GET /api/llm/providers` — returns all providers with `available`/`reason`,
      `default_model`, and `models`. Ollama proxies `GET {url}/api/tags` (verified:
      auto-listed 10 installed models locally); OpenAI-compatible proxies
      `GET {base_url}/models`; Gemini/OpenAI report availability from the API key and
      expose a curated model list.
- [x] Generic **OpenAI-compatible endpoint** support (LM Studio/llama.cpp/vLLM/
      text-gen-webui) via one `/v1/chat/completions` code path with configurable
      base URL + key + model (shared with the real OpenAI path).
- [x] `/api/astrology/ask` now accepts `{ provider_type, model, base_url?, api_key? }`
      (new fields take precedence; `llm_provider` kept as fallback). Response echoes
      the resolved `provider` + `model`.
- [x] Frontend: provider dropdown → model dropdown (populated from
      `/api/llm/providers`), availability warning, free-text model entry when a
      provider lists none, and an "Advanced (endpoint URL)" override for local
      providers. Choices persisted in localStorage; AI message header shows the model.
- [x] Default model ids + endpoints moved to env (`OLLAMA_URL`,
      `OLLAMA_DEFAULT_MODEL`, `OPENAI_COMPATIBLE_URL/MODEL/API_KEY`,
      `GEMINI_DEFAULT_MODEL`, `OPENAI_DEFAULT_MODEL`); `.env.example` updated.
      `config.py` now `load_dotenv()`s so `os.getenv` in `llm_service` sees `.env`.
- [x] FOLLOW-UP: thread the same model selection into `/predict` and
      `/compatibility-analysis`. DONE 2026-06-28: `PredictionRequest` +
      new `CompatibilityAnalysisRequest` carry `provider_type/model/base_url/api_key`
      (+ `ayanamsa`, and `sections/vargas` on predict); both endpoints resolve the model
      via the shared `_resolve_cfg` (request key → user's stored key → env key), enforce
      the AI rate limit, and echo the resolved `provider`+`model`. `/compatibility-analysis`
      changed from loose `BirthDetails` params to a single request body so the body fields
      are actually read (the old `llm_provider` in the body was silently ignored). api.js
      `generatePrediction`/`analyzeCompatibilityAI` now accept a `model` object like
      `askQuestion`.
- [x] FOLLOW-UP: per-user API-key entry in the UI — DONE in §8.6 (encrypted
      per-user keys, "API Keys" modal, used ahead of env keys at ask-time).

### 8.2 Divisional-chart (varga) context selection (P1) — DONE 2026-06-28

- [x] Multi-select varga picker on the Ask page ("Charts to Consult" card) using the
      existing `VARGAS` constant (mirrors backend `SUPPORTED_VARGAS`). Default bundle
      D1/D9/D10; D1 is always-on (disabled chip) since it's the natal base. Selection
      persisted in localStorage (`ai_vargas`).
- [x] `build_chart_context` takes a `vargas` list, computes each (≠ D1) via
      `calculate_divisional_chart`, and adds a `vargas` section. The prompt renders one
      compact line per chart — code + name + significance + Asc + each planet's sign
      (sign-only for token economy; 3 vargas ≈ +140 tokens). `/ask` request carries
      `vargas`; response echoes the included list.
- [x] Verified live: asking about marriage/career with D1/D9/D10 returns an answer
      that references the Navamsa (D9) and Dasamsa (D10) placements we sent.
- [x] FOLLOW-UP: per-question varga suggestions (career→D10, marriage→D9/D7, ...) as a
      one-click hint. DONE 2026-06-30: `constants/jyotish.js → VARGA_SUGGESTIONS` maps ~10
      topics (career/marriage/children/wealth/property/education/siblings/parents/
      spirituality/health) to their classical vargas + trigger keywords. The Ask page
      derives `vargaSuggestions` from the live question text and renders dashed **"+ D10
      (career…)"** chips above the composer for any suggested varga not already selected;
      clicking one adds it to `selectedVargas` (so it's seeded into the AI context). NOTE:
      with sign-only varga data, models sometimes embellish exact degrees/nakshatra — fine
      for signs; revisit if more precision is wanted.

### 8.3 Richer astrological context (P1) — MOSTLY DONE 2026-06-28

- [x] Centralized prompt assembly into a `ChartContextBuilder` (`chart_context.py`,
      `build_chart_context`). Returns one structured, token-budgeted context dict;
      each section is toggleable via a `sections` map on the request. `/ask` now
      calls it (replacing the old inline D1+partial-dasha assembly) and returns the
      full `context` + `sections` so the UI can show exactly what was sent.
- [x] **Full dasha tree**: `_running_dasha_chain` reuses `get_dasha_children` to send
      the *currently running* chain Maha→Bhukti→Antara→Sookshma (each level
      recomputed at full precision), labeled and dated, marked active as of TODAY.
      (Verified live: Rahu Maha / Moon Bhukti / Moon Antara / Rahu Sookshma.)
- [x] **Yogas & Doshas**: includes present yogas (name + description, capped at
      ~140 chars each) and doshas (present with detail, absent name-only) via
      `get_yogas`/`get_doshas`. (Sample chart: 35 yogas, 3 doshas present.)
- [x] **Transits (Gochara)**: includes `get_transits` (each graha's sign/deg/
      nakshatra, house from natal Lagna & Moon, retrograde flag) + Jupiter/Saturn
      sign-ingress highlights.
- [x] Frontend "what was sent to AI" modal now shows the **real** server-assembled
      context after a question (was a stale client-side approximation), with a note
      listing dasha chain / yogas / doshas / transits.
- [x] Rendered prompt measured at ~2.1k tokens with all sections on — comfortably
      within model context windows.
- [x] **Ashtakavarga / house strengths in AI context**: DONE 2026-06-28.
      `build_chart_context` now has `sections["ashtakavarga"]` + `sections["shadbala"]`
      (both default-on) calling `get_ashtakavarga`/`get_shadbala`; the prompt renders the
      Sarva Ashtakavarga (bindus/sign, /337) and per-planet Shadbala (rupa, ratio, rank).
      Full context measures ~2.2k tokens. The Ask "what was sent" note lists them too.
- [x] Strengthen the **system prompt**: DONE 2026-06-28: `SYSTEM_PROMPT` now encodes
      classical Parashari reasoning rules — house significations (1–12), natural karakas,
      dignity (exalt/debil/own/moolatrikona), graha drishti (incl. Mars/Jupiter/Saturn
      special aspects), yoga/dosha handling, dasha+gochara timing, and varga corroboration
      — instructing the model to cite the chart factors behind each claim. Applied to the
      ask, predict, and compatibility paths (single-shot system + streaming system msg).
- [x] FOLLOW-UP: thread the same `ChartContextBuilder` into `/predict`. DONE 2026-06-28:
      `/predict` now calls `build_chart_context` (D1 + running dasha chain + yogas + doshas
      + transits + selected vargas), and `_build_prediction_prompt` renders the full
      `_render_context_block` (was the thin lagna/moon/sun-only prompt, which also had a
      `sun_info` NameError). Implemented the real `AstrologyCompute.get_horoscope_predictions`
      (was the "Not implemented yet" stub) as the lightweight natal summary used by
      `/horoscope`, the basic-prediction fallback, and the compatibility-analysis charts.

### 8.4 Save responses + history (P1) — DONE 2026-06-28

- [x] New Mongo collection `ai_conversations` (per user + profile) via
      `conversations.py`: each doc holds `messages [{role, content, ts, model,
      provider, vargas, sections}]` + title/created_at/updated_at, scoped to
      `user_id` on every query.
- [x] Endpoints: both `/api/astrology/ask` and `.../ask/stream` persist the turn
      (creating the conversation on first message, returning `conversation_id`);
      `GET /api/ai/conversations?profile_id=` (list), `GET /api/ai/conversations/{id}`
      (full thread), `DELETE /api/ai/conversations/{id}`. All auth-scoped.
- [x] Frontend: **History** panel on the Ask page — lists saved conversations for
      the profile (title, Q&A count, model, date), click to reload a thread,
      delete inline, plus a **New Chat** button. Verified list/get/delete live.
- [x] FOLLOW-UP: token usage + latency metadata per answer. Latency (`elapsed_ms`)
      and the streaming token counts were already captured; DONE 2026-06-30 the
      **non-streaming** `/ask` path now captures token usage too — `_complete` /
      `ask_question` thread a mutable `usage` dict into each provider call
      (`_call_ollama` reads `prompt_eval_count`/`eval_count`, `_call_openai_style`
      the `usage` object, `_call_gemini` the `usageMetadata`) via a shared
      `_fill_usage` helper, and the endpoint persists it on the message and returns
      it in the response (parity with the stream `done` event). The dead `Prediction`
      model in database.py was removed 2026-06-28 (also dropped its now-unused import
      in main.py).

### 8.5 Streaming + multi-turn (P1) — DONE 2026-06-28

- [x] Streaming SSE endpoint `POST /api/astrology/ask/stream` that proxies token
      streams from Ollama (`/api/chat` stream), OpenAI + OpenAI-compatible
      (`/chat/completions` stream), and Gemini (`streamGenerateContent?alt=sse`).
      Emits `meta` / `token` / `done` / `error` events; persists the full answer
      on completion. `llm_service.stream_answer` + per-provider `_stream_*`.
- [x] Frontend renders the streamed answer progressively (fetch + ReadableStream
      SSE parser in `streamAskQuestion`; axios can't stream in-browser), with a
      blinking cursor while generating; markdown renderer kept.
- [x] Multi-turn: prior turns (last `HISTORY_WINDOW`=8 msgs) are loaded from the
      saved conversation and fed back; the chart/varga/dasha context is sent once
      as the system message (chat path) or prepended once (single-shot), not
      re-sent per turn. Verified: a follow-up resolved "that ascendant" → Virgo
      from the prior turn.
- [x] FOLLOW-UP: a Stop/cancel button for an in-flight stream — DONE in §8.7
      (abort handle wired to a Stop button that replaces Send while generating).

### 8.6 Multi-user hardening (P1, since scope = shareable) — DONE 2026-06-28

- [x] Per-user API-key storage (encrypted at rest). New `user_settings.py`:
      one `user_settings` doc per user, `api_keys: {provider: <fernet-encrypted>}`,
      symmetric key derived from `API_KEY_ENCRYPTION_KEY` (falls back to
      `SECRET_KEY`). Endpoints `GET/PUT/DELETE /api/user/api-keys[/{provider}]`
      return only masked status (`••••••1234`), never the raw key. Resolution
      order at ask-time: request key → user's stored key → env key
      (`_resolve_cfg`). `/api/llm/providers` now reflects per-user keys, so a user
      who saved a Gemini/OpenAI key sees it as available even with no env key
      (`has_user_key` flag). Frontend: "API Keys" modal on the Ask page (set/
      replace/clear per provider, masked status pill), refreshes providers on save.
      Verified live: set→masked status→provider flips available→delete; bad
      provider rejected (400).
- [x] Rate limiting / quotas per user on AI endpoints. New `ratelimit.py`:
      in-process sliding window, per-minute burst + per-day quota, configurable via
      `AI_RATE_LIMIT_PER_MIN` (20) / `AI_RATE_LIMIT_PER_DAY` (300). `/ask` and
      `/ask/stream` call `_enforce_rate_limit` → HTTP 429 + `Retry-After` and a
      friendly message; frontend surfaces the 429 detail. (In-memory: resets on
      restart, not shared across workers — move to Redis if scaled out.) Graceful
      errors already surface per-provider reasons (Ollama down / key missing /
      model not pulled) via `list_providers` + the stream `error` event.
- [x] Per-user isolation: API keys and conversations are scoped to `user_id` on
      every query (verified another user reads `None` for a conversation).

### 8.7 Professional polish (P1/P2) — DONE 2026-06-28

- [x] "What was sent to the AI" modal shows the real server-assembled structured
      context (vargas, dasha tree, yogas/doshas/transits) + the exact model/provider
      (done in 8.3; per-answer inspector in place).
- [x] Answer affordances under each AI message: **Copy** (clipboard), **Regenerate**
      (replays the prompt behind the last answer; backend `replace_last_assistant`
      swaps it in place so history isn't polluted with a duplicate turn), and
      **thumbs up/down** persisted on the message (`POST /api/ai/conversations/{id}/
      feedback`, toggleable). **Export** the whole conversation to Markdown
      (client-side download). (PDF left as browser-print; MD covers the ask.)
- [x] Loading/cost transparency: AI message header shows model name + generation
      time (`elapsed_ms` measured server-side, sent in the `done`/response and
      persisted). (Token usage not captured — providers vary; elapsed is reliable.)
- [x] Disclaimer/safety footer pinned under the chat (astrology guidance, not
      medical/financial/legal/psychological advice).
- [x] Stop/cancel a streaming generation: the abort handle from `streamAskQuestion`
      is wired to a **Stop** button shown while generating (replaces Send).
- [x] FOLLOW-UP (DONE 2026-06-28): **token usage per answer** — the streaming
      path now captures provider-reported token counts (Ollama `prompt_eval_count`/
      `eval_count`; OpenAI/-compatible via `stream_options.include_usage`; Gemini
      `usageMetadata`), threads a mutable `usage` dict through `stream_answer`,
      persists it on the assistant message and emits it in the `done` SSE event;
      the AI message header shows a compact `N tokens` with a prompt+completion
      breakdown tooltip. **Regenerate with a *different* model** — the Regenerate
      button is now a split button; its caret opens a menu of every available
      provider/model, and picking one regenerates against it (and makes it the
      active selection). **Export to PDF** — the Export button is a menu
      (Markdown / PDF); PDF is rendered client-side with jsPDF (lazy-loaded) via
      `utils/exportConversation.js`, stripping markdown to paginated plain text
      with model/token meta + the safety disclaimer.
      FIX (same day): the Export/Regenerate dropdowns were invisible — the chart
      cards below the profile banner animate in with `fadeIn`, whose `forwards`
      fill leaves a non-`none` `transform` that creates a stacking context, so an
      in-flow menu was painted *behind* them. Both menus now render through a
      React portal on `document.body` (`PortalMenu`, `position: fixed`,
      z-index 1101 like the modals), anchored to the trigger via
      `getBoundingClientRect()`, re-positioned on scroll/resize and auto-flipping
      upward when there's no room below.
- [x] FOLLOW-UP: automatic retry on transient stream failures. DONE 2026-06-30:
      `LLMService.stream_answer` is now a retry wrapper around a stream-generator
      factory. A stream that fails **before emitting any content** with a transient
      error (provider unreachable, timeout, 5xx/429 — classified by
      `_is_transient_stream_error` on the provider's single error chunk) is retried
      up to `MAX_STREAM_RETRIES` (2) with a linear backoff (`STREAM_RETRY_BACKOFF`),
      clearing `usage` between attempts. Permanent errors (e.g. "API key not set")
      and mid-stream failures (content already sent — can't re-send without
      duplicating) are surfaced as-is. Unit-tested: retry-then-succeed,
      exhaust-retries, and that a non-transient/normal first chunk is never retried.

### 8.8 Suggested build order

1. 8.1 provider/model selection (backend `/api/llm/providers` + generalized
   service) — unblocks everything and is the owner's first ask.
2. 8.3 `ChartContextBuilder` (full dasha tree + yogas/doshas/transits) +
   8.2 varga multi-select — the prediction-quality core.
3. 8.4 save + history (DB + endpoints + panel).
4. 8.5 streaming, then multi-turn.
5. 8.6 multi-user hardening + 8.7 polish.

### 8.9 Agentic tool-calling mode (let the AI fetch what it needs) (P1) — IN PROGRESS 2026-06-29

**Idea (owner, 2026-06-29):** today every question ships a big pre-assembled
context block (pass-all). Add a second mode where we **publish our compute
functions as tools** and let the model decide what extra data it needs, emit a
tool call, we execute it (calling `AstrologyCompute`) and feed the result back,
looping until it answers. User can **toggle between the two modes**. Full design:
[docs/AI_TOOL_CALLING_DESIGN.md](docs/AI_TOOL_CALLING_DESIGN.md).

**Decisions captured 2026-06-29** (owner answered the clarifying round):

- **Provider support:** **native function-calling where available** (OpenAI,
  Gemini, capable Ollama/OpenAI-compatible models) **+ a prompt-based JSON
  tool-protocol fallback** for models without native tool-calling. One internal
  tool-loop abstraction; the per-provider layer either uses native `tools=` or
  the JSON protocol.
- **Baseline seed (configurable):** default seed = **natal chart + running dasha
  chain** (≈ what pass-all sends as its core today). But the seed is **user-
  selectable** so we can A/B what actually helps — **reuse the existing `sections`
  toggles + varga selector**: in tool mode a section that's toggled *on* is
  pre-computed & seeded; a section that's *off* becomes an on-demand **tool**.
  Natal is always seeded (the base); `dasha_tree` on by default; everything else
  defaults to "tool". (Can graduate to an explicit tri-state seed/tool/off later.)
- **Mode toggle:** **per-conversation** — chosen when a conversation starts and
  stored on the conversation doc, so each thread records how it was answered.
  Default stays **pass-all** until tool mode proves reliable.

**Tools to publish** (1:1 over existing `AstrologyCompute` statics, same
birth-details args): `get_natal_chart` (D1), `get_dasha_chain` /
`get_dasha_children`, `get_yogas`, `get_doshas`, `get_transits`,
`get_ashtakavarga`, `get_shadbala`, `get_chart_details`,
`get_divisional_chart(varga_factor)`, `get_panchanga`. Each already returns a
clean status/dict — thin JSON-schema wrappers, minimal new surface.

**Build order / status:**
- [x] (1) **Tool registry** (`tools.py`) — 11 tools (get_natal_chart, get_dasha_chain,
      get_dasha_children, get_yogas, get_doshas, get_transits, get_ashtakavarga,
      get_shadbala, get_chart_details, get_divisional_chart, get_panchanga) as thin
      JSON-schema wrappers over `AstrologyCompute`. Birth details + ayanamsa are
      **server-injected** (model can't redirect to another person); name + arg
      validation; results mirror `chart_context` section shapes. Unit-tested.
- [x] (2) **Provider-agnostic tool-loop** (`llm_service.run_tool_loop`) — neutral
      internal message format converted per provider; **non-streaming tool rounds**
      (reliable tool-call detection) then the final answer emitted as token events;
      native function-calling for OpenAI-style + Ollama; **JSON-protocol fallback**
      (Gemini for now, and auto-fallback if a native round throws); round cap (6) →
      forced final answer; usage summed across rounds. Verified live on Ollama
      (gemma4:12b) single- and multi-tool (called chart_details + dasha_chain + D10).
- [x] (3) **Endpoint wiring** — `/ask` + `/ask/stream` branch on the conversation's
      `mode`; stream emits `tool_call` / `tool_result` / `notice` SSE events; the
      completed `tool_trace` is persisted on the assistant message. Conversation doc
      gains a `mode` field (locked on first turn); `serialize_conversation` +
      `list_conversations` expose it.
- [x] (4) **Seed = toggled-on sections** — tool mode renders the seed via
      `_render_context_block(..., tool_mode=True)` (closing text no longer claims the
      chart is complete); all tools exposed so the model can fetch the rest.
- [x] (5) **Frontend** — per-conversation **Answer mode** toggle (Full context / Tool
      calls), locked once a thread has an AI turn; `mode` sent through
      `streamAskQuestion`; new `onToolCall/onToolResult/onNotice` callbacks render
      tool-call **step pills** in the transcript; steps rebuilt from `tool_trace` when
      loading a saved thread.
- [x] (6) **Inspector** — `messageInfo` shows `{ mode, seed_context, tools_used }`
      for tool-mode answers instead of a static block.
- [x] DONE 2026-06-29: **native Gemini function-calling** — `_chat_once_gemini`
      sends `tools: [{functionDeclarations}]` + `toolConfig.functionCallingConfig`,
      parses `functionCall` parts, and feeds results back as `functionResponse` parts
      in a user turn (consecutive results merged into one turn per Gemini's rules; a
      schema sanitizer drops keys Gemini rejects e.g. `default`, and omits empty
      `parameters`). All providers now attempt native first; a failed native round
      still auto-falls back to the JSON protocol. Converters unit-tested against the
      verified v1beta REST shape; live round-trip not yet run here (no Gemini key in
      this env) — verify in-app with a real key.
- [x] FOLLOW-UP: localize the new frontend strings (Answer mode card + step labels).
      DONE 2026-07-03: added a batch of `ask.*` i18n keys (en) covering the **Answer mode**
      card (heading/hint/locked-hint + "Full context"/"Smart lookup"), the **Context sections**
      tri-state card (heading, both hints, per-section labels via `labelKey`, and the
      Seed/Tool/Off state pills + "Click to change" title), the **Behind the scenes** trace
      timeline ("Starting summary sent to the AI", "view what was sent", "Looked up {{tool}}"
      with interpolation, "view data", "Writing the answer…"/"Wrote the answer above"), and the
      varga **"Suggested charts:"** hint. `CONTEXT_SECTIONS` now carries `labelKey` (module-level,
      translated at render via `t()`). hi/sa fall back to en (`fallbackLng:"en"`), matching the
      recent-feature pattern. Tool names themselves (`fmtTool` output) stay English (data layer,
      see the deprioritized item below). ESLint clean, prod build green.
- [x] FOLLOW-UP: explicit tri-state seed/tool/off per section. DONE 2026-06-30: each
      context section is now Seed (pre-sent in the prompt), Tool (the AI fetches it on
      demand in Smart-lookup mode) or Off (excluded entirely). Backend:
      `chart_context.build_chart_context` normalizes section values (legacy bools OR the new
      "seed"/"tool"/"off" strings) — only "seed"/True is rendered into the prompt; it stores
      the raw tri-state in `_sections` so the "what was sent" inspector shows the actual
      handling. `tools.SECTION_TOOL` maps each section to its fetch tool + `ALWAYS_TOOLS`
      (natal/chart-details/dasha-children/divisional/panchanga); new
      `tools.tool_names_for_sections(sections)` returns the always-on tools plus the tool for
      any section set to "tool" (a "seed" section's tool is withheld since the data is already
      in the prompt; "off" withholds it too). Both `/ask` and `/ask/stream` pass
      `tool_names=...` into `run_tool_loop` so the exposed toolset matches the tri-state
      (`None`/legacy → all tools, unchanged). Frontend: a **Context sections** card on the Ask
      page — in Smart-lookup mode each row cycles Seed→Tool→Off (colour-coded pill); in
      Full-context mode it's On(Seed)/Off (Tool maps to Seed since there are no tools).
      Default for Smart lookup = dasha seeded, everything else Tool (matches the §8.9
      decision); persisted in `localStorage` (`ai_sections`); sent as `sections` through
      `streamAskQuestion`. (New card labels are English literals — folded into the i18n
      follow-up above.)
- [x] **graha drishti (aspects) — capability capture + AI context + tool** (owner ask
      2026-06-30). DONE 2026-06-30. Aspects used to be *reasoned about by the model* (the
      system prompt encodes drishti rules incl. Mars 4/8, Jupiter 5/9, Saturn 3/10 special
      aspects) but were **never computed and sent** — error-prone inference from raw
      placements. Now computed at **full depth** (graha drishti + rasi/Jaimini drishti +
      Parashari sphuta strength) and surfaced via **both** paths:
      - **Capability capture**: `AstrologyCompute.get_aspects(...)` — for each of the 9
        grahas, the houses (1-based) and planets it casts **graha drishti** on (incl. the
        special aspects), the planets it aspects by **rasi drishti**, and a **0-100%
        strength** per graha→planet aspect so partial vs full aspects can be weighed. Built
        on PyJHora's existing `house.graha_drishti_from_chart` / `raasi_drishti_from_chart`
        + `strength.planet_aspect_relationship_table_pvr` (sphuta drishti, normalized %) —
        no hand-rolled math; ayanamsa set/reset like the other methods.
      - **Pass-all context** (§8.3): **default-on** `sections["aspects"]` in
        `chart_context.build_chart_context`; rendered in `_render_context_block` as one
        terse line per graha (`Mars [special aspects]: houses 2,3,11; planets Sun 35%;
        rasi-drishti on …`). Measured rendered context stays within budget.
      - **Smart-lookup tool** (§8.9): `get_aspects` published as the **12th tool** in
        `tools.py` (birth-details server-injected) + added to `tool_catalog()`/`_DISPLAY`
        (Core chart) so it shows on the AI Capabilities page, and to `SECTION_TOOL` so it
        participates in the tri-state above. Verified: get_aspects computes (Mars special
        aspects + Sun 35% on the test chart), seeds + renders in pass-all, dispatches as a
        tool (registry now 12 tools/catalog), backend imports clean, frontend build green.
        (Aspect-section label is English literal — folded into the i18n follow-up above.)
      - **User-facing display** (owner ask 2026-06-30 — "show this to the user on the portal
        too, not just the AI"): new `POST /api/astrology/aspects` endpoint + `getAspects` in
        `services/api.js`; reusable **`AspectsCard`** (`components/AspectsCard.js` + `Aspects.css`)
        — a per-graha table (houses/planets aspected with strength %, rasi-drishti, ★ for
        special aspects) shown on **both** the Birth Chart page (under Yogas/Doshas) and the
        Advanced page (table only). **Aspect lines drawn on the Rasi chart**: `NorthIndianChart`
        (SVG `<line>`s house-centre→house-centre) and `SouthIndianChart` (a `0..4` `viewBox`
        SVG overlay on the fixed-sign grid, non-scaling stroke) gained `aspects`/`showAspects`/
        `focusPlanet` props; colour-coded per graha (`ASPECT_COLORS`). A **"Show aspects on
        chart" toggle** (persisted, off by default) on Birth Chart turns the lines on/off, and
        hovering a table row **focuses** just that graha's lines (dims the rest). i18n `aspects.*`
        in en (hi/sa fall back). Lint + production build green.
      - **Strength-weighted lines** (owner ask 2026-06-30): `get_aspects` now returns each
        aspected house as `{house, strength}` (per-house sphuta % read from the `vt` house
        columns, idx 9+), so both chart overlays **scale each line's width + opacity by the
        aspect strength** — full aspects draw bold/solid, partial ones thin/faint. The
        AspectsCard "houses" column renders the same as strength-tinted pills, and the AI
        context line now shows `house(strength%)`. Consumers updated across astrology.py /
        llm_service render / AspectsCard / North+South overlays; verified + build green.
- [x] FOLLOW-UP: cache identical tool results within one answer; cap repeated calls.
      DONE 2026-06-30: `run_tool_loop` keeps a per-answer `tool_cache` keyed by
      `name + sorted-JSON(args)` and a `call_counts` map. An identical (name+args)
      call is served from the cache instead of re-dispatching (the `tool_result`
      event carries a `cached: true` flag); a call repeated past `MAX_DUP_TOOL_CALLS`
      (3) is short-circuited with an error result nudging the model to use the data
      it has and answer — breaking the loop a weak model can fall into. Unit-tested:
      5 identical requests → exactly 1 real `tools.dispatch`, 2 cache hits, 2 capped.
- [x] FOLLOW-UP (DONE 2026-06-29): **visualize the call flow** during a smart-lookup
      answer. The tool result data now flows through: `run_tool_loop`'s `tool_result`
      event carries the full `result`; the stream + `/ask` persist it into each
      `tool_trace` entry; the frontend stores it on each step (live + rebuilt from the
      saved trace). Under each answer the step pills now have a **"▸ Behind the scenes"**
      toggle that expands a panel listing every tool call in order with its args and the
      JSON data it returned — a readable trace of *how* the AI reasoned, not just
      *which* tools it used. (The "Tool calls" mode is surfaced to users as **"Smart
      lookup"**.) UPDATE 2026-06-29: the panel is now a **graphical vertical timeline**
      (`TraceNode` — dot-on-a-connector-line) running seed → each tool call (with a
      "view data" disclosure) → answer, with coloured/iconned nodes.
- [x] DONE 2026-06-29: **persisted-trace storage strategy** — chose the **lazy
      side-collection** (owner pick). The assistant message now keeps only the *light*
      trace (`tool_trace` = name/args/ok) plus an opaque `trace_id`, so listing/loading
      threads stays fast. The full per-call results live in a separate
      `ai_tool_traces` collection (`tool_traces.py`), keyed by `trace_id`, written in
      `_save_turn` and fetched lazily via `GET /api/ai/conversations/{id}/traces/
      {trace_id}` only when the user expands "Behind the scenes" on a reopened answer.
      Live answers still show full data from the SSE stream (zero extra storage).
      Traces are user-scoped and deleted with their conversation. Verified end-to-end
      against Mongo (save/fetch/isolation/delete).

**Open risks:** weak local models loop/hallucinate tool names (cap max tool
rounds, validate names, fall back to pass-all on repeated failure); streaming +
tool loop interleaving (stream → pause on tool call → execute → resume); token
cost of multi-round tool results vs one pass-all block (measure with the existing
usage capture).

---

## Transit chat — in-context gochara reading (DONE 2026-06-29)

- [x] DONE 2026-06-29: **embedded AI chat on the Transits page**. New
      `components/TransitChat.js` renders a collapsible "Ask about these transits"
      card below the gochara chart on `TransitPage`. It reuses the existing
      `streamAskQuestion` (`/api/astrology/ask/stream`) — **no backend changes** —
      with `mode: "pass_all"` and `sections: { transits:true, dasha_tree:true, … rest
      false }`, so the model interprets exactly the transits on screen (natal D1 is
      always seeded) without a redundant `get_transits` recompute or drift from the
      displayed chart. Keeps its **own** conversation thread (own `conversation_id`),
      so the seed context stays transit-only and doesn't pollute the full astrologer
      thread. Model/provider come from the same `localStorage` keys the Ask page
      writes (`ai_provider_type` / `ai_model` / `ai_base_url`); API keys resolve
      server-side. **Smart suggestion chips** are derived from the live data: Sade
      Sati when Saturn is 12th/1st/2nd from natal Moon, retrograde grahas, upcoming
      slow-mover ingresses, plus summary / "which matters most". Streams token-by-token
      with a Stop button; ReactMarkdown render; i18n in en/hi/sa under `transitChat`.
      Verified: lint clean + production build compiles.
- [x] FOLLOW-UP: this chat's thread is now surfaced in the Ask page's conversation
      switcher. DONE 2026-06-30: conversations carry a `source` field
      ("astrologer" default / "transit") set at creation — `create_conversation`
      stores it, `list_conversations`/`serialize_conversation` expose it,
      `AskQuestionRequest.source` carries it, and `TransitChat` sends
      `source: "transit"` through `streamAskQuestion`. The Ask page's History panel
      shows a **"Transit"** badge on those threads and — only once at least one
      exists — a **All / Astrologer / Transit readings** filter row. i18n keys
      `ask.sourceTransit` + `ask.filter.*` added in en/hi/sa.
- [x] FOLLOW-UP: refactor — shared chat component. DONE 2026-06-30: created
      `components/chat/*` — `StreamingMarkdown` (markdown body + blinking cursor +
      "thinking…" placeholder), `SuggestionChips`, `ChatComposer` (text field + Send/Stop,
      Enter-to-send, single- or multi-line), and `ChatBubble` (left/right bubble) — styled by
      a "Shared chat primitives" section in `Chat.css`. `TransitChat` was fully rewritten onto
      them (its ~20 inline-styled elements gone, now `.transit-chat__*`/`.chat-*` classes);
      `AskAstrologerPage` adopted `ChatComposer` (replacing its duplicated input bar) and
      `StreamingMarkdown` (its message body). The two chats now share one chat UI instead of
      two. (Their *bubble layouts* still differ by design — Ask is a full-width chat log,
      Transit is compact left/right bubbles — so `ChatBubble` is Transit-only; the genuinely
      shared pieces are the composer, chips, and streaming-markdown.)

---

## AI Capabilities page — tool catalog / capability disclosure (DONE 2026-06-29)

- [x] DONE 2026-06-29: **a dedicated page that lists every tool the AI astrologer can
      call**, surfaced *outside* the Ask page (owner ask). Backend: `tools.tool_catalog()`
      enriches the existing registry with a human-friendly `label` + `category` (the model
      never sees these — single source of truth is still the `TOOLS` registry, so the page
      can't drift from the real toolset) and a read-only `GET /api/ai/tools` (static,
      user-independent, no auth dependency) returns it. Frontend: `pages/AiToolsPage.js`
      groups the 11 tools into **Core chart / Timing / Strengths & afflictions** cards;
      each tool shows its friendly name, the model-facing description, and a **Show
      technical schema** toggle that reveals the inputs (name/type/required/description)
      only on demand — the "human-friendly + optional schema" presentation the owner chose.
      Wired via `getAiTools()` (`services/api.js`), a `/ai-tools` route (`App.js`), a
      **Wrench** nav entry (`NavDrawer.js`) **and** a dashboard feature card
      (`DashboardPage.js`) — the latter matters because the hamburger drawer is hidden on
      desktop (>768px), where navigation is via dashboard cards. i18n: `nav.aiTools`,
      `aiTools.*` page strings, and `dashboard.features.aiTools` in en/hi/sa. Verified:
      backend compiles + endpoint returns 11 tools in 3 categories; lint clean; locale
      JSON valid.

## Compatibility (Guna Milan) — real Ashtakoot + charts + on-demand AI (DONE 2026-06-29)

- [x] DONE 2026-06-29: **implemented the compatibility backend** (it was a stub returning
      `{"error": "Not implemented yet"}`, so the page showed bogus/empty scores).
      `AstrologyCompute.get_compatibility` now computes each person's **Moon nakshatra+pada**
      and runs PyJHora's North-Indian `Ashtakoota` (the classic 36-point Guna Milan). Returns
      the **8 kootas with their correct individual maxima** — Varna 1, Vashya 2, Tara(Dina) 3,
      Yoni 4, Graha Maitri 5, Gana 6, Bhakoot(Rasi) 7, Nadi 8 (sum 36) — plus a verdict and
      each partner's Moon nakshatra/pada. The old frontend table hard-coded mislabeled kootas
      (reused `dinam`/`ganam`, wrong maxes); the page now renders `result.kootas` dynamically.
- [x] DONE 2026-06-29: **per-person timezones** — `get_compatibility` takes `male_tz`/
      `female_tz` (fallback `tz`); both `/compatibility` and `/compatibility-analysis`
      endpoints pass each profile's own timezone so partners born in different zones score
      right.
- [x] DONE 2026-06-29: **side-by-side charts on the Compatibility page** — after a check it
      renders both kundalis (North/South per `chartStyle`) using the shared chart components,
      matching the Compare Charts page so both give a visual comparison.
- [x] DONE 2026-06-29: **on-demand AI analysis** — replaced the old non-functional `useQwen`
      checkbox with a **"Get detailed AI analysis"** button that calls `/compatibility-analysis`
      with the model the user picked in *Ask AI Astrologer* (localStorage `ai_provider_type/
      ai_model/ai_base_url`, same pattern as `TransitChat`) and shows **which model answered**.
      i18n: `compat.pada/charts/aiHint/aiLoading/aiModel/aiGenerate/aiRegenerate/aiError` in
      en/hi/sa. Verified: backend computes 22.5/36 on a sample, both files compile, page lint
      clean, locale JSON valid.
- [x] DONE 2026-06-29: **neutral AI comparison on the Compare Charts page** (owner ask —
      parity with the Compatibility page, but Compare Charts is relationship-agnostic, so it
      is NOT Guna Milan). New `llm_service.compare_charts` + `_build_comparison_prompt` (a
      neutral "compare & contrast these two charts as individuals" prompt covering
      personality/Lagna, mind/Moon, vitality/Sun, similarities, differences, synthesis — no
      score, no marriage assumption) and `POST /api/astrology/compare-analysis`
      (`CompareAnalysisRequest`, model-config aware via `_resolve_cfg`). Frontend:
      `compareChartsAI` (`services/api.js`) + an on-demand "Get AI comparison" card on
      `ComparePage` that uses the model picked in Ask AI Astrologer and shows which model
      answered; the reading is cleared whenever the pairing changes. i18n: `compare.aiTitle/
      aiHint/aiLoading/aiModel/aiGenerate/aiRegenerate/aiError` in en/hi/sa. Verified: backend
      compiles + route registered + prompt builds, frontend lint clean, locale JSON valid.
- [x] DONE 2026-06-29: **fixed the Compatibility "Check" crash + markdown parity.** Two bugs:
      (1) the page crashed with *"Objects are not valid as a React child (found: object with
      keys {type, loc, msg, input, url})"* — FastAPI 422 responses put `detail` as an **array
      of validation objects**, and several pages did `setError(err.response?.data?.detail)`,
      handing that array straight to React. Added `errorMessage(err, fallback)` in
      `utils/format.js` that flattens any detail shape (string / array of `{msg,...}` / object)
      into a readable string; routed all Compatibility + Compare catch blocks through it.
      (2) Under that, the real failure surfaced: `POST /api/astrology/compatibility` declared
      its birth fields as **bare function args**, so FastAPI treated them as **query params**
      while the frontend sent a JSON body → six `"Field required"`. Added a `CompatibilityRequest`
      Pydantic model (flat keys matching the existing `services/api.js` payload) and switched the
      endpoint to accept it as the request body. (3) Markdown parity: the Compatibility + Compare
      AI readings rendered raw text in a `white-space: pre-wrap` div; both now use `<ReactMarkdown>`
      with the shared `sbc-ai-markdown` styles, matching the Sarvatobhadra reading. Verified:
      `main.py` parses, both pages lint clean. NOTE: restart the backend to pick up the new route
      signature.

## Sarvatobhadra Chakra — transit grid + layman AI reading (DONE 2026-06-29)

- [x] DONE 2026-06-29: **brought the Sarvatobhadra Chakra to the web** (it previously
      existed only in the desktop PyQt UI, `jhora.ui.chakra.Sarvatobadra`, with no web
      surface). Owner ask: build the chakra and have the AI explain, in layman terms, what
      the person can expect. Scope agreed: **current transits (gochara) + vedha** on a
      **new dedicated page**, anchored to the **birth star, Moon sign, name star, birth
      tithi & weekday**.
- [x] **Backend chakra engine** (`astrology.py`): ported the authentic 9×9 grid (28
      nakshatras incl. Abhijit on the outer ring, 50 aksharas, 12 rasis, and the 3×3 centre
      of five tithi groups Nanda/Bhadra/Jaya/Rikta/Purna + weekdays) into a typed,
      programmatic `_build_sbc_grid()` — faithful to the desktop layout. New
      `AstrologyCompute.get_sarvatobhadra_chakra(...)` places each transiting graha on BOTH
      its nakshatra cell and its rasi cell, derives the native's anchor cells (janma star,
      Moon sign, optional naama-nakshatra, birth tithi group, birth weekday), and computes
      **occupation** (a graha on an anchor cell) + **saamne/frontal vedha** (a graha on the
      cell mirrored through the chakra centre, `(8-r, 8-c)`). Returns the full grid,
      anchors, planet placements, structured `findings`, and a transit-day panchanga with
      same-tithi-group / same-weekday coincidence flags. Benefic/malefic split drives a
      supportive-vs-stressful tone. Verified the mirror-vedha invariant on two charts
      (e.g. 1990-05-15 → birth weekday Tuesday, correct).
- [x] **Layman AI reading** (`llm_service.py`): `analyze_sarvatobhadra` +
      `_build_sarvatobhadra_prompt` — a jargon-light, ~500-word reading (headline tone,
      what each flagged graha stirs up + which life area, 2-4 gentle suggestions, a line of
      reassurance) that trusts the pre-computed findings and avoids death/disease/precise-date
      predictions. `POST /api/astrology/sarvatobhadra` (compute) and
      `POST /api/astrology/sarvatobhadra-analysis` (AI, model-config aware via `_resolve_cfg`,
      rate-limited) added to `main.py` with `SarvatobhadraAnalysisRequest`.
- [x] **Frontend** (`SarvatobhadraPage.js`, route `/sarvatobhadra`, nav + dashboard card,
      `getSarvatobhadra`/`analyzeSarvatobhadraAI` in `services/api.js`): renders the 9×9
      grid with per-ring colour coding, graha chips (green benefic / red malefic), anchor
      highlight + dashed vedha-source cells and a legend; a date/time picker (defaults to
      now, "Now" reset) and an optional **name-star dropdown** (27 nakshatras with their
      naama syllables — no fragile transliteration); an anchors panel; a colour-toned
      findings list; and an on-demand AI reading card that uses the model picked in Ask AI
      Astrologer. i18n: `nav.sarvatobhadra`, `dashboard.features.sarvatobhadra`, and the full
      `sbc.*` block in en (hi/sa get the nav + card labels, body falls back to en). Verified:
      backend imports OK + compute invariants pass; `npm run build` compiles; lint clean;
      locale JSON valid.
- [x] **Post-review polish 2026-06-29**: (1) the AI reading is now rendered with
      `react-markdown` (was raw text, so `*  **bold**` leaked through) — added scoped
      `.sbc-ai-markdown` spacing in `Dashboard.css`; reading length bumped to ~500 words.
      (2) Desktop layout reflowed to **~75% chakra / 25% sidebar** via `.sbc-layout`
      (stacks below 900px); chakra cap raised 460→760px with `clamp()`-scaled cell + graha
      chip text so it stays legible larger; anchors/findings became a compact, smaller-text
      sidebar.

## Learn the Chart — AI quiz & graded feedback (DONE 2026-06-29)

Owner ask (2026-06-29): a feature where the user can "learn to make sense of a
chart." Pick a person's chart → the AI generates questions about *that* chart →
the user answers → the AI grades each answer, says what's right/wrong and **why**,
with detailed reasoning. A guided, interactive way to actually learn jyotish from
your own (or a saved) chart rather than just reading a generated report.

**SHIPPED 2026-06-29** — all plan items below done. Backend: `quiz.py`
(`quiz_sessions` collection) + `llm_service.generate_quiz`/`grade_quiz_answers`
(strict-JSON gen + grading, robust `_extract_json` tolerant of fences/prose, MCQ
graded deterministically in `main.py`, free-text graded by the LLM against
`expected_points` + chart facts) + endpoints `POST /api/astrology/quiz/generate`,
`/quiz/grade`, `GET /quiz/history`, `/quiz/stats`, `DELETE /quiz/{id}`. The answer
key (correct_index/expected_points/rationale) is stored server-side and stripped
from the generate response (`quiz.public_items`) so it can't be read in devtools;
revealed only in graded results. Adaptive difficulty reads `get_stats` →
`suggest_level` + weak-topic emphasis. Frontend: `LearnChartPage.js` (route
`/learn`, nav + dashboard card, `GraduationCap` icon) with setup → MCQ → free-text
→ results → history phases, `learn.*` i18n (en full; hi/sa nav+card). Verified:
backend imports + `_extract_json`/`_normalize_items`/`compute_topic_scores`/
`suggest_level` unit-tested; `npm run build` compiles, lint clean, locale JSON valid.

**Fix 2026-06-29 — "Empty response from model" on small local models:** gemma4:12b
returned `done_reason:length, eval_count:4096, response:""` — the full /ask context
(~3.5k tokens incl. ashtakavarga+shadbala+all vargas) left no room, so it exhausted
its output budget before emitting any JSON. Fixes: (1) `_quiz_context()` in `main.py`
tailors the context to the chosen topics (planets→base only; yogas→yogas+doshas;
dashas→dasha_tree+transits; vargas→D1/D9/D10) — drops the heavy sections; (2) raised
the quiz output budget to 8192 tokens; (3) `generate_quiz`/`grade_quiz_answers` retry
once on empty/unparseable output, grading degrades to the per-item rationale instead
of 500ing, and the error now guides the user to fewer questions / a bigger model.
Verified gemma4:12b returns a full 5-item quiz (~87s on this box).

**Decisions captured (owner, 2026-06-29):**
- **Answer format:** both — an **MCQ warm-up → free-text** flow. Each session/round
  starts with multiple-choice to build confidence, then moves to open-ended
  free-text questions the AI grades with partial credit + explanation.
- **Difficulty:** offer **both modes, user chooses** — either manually pick
  Beginner / Intermediate / Advanced, *or* turn on **Adaptive** (difficulty auto
  raises/lowers based on recent scores). A simple toggle: "Adaptive" on/off; when
  off, the level selector drives it.
- **Topics (all four, user-selectable per session):** Planets/signs/houses ·
  Yogas & doshas · Dashas & transits · Vargas (D9/D10 etc.). Default = all on.
- **Progress:** **save per user** in Mongo — quiz history, per-topic scores, weak
  areas, streaks. Feeds the "review your weak spots" view and Adaptive difficulty.

### Plan

- [x] **Reuse the existing chart-context path.** Questions and grading MUST be
      grounded in real computed facts, not the model's astro guesses. Build the quiz
      context from the same `chart_context.py` builder that `/api/astrology/ask`
      uses (Rasi/D9 placements, lagna, yogas, doshas, current dasha/bhukti,
      transits, requested vargas). The chart facts are the **answer key**: the
      grader scores the user against this context, not against free-floating model
      opinion. This also keeps it provider-agnostic (qwen/gemini/openai/compat) via
      the user's saved model config + `_resolve_cfg`, and rate-limited like the
      other AI endpoints.

- [x] **Backend — quiz generation** (`llm_service.py` + `main.py`):
      `generate_quiz(chart_context, topics, level, n_mcq, n_freetext)` →
      `POST /api/astrology/quiz/generate`. Prompt instructs the model to emit
      **structured JSON** (not prose): a list of items, each with `id`, `topic`,
      `difficulty`, `format` (`mcq`|`free`), `prompt`, for MCQ `options[]` +
      `correct_index`, and a hidden `rationale`/`expected_points[]` used later for
      grading. Validate/parse the JSON server-side (reject + retry once on malformed
      output). Questions must reference *this* chart ("Your Moon is in Scorpio in
      the 4th — what does that suggest about…") using the real placements.

- [x] **Backend — grading** (`llm_service.py` + `main.py`):
      `grade_answers(chart_context, items, user_answers)` →
      `POST /api/astrology/quiz/grade`. MCQ graded **deterministically** against
      `correct_index` (no LLM needed → cheap + reliable). Free-text graded by the
      LLM against `expected_points` **and** the chart facts: returns per-item
      `score` (0–1 / partial credit), `verdict` (correct / partial / incorrect),
      `what_was_right`, `what_was_wrong`, and **detailed `reasoning`** citing the
      actual chart. Plus a session summary: overall %, per-topic breakdown, and 2–3
      "study these next" pointers. Guardrails: same jargon-light, no
      death/disease/precise-date tone as the Sarvatobhadra reading.

- [x] **Backend — persistence** (`database.py` / new `quiz.py`): a `quiz_sessions`
      collection keyed by `user_id` + `profile_id`: stored items, answers, grades,
      topic scores, level, adaptive flag, timestamps. Endpoints:
      `GET /api/astrology/quiz/history` (list past sessions) and
      `GET /api/astrology/quiz/stats` (per-topic mastery, streak, weak areas →
      powers Adaptive + the review view). Decide: store the full Q/A transcript
      (richer review) vs just scores (lighter) — lean to full transcript, it's small.

- [x] **Backend — adaptive difficulty:** when Adaptive is on, `quiz/generate`
      reads `quiz/stats` to pick the next level per topic (weak topic → easier &
      more questions; mastered topic → harder / fewer). When off, honor the
      user-selected level. Keep the rule simple and explainable (e.g. rolling avg of
      last N items per topic with thresholds).

- [x] **Frontend — new page** `LearnChartPage.js`, route `/learn` (gated by
      `ProtectedRoute`), nav entry + a Dashboard feature card, in the existing
      saffron Vedic style using `PageHeader`/`ProfileBanner`/`Card`/`Button`.
      Flow: profile picker → setup panel (topic checkboxes, level selector +
      Adaptive toggle, question counts) → **MCQ round** (tap an option, immediate or
      end-of-round reveal) → **free-text round** (textarea per question) → **Submit**
      → **results view**: per-question right/wrong/partial with the AI's reasoning
      (render via `react-markdown` like the SBC reading), session score, per-topic
      bars, and "study next" chips. Add a **History / progress** view (past sessions,
      mastery per topic, streak, "drill my weak spots" shortcut).

- [x] **Frontend — API + i18n:** add `generateQuiz`/`gradeQuiz`/`getQuizHistory`/
      `getQuizStats` to `services/api.js`; add a `learn.*` i18n block (en full;
      hi/sa nav + card labels, body falls back to en — same pattern as `sbc.*`).

- [x] **Verify:** backend imports + a JSON-schema sanity test on generate/grade
      output; one end-to-end quiz on a known chart (e.g. the verified True-Chitra
      chart) where MCQ keys and free-text reasoning actually match the placements;
      `npm run build` compiles; lint clean; locale JSON valid.

### Open questions (non-blocking — sensible defaults chosen, will confirm before/while building)
- Quiz length per session? Default: ~5 MCQ + ~3 free-text, user-adjustable.
- Reveal MCQ answers immediately or only at end-of-round? Default: end-of-round
  (keeps it a real test; less hand-holding).
- Should the quiz also be answerable for *another person's* shared chart, or only
  the user's own saved profiles? Default: any saved profile the user can view.

---

## Map location picker — pick birthplace on a map (DONE 2026-06-29)

Goal: let users set the birthplace by **clicking/dragging a pin on a map** (the
"Google Maps" feel) in addition to the existing text search — using **only free,
key-less services** (no paid Google/Mapbox billing).

- [x] **Stack: Leaflet + OpenStreetMap, $0 / no API key.** `react-leaflet@4` +
      `leaflet@1.9` with the default OSM raster tiles (free; polite `User-Agent`
      already set on our Nominatim calls). Coordinates are captured client-side from
      the pin/click — no geocoding call needed just to get lat/long. Adds ~50 KB gz
      to the main bundle.
- [x] **Backend — reverse geocode endpoint.** `POST /api/location/reverse`
      ({lat,long} → place + tz). `AstrologyCompute.reverse_geocode` computes the
      timezone **offline** via `timezonefinder` (works for any clicked point, no
      network) and uses Nominatim *reverse* only for a friendly place name; if that
      lookup fails/rate-limits it still returns coords + tz with a "lat, lon" label,
      so a clicked point is always usable. Reuses the geopy/timezonefinder deps that
      `search_location` already pulled in — no new backend packages.
- [x] **Frontend — `MapPicker` component.** Three ways to set location, all free:
      type a place (existing `LocationSearch`), **click/drag the pin**, or **"Use my
      location"** (browser `navigator.geolocation`). Collapsible "Pick on map" toggle
      keeps the form compact; saffron-themed to match. Reverse-geocode is **debounced
      (600 ms)** so a drag stays well under Nominatim's 1 req/sec policy. Wired into
      `ProfileSelectionPage` next to `LocationSearch`, sharing `handleLocationSelect`.
- [x] **Production kill-switch (both layers).** Frontend
      `REACT_APP_ENABLE_MAP_PICKER` (default true) hides the map and falls back to
      text search; backend `MAP_PICKER_ENABLED` (default true) makes
      `/api/location/reverse` return 403 — defense in depth. Both documented in the
      `.env`/`.env.example` files; `/health` now reports `map_picker_enabled`.
- [x] **Verify:** `reverse_geocode(28.61,77.21)` → "…New Delhi, Delhi, India", tz
      5.5 (offline tz confirmed); config flag loads; `npm run build` compiles; lint
      clean. NOTE: same *current-DST* tz caveat as text search — fine for picking a
      place, a known limitation for historical births.
- [x] **Search ⇄ map two-way sync (FIXED 2026-06-30).** Reported: after a text
      search the map still opened on the old/empty spot. Cause — `MapPicker` read
      `latitude`/`longitude` props only in the initial `useState`, so later changes
      never moved the pin. Added a prop-sync `useEffect` that drops/recentres the pin
      whenever the coords change (text search OR editing an existing profile), with an
      epsilon guard (`markerRef`) so it ignores the echo of the user's own pin
      drag/click and never fights the map back. Search → open map now lands on the
      searched place, and the user can still drag to refine.

---

## 9. Engine features to resurface to the web (planned 2026-06-30)

Audit of `src/jhora/...` vs the web backend (`astrology.py` exposes ~18 compute methods;
`main.py` ~30 astrology endpoints) found a large set of classical capabilities the engine
supports that have **no web surface**. Owner picked the following to add (2026-06-30):
**all four feature pages below + Longevity**. (Graha-drishti / aspects — formerly backlog
— was since SHIPPED, see §8.9.) Build order suggestion: 9.1 Varshaphal → 9.2 Almanac →
9.4 Raja Yogas/more dashas → 9.3 Pancha Pakshi → 9.5 Longevity (each independent; sequence
is by value).

Each follows the established pattern: a thin `AstrologyCompute` method (server-injects
birth details + ayanamsa, resets global state after), an auth-protected endpoint in
`main.py`, a dedicated page in the saffron Vedic style (`PageHeader`/`ProfileBanner`/
`Card`), the North/South `Kundali` where a chart is shown, an optional on-demand AI
reading via `_resolve_cfg` (model the user picked in Ask AI Astrologer, rate-limited),
and i18n keys (en full; hi/sa nav+card, body falls back to en — the `sbc.*`/`learn.*`
pattern). Where useful, also publish as a smart-lookup **tool** (§8.9) so the AI can fetch it.

### 9.1 Varshaphal / Annual Horoscope (Tajaka) (P1) — the biggest gap

An entire classical sub-system with zero web presence. The Tajaka/Varshaphal chart is the
solar-return for a chosen year (Sun returns to its natal longitude), read with its own
yogas, sensitive points (Sahams), and annual dashas.

Engine entry points (verified to exist):
- **Annual chart:** `horoscope/transit/tajaka.py → varsha_pravesh(jd_at_dob, place,
  divisional_chart_factor=1, years=N)` returns the year-entry chart.
- **Sahams (37):** `horoscope/transit/saham.py` — `punya_saham`, `vidya_saham`,
  `yasas_saham`, `mitra_saham`, `mahatmaya_saham`, … (each takes `planet_positions`,
  `night_time_birth`). Sensitive points like Western "Arabic parts".
- **Tajaka yogas:** `horoscope/transit/tajaka_yoga.py` — Ishkavala, Induvara, Ithasala,
  Eesarpha, Nakta, Yamaya, etc. (`*_from_jd_place` variants exist for several).
- **Tajaka aspects:** `tajaka.py` trinal/sextile/square/benefic-aspect helpers (the
  Tajaka aspect scheme differs from Parashari drishti — relevant to the annual reading).
- **Annual dashas:** `dhasa/annual/mudda.py → mudda_dhasa_bhukthi(jd,place,years,…)`,
  `dhasa/annual/patyayini.py → get_dhasa_bhukthi(...)`, plus `varsha_vimsottari_*` and
  `dhasa/raasi/narayana.py → varsha_narayana_dhasa_bhukthi(...)`. (`horoscope/main.py`
  has `_get_varsha_vimsottari_dhasa` / `_get_varsha_narayana_dhasa` as references.)

Plan — **SHIPPED 2026-07-02**:
- [x] **Backend** `AstrologyCompute.get_varshaphal(dob, tob, place, year, lat, lon, tz,
      ayanamsa)` → the annual (Tajaka) chart formatted for the `Kundali`, the year-entry
      instant, the **Muntha** (natal Lagna sign advanced one sign per completed year, with
      its house in the annual chart), the **year-lord (Varsheshwara)** via
      `tajaka.lord_of_the_year`, the 8 curated Sahams (Punya/Vidya/Yasas/Mitra/Karma/Roga/
      Vivaha/Puthra — each a longitude → sign+degree+house, day/night formula honoured via
      the annual entry's sunrise/sunset), the present **Tajaka yogas** (Ishkavala/Induvara
      chart-level + Ithasala/Eesarpha planet pairs, each wrapped so a failure is skipped and
      engine debug prints muffled), and the **annual Mudda (Varsha Vimsottari) maha-dasha**
      (9 periods with start/end + `current`). Ayanamsa set/reset like every method. KEY
      DETAIL pinned empirically: `varsha_pravesh(years=N)` returns the solar return in
      `birth_year+N-1`, but `lord_of_the_year`/`muntha`/`mudda` advance `jd + years·year_value`
      — so the code uses `years=age+1` for the chart and `age` for the rest, where
      `age = year − birth_year`. Guards `year < birth_year`.
- [x] **Alternate annual-dasha systems** (2026-07-02): a **Mudda / Patyayini / Varsha-Narayana**
      picker on the Varshaphal page (persisted `varsha_dasha`), `dasha_system` param on
      `get_varshaphal` + the endpoint. Engine: `mudda.mudda_dhasa_bhukthi` (planet, dur=days),
      `patyayini.get_dhasa_bhukthi(jd_years,…)` (planet incl. **Lagna** as a lord, dur=float
      years, takes the **annual** JD from `next_solar_date(…, years=age+1)`), and
      `narayana.varsha_narayana_dhasa_bhukthi(dob,tob,…)` (**sign** lords). A shared
      `_annual_dasha()` normalizes all three to `{system, system_key, lord_type, periods:
      [{lord_name,start,end,current}]}` by deriving each end from the **next** period's start
      (raw-last falls back to start+duration) and **dropping same-calendar-day rows** — which
      cleanly removes Patyayini's sub-day slivers (very weak planets) and Narayana's zero-span
      compression tail, no unit-guessing. Response also lists `dasha_systems`. Table header
      switches Period lord ⇄ Period sign by `lord_type`. Verified: mudda 9 / patyayini 7 /
      narayana 16 periods on the test chart, correct current period in each, bogus→mudda.
      UX (2026-07-02): the system picker lives in the **top controls bar** (with the year
      stepper + chart-style toggle), not buried by the bottom table; switching systems does a
      **soft in-place refresh** of just the dasha card (small spinner, no full-page reload /
      scroll jump) via a `dashaRef` so the main fetch isn't re-triggered.
- [x] **Endpoint** `POST /api/astrology/varshaphal?year=YYYY&ayanamsa=X` (auth), `BirthDetails`
      body + `year` query param. Returns 400 on pre-birth year.
- [x] **Frontend** `VarshaphalPage.js` (route `/varshaphal`, dashboard card + drawer entry):
      a **year stepper** (± with a numeric input, floored at the birth year; default = current
      calendar year), the annual `Kundali` (North/South toggle, selected ayanamsa, exportable),
      an info-pill row (year / entry instant / annual Lagna / Muntha / year-lord / ayanamsa),
      an annual placements table, a Sahams table, a Tajaka-yogas card grid, and the annual-dasha
      table (current period highlighted via a new reusable `.data-table tr.is-current` rule).
- [x] **On-demand AI reading** (`llm_service.analyze_varshaphal` + `_build_varshaphal_prompt`)
      — a ~500-word year-ahead forecast grounded in the computed Muntha/year-lord/Sahams/Tajaka
      yogas/annual-dasha (jargon-light, safety footer, no death/disease/precise-date),
      model-config aware via `_resolve_cfg` + rate-limited. `POST /api/astrology/varshaphal-analysis`
      (`VarshaphalAnalysisRequest`); page has a "Get year-ahead reading" card using the model
      picked in Ask AI Astrologer, cleared when the year changes.
- [x] **Smart-lookup tool** (§8.9): `get_varshaphal(year)` published as the **13th tool**
      (`tools.py`, birth-details server-injected) + in `ALWAYS_TOOLS`, `_DISPLAY` (Timing), so
      the main astrologer can pull an annual snapshot for "how is 2026 for me?". Verified via
      `tools.dispatch`.
- [x] i18n `nav.varshaphal`, `dashboard.features.varshaphal` (en/hi/sa) + full `varshaphal.*`
      block (en; hi/sa fall back). Verified: `varsha_pravesh` round-trips on the 1990-05-15
      True-Chitra chart (entry 2026-05-15 for year 2026, year-lord Mercury, 8 sahams, 9 dasha
      periods); prompt renders ~1k tokens with real data; backend imports clean (13 tools, both
      routes); `npm run build` green (+2.7 kB); ESLint clean; locale JSON valid.

### 9.2 Almanac extensions — Eclipses, Festival/Vratha calendar, Hora (P1) — SHIPPED 2026-07-02

Grow the existing self-contained `PanchangaPanel` into a fuller almanac, or a dedicated
**Almanac/Calendar page**. All three are date-range/location driven (not birth-chart
bound), so they can live on one page with the current Panchanga.

Engine entry points:
- **Eclipses:** `panchanga/eclipse.py → next_solar_eclipse(...)`, `next_lunar_eclipse(...)`
  (return type/time; visibility from the place where swe supports it).
- **Vratha / festival & special-date finders:** `panchanga/vratha.py` — `pradosham_dates`,
  `special_vratha_dates`, `tithi_dates` (→ Ekadashi/Amavasya/Purnima/Sankashti by tithi
  index), `nakshathra_dates`, `yoga_dates`, `_ashtaka_manvaadhi_dates`. All take
  `(panchanga_place, start_date, end_date, …)`.
- **Conjunctions (Graha Yuddha / planetary meetings):** `vratha.py → conjunctions(place,
  start, end, minimum_separation_longitude, planets_in_same_house=False)` — find upcoming
  planetary conjunction dates.
- **Hora (planetary hours):** the day's hora-lord sequence for muhurta (check
  `panchanga/drik.py`/`drik1.py` for a `hora`/`hora_lord` helper; if absent, derive from
  sunrise→sunset / weekday-lord ordering — small assembly).

Plan:
- [x] **Backend** methods on `AstrologyCompute`: `get_planetary_hours(date, place, lat, lon,
      tz)` (24 horas — 12 day sunrise→sunset + 12 night — via `drik.shubha_hora`, each tagged
      benefic/malefic and the running daytime hora flagged), `get_eclipses(place, lat, lon, tz,
      from_date, count=3)` (next N solar + N lunar, GLOBAL visibility, each stepping past the
      previous max), `get_festival_dates(place, lat, lon, tz, start, end, types[])` (tithi-driven
      Ekadashi/Pradosham/Purnima/Amavasya/Sankashti + Vinayaka-Chaturthi/Krishna-Ashtami via
      `vratha.tithi_dates`). **KEY gotcha:** the vendored `eclipse.next_lunar_eclipse` returns
      the maximum instant WITHOUT the tz offset its sibling instants carry (a swe wrapper quirk),
      so the lunar maximum is derived as the midpoint of the (correctly localized) partial phases
      instead of trusting that field — no `src/` edit. Constants: `HORA_PLANETS`/`HORA_BENEFICS`,
      `FESTIVAL_TYPES`/`DEFAULT_FESTIVAL_TYPES`.
- [x] **Endpoints** (auth, GET): `/api/astrology/almanac/hora`, `.../almanac/eclipses`,
      `.../almanac/festivals` (`types` = comma-separated keys), `.../almanac/conjunctions`.
      Verified against known 2026 dates: total solar eclipse **2026-08-12**, partial lunar
      **2026-08-28**; July Ekadashis 07-10 & 07-24, Purnima 07-28, Amavasya 07-13.
- [x] **Conjunctions (Graha Yuddha)** ADDED 2026-07-02: `get_conjunctions(place, lat, lon, tz,
      start, end, max_sep=3.0)` scans the five tara grahas (Mars/Mercury/Jupiter/Venus/Saturn —
      Sun/Moon/nodes excluded by tradition) day-by-day, collapsing consecutive in-range days into
      one event with the closest approach (min separation + date) and a war flag (<1°). Rolled our
      OWN one-pass daily scan rather than the engine's `vratha.conjunctions` — the latter has debug
      `print()`s and returns only thin "day within X°" data (no separation/closest-date). Frontend:
      a fifth `ConjunctionPanel` on the Almanac page (date-range picker, war tag). Verified 2026:
      Venus–Jupiter 0.06° on 06-10, Mars–Saturn 0.11° on 04-20, etc.
- [x] **Frontend**: dedicated **`AlmanacPage`** (route `/almanac`, dashboard card + nav drawer,
      `CalendarDays` icon) with a page-level location toggle (birth place vs current geolocation,
      reusing the PanchangaPanel pattern) shared across four self-contained sections: **Today**
      (the existing `PanchangaPanel`, now with a `hideLocationToggle` prop so it sits under the
      shared control), **Planetary Hours** (day/night hora grids, current hora highlighted, per-day
      date picker), **Eclipses** (solar/lunar cards with begin/max/end in local time), **Festivals**
      (date-range picker + toggleable type chips, sorted list). Saffron/gold identity, `almanac-*`
      classes in `Dashboard.css`.
- [x] i18n `almanac.*` (en full; hi/sa get nav + dashboard-card labels, body falls back to en —
      the `sbc.*`/`learn.*` pattern). Same current-DST tz caveat as the rest of the almanac. Build
      + lint clean. All five sections shipped (Panchanga · Hora · Eclipses · Festivals · Conjunctions).

### 9.3 Pancha Pakshi Sastra (P2) — unique daily-timing system

A bird-cycle predictive timing system (Tamil Siddha tradition) that exists only in the
desktop PyQt UI (`ui/pancha_pakshi_sastra_widget.py`), never on the web. Assigns the
native a "birth bird" from nakshatra+paksha, then rates activities by the bird's
state (rule/eat/walk/sleep/die) across the day's segments.

Engine entry points: `panchanga/pancha_paksha.py` — `construct_pancha_pakshi_information(
dob, tob, place, nakshathra_bird_index=None)`, `_get_birth_bird_from_nakshathra`,
`_get_paksha`, `get_matching_pancha_pakshi_data_from_db(bird, weekday, paksha)`.

Plan — **SHIPPED 2026-07-02**:
- [x] **Backend** `AstrologyCompute.get_pancha_pakshi(dob, tob, place, lat, lon, tz, date)`
      → birth bird (fixed from birth star + paksha), and the query day's activity-strength
      timeline: 10 main periods (5 daytime from sunrise + 5 nighttime) each split into 5
      sub-windows, coloured by effect (very-bad..very-good) with the running sub-window
      flagged, plus best/avoid summaries (top/bottom 5 by effect then rating). Built our OWN
      clean JSON from the raw `get_matching_pancha_pakshi_data_from_db` rows + the birds/
      activities/relations/effect constant tables — NOT the UI-oriented
      `construct_pancha_pakshi_information` (which is coupled to `resource_strings`/language +
      image filenames). Timing mirrors the engine (sunrise + day_length/5 per main period,
      sub-duration = df·period). `date` defaults to today in the place's tz. Ayanamsa-independent.
- [x] **Endpoint** `POST /api/astrology/pancha-pakshi?date=…` (auth, `BirthDetails` body).
- [x] **Frontend** `PanchaPakshiPage.js` (route `/pancha-pakshi`, dashboard card + drawer,
      `Bird` icon): birth-bird badge, best/quiet-windows summary cards (green/red), a
      colour-coded day-timeline (10 segments × 5 sub-cells, current window outlined) with a
      strength legend, a date picker + "Today" reset, and a jargon-light AI day-guide
      (`analyze_pancha_pakshi` via `_resolve_cfg`, model the user picked in Ask, rate-limited,
      safety footer). `pp-*` classes in `Dashboard.css` (saffron/terracotta identity).
- [x] **Smart-lookup tool** (§8.9): `get_pancha_pakshi(date)` published as a tool (in
      `ALWAYS_TOOLS` + `_DISPLAY` Timing) returning birth bird + best/avoid windows, so the
      main astrologer can answer "what's a good time today for X".
- [x] i18n `nav.panchaPakshi`, `dashboard.features.panchaPakshi` (en/hi/sa) + full
      `panchaPakshi.*` block (en; hi/sa fall back). Verified live: 1990-05-15 chart → birth bird
      **Owl** (from Uttara Ashadha, Krishna paksha), 10 segments, best window 13:40–14:06
      (Ruling/very-good). Build +lint clean.

### 9.4 Raja Yogas (dedicated) + expanded Dasha systems (P2) — SHIPPED 2026-07-02

- [x] **Raja Yogas card.** `AstrologyCompute.get_raja_yogas(dob,tob,place,…,ayanamsa)` +
      `POST /api/astrology/raja-yogas`. Surfaces (a) the fundamental **Kendra-Trikona** raja
      yogas via `raja_yoga.get_raja_yoga_pairs_from_planet_positions` (quadrant lord + trine
      lord associated), each with a coarse **strength** blended from both planets' dignity
      (`const.house_strengths_of_planets`), and (b) the named special types via
      `get_raja_yoga_details` — **Dharma-Karmadhipati / Vipareeta / Neecha-Bhanga** — with
      their classical description/benefits + the forming planet-pair label. Rendered as a
      **Raja Yogas** card on the **Birth Chart page** (golden accent, count header, strength
      chips, graceful "none found"), loading independently like the Yogas/Doshas cards.
      Published as a `get_raja_yogas` smart-lookup tool too. Verified across charts (1995-08-22
      → 3 Kendra-Trikona pairs; 2000-01-01 → Dharma-Karmadhipati + Neecha-Bhanga; test chart
      1990-05-15 → none, card shows the empty note).
- [x] **More dasha systems.** Added **10** systems to `SUPPORTED_DASHAS` + `get_dasha_periods`,
      all normalizing to the existing flat maha-period shape (graha-lord vs rasi-sign),
      verified to return dated periods on the test chart: **graha** — Shodasottari (8),
      Dwadasottari (8), Panchottari (7), Shatabdika (7 — `graha/sataatbika.py`); **raasi** —
      Kendradhi-Rasi (24), Sudasa (23), Drig (24 — takes `planet_positions,dob,tob`, special-
      cased), Chara (12), Sthira (12), Trikona (12). All use `dhasa_level_index=1` for the flat
      maha list. They auto-appear in the Dhasa page's "Other Dasha Systems" picker (labels come
      from the backend, no i18n needed). Now 14 systems total (`/dasha-systems` count = 14).
- [x] **Sudarsana Chakra** (its own renderer, per owner). `get_sudarsana_chakra(…,year_offset)`
      + `POST /api/astrology/sudarsana-chakra`: the annual (solar-return) chart for
      `year_offset` past birth (0 = natal, via `drik.next_solar_date`), returned as one planet
      set + three reference lagnas (Lagna / Chandra / Surya). A collapsible **Sudarsana Chakra**
      section on the Dhasa page renders the three wheels as three Kundalis (North/South toggle,
      selected ayanamsa) with a ±year stepper. Simplified surface (three ascendants) rather than
      the engine's rotating house-lists — clean reuse of the existing `Kundali`.
- [x] i18n: `dhasa.sudarsana.*` (en; hi/sa fall back). Build + lint clean; all 10 dashas +
      raja-yogas + sudarsana verified live via authenticated HTTP.

### 9.5 Longevity / Ayur (P2) — jargon-light, with disclaimer (owner approved 2026-06-30)

Owner OK'd adding it provided it's gentle and clearly framed. `prediction/longevity.py →
life_span_range(jd, place)` returns a life-span band (short/medium/long ayu via the
classical Balarishta/Alpa/Madhya/Purna-ayu checks + Jaimini corrections).

Plan — **SHIPPED 2026-07-02**:
- [x] **Backend** `AstrologyCompute.get_longevity(dob, tob, place, lat, lon, tz, ayanamsa)`
      → the ayu *category* (Alpa/Madhya/Purna) + the three contributing sign-pair verdicts
      (Lagna-lord vs 8th-lord, Lagna vs Moon, Lagna vs Hora-lagna). NOT a death date/age.
      Ayanamsa reset after. **KEY:** the engine's `longevity.life_span_range` has a Py3 bug
      (`counter.keys()[0]` crashes in the all-three-agree branch — which is exactly the test
      chart's case), so we **reimplement the tiny aggregation** (reproducing the movable/fixed/
      dual `_get_aayu` matrix, a pure classical rule) while reusing the same chart inputs
      (`charts.rasi_chart`, `house.house_owner_from_planet_positions`, `drik.hora_lagna`) — no
      edit to vendored `src/`.
- [x] **Endpoint** `POST /api/astrology/longevity` (auth).
- [x] **Frontend**: a card on the **Advanced** page (not its own page) titled "Ayu — vitality
      indication" with an intro + a 3-segment band highlighting Alpa/Madhya/**Purna**, a factors
      table, and an explicit disclaimer (conditional, multi-factorial, never a death date/medical
      advice). Loads independently (doesn't gate the page spinner).
- [x] AI: published as a `get_longevity` smart-lookup **tool** with an explicit guardrail in its
      description ("use ONLY when the person explicitly asks about vitality/longevity, frame it
      gently as conditional"). i18n `advanced.longevity.*` (en; hi/sa fall back). Verified live:
      test chart → **Alpa** with the three Alpa factors. Build + lint clean.

### 9.6 Previously-parked engine capabilities — NOW SELECTED (owner ask 2026-07-02)

Owner asked to build the six formerly-parked items. Clarifying round answered 2026-07-02:
**(1)** Sphuta + full 37 Sahams + Argala → a **new dedicated "Sensitive Points" page**.
**(2)** **Both** the Vedic clock and the Vakra-gathi retrograde plot → their **own page**
(web SVG reimplementations of the desktop pyqtgraph widgets). **(3)** **Full treatment** —
each new page gets an on-demand AI reading + smart-lookup tool(s). **(4)** Surya-Siddhanta +
Hijri → **extend the existing Almanac/Panchanga** (SS as an alternate-engine toggle, Hijri
date shown). Follows the established pattern (thin `AstrologyCompute` method that server-
injects birth details + resets global state, auth endpoint, saffron page, on-demand AI via
`_resolve_cfg`, i18n, and a §8.9 smart-lookup tool). See **§11** for the live build log.

**Engine-entry notes pinned during the audit (2026-07-02):**
- **Sphuta** (`chart/sphuta.py`): ~15 sphutas — each `fn(drik.Date(y,m,d), (h,m,s), place)`
  returns `(sign, degree)`. Note `dob` must be a `drik.Date`, not a tuple.
- **Sahams** (`transit/saham.py`): 36 natal sahams — `fn(planet_positions, night_time_birth)`
  (a few take positions only → wrap in try/except TypeError); return a raw longitude.
- **Argala** (`chart/house.py → get_argala(house_to_planet_dict)`): returns `(argala,
  virodhargala)`, each 12 ascendant-relative rows × 4 (planet indices as strings) for the
  argala houses [2,4,5,11] / virodhargala [12,10,9,3].
- **Retrograde**: `drik.planets_in_retrograde(jd,place)` (list) +
  `drik.next_planet_retrograde_change_date(planet, Date, place)` (next station);
  `ui/vakra_gathi_plot.get_retrogression_orbit_data(planet)` is a pure-numpy epicycle
  (x,y) loop — reimplement server-side (no pyqtgraph), downsample for the SVG.
- **Vedic clock**: build from `drik.sunrise/sunset` + ghati math (1 ghati = 24 min from
  sunrise, 60/day) + reuse `drik.shubha_hora` for the running hora lord.
- **Surya-Siddhanta**: the vendored `panchanga/surya_sidhantha.py` is **buggy**
  (`kali_ahargana` calls `drik.vaara(jd)` with no `place`; `_planet_mean_longitude` does
  `.index` on a dict) — DO NOT call it. Instead use the reliable **`SURYASIDDHANTA`
  ayanamsa mode** (in `const.available_ayanamsa_modes`) as the alternate panchanga engine.
- **Hijri**: `panchanga/hijri.py` imports `pyIslam`/`hijridate` (not installed) at module
  top → can't import it. Reimplement the tiny place-independent **tabular** formula inline
  (`_islamic_from_jd_tabular`, pure arithmetic).

---

## 10. Owner-requested additions (2026-07-02)

### 10.1 Show Arudha padas (AL/UL/A2–A11) in the charts (P1) — SHIPPED 2026-07-02

**Correction 2026-07-02:** this item was originally written as "show *nakshatra* padas in the
charts", but the owner clarified they meant the **Arudha padas** — Arudha Lagna and the other
bhava arudhas — not nakshatra padas. (A first pass had implemented the nakshatra-pada version;
it was reverted and replaced with this.) The nakshatra-pada-on-cells idea is **dropped** (padas
already appear in the D1 nakshatra table where they matter).

The backend **already computes** the 12 bhava arudhas via `arudhas.bhava_arudhas_from_planet_positions`
(surfaced by `get_chart_details` → `arudha_padas`, and shown as a DataField grid on the Advanced
page), but they were **not drawn in the chart cells** — the North/South `Kundali` cells showed only
planet name + degree.

Owner decision (2026-07-02): show the arudhas **on the chart cells** (both North & South).

- [x] **Backend.** `get_chart_details` `arudha_padas` entries now also carry `sign` (1-based
      rasi, Aries=1) and `short` (compact chart label: **AL** for bhava 1, **UL** for bhava 12,
      else `A2..A11`) alongside the existing `bhava`/`label`/`sign_name`, so the frontend can
      place each marker in the right cell. Verified live (AL→Taurus, A2/A3 both →Scorpio, UL→
      Aquarius on the 1990-05-15 test chart — multiple arudhas per sign handled).
- [x] **Chart cells (North + South).** `NorthIndianChart` and `SouthIndianChart` gained
      `arudhas` + `showArudhas` props. For each rasi cell, the arudhas whose `sign` matches are
      appended as a distinct **italic temple-gold** item (North: one joined line `AL A7`, size
      floored & respecting the crowded-house graduated sizing; South: a `.si-pl-arudha` pill),
      clearly separated from indigo planets and the saffron lagna. Gated behind a **"Show arudhas"
      toggle** on the Birth Chart page (persisted `localStorage.showArudhas`, off by default,
      `Landmark` icon), sitting next to the aspects toggle.
- [x] **On the Rasi (D1) AND every divisional (varga) chart** (owner ask 2026-07-02, follow-up).
      Bhava arudhas are per-chart (they depend on that chart's lagna/positions), so each chart
      gets its **own** arudhas rather than reusing D1's: a shared `_format_arudha_padas()` helper
      shapes the raw `bhava_arudhas_from_planet_positions(...)` output, and it's now called on the
      D1 and D9 charts inside `calculate_birth_chart` (returned as `d1_arudha_padas` /
      `d9_arudha_padas`) and on each divisional chart inside `calculate_divisional_chart`
      (returned as `arudha_padas`). The Rasi chart sources its arudhas from the birth-chart
      response (dropping the separate `getChartDetails` call); the varga picker passes each
      varga's own arudhas (D1/D9 reused from the birth-chart response, others from the
      divisional-chart response) into the varga `Kundali`. Verified live that they differ per
      varga (AL → Taurus D1 / Cancer D9 / Aquarius D10 / Scorpio D60 on the 1990-05-15 chart).
- [x] i18n: added an `arudhas.showOnChart` / `arudhas.hideOnChart` block (en; hi/sa fall back).
      `npm run build` green, ESLint clean, locale JSON valid.
- [x] **AI capability — let the model use arudhas** (owner ask 2026-07-02). Mirrors exactly how
      graha drishti was wired (dedicated tool + pass-all section + system-prompt rule):
      - Backend `AstrologyCompute.get_arudha_padas(...)` — a focused slice of `get_chart_details`
        returning just the D1 bhava arudhas (AL/UL/A2..A11 with `sign`/`short`) + an explanatory
        `note`; ayanamsa set/reset like the others.
      - **Smart-lookup tool**: `get_arudha_padas` published as a tool in `tools.py`
        (`SECTION_TOOL["arudhas"]`, catalog "Arudha padas (AL/UL)" under Core chart) so the model
        can fetch it on demand; tri-state seed/tool/off honoured.
      - **Pass-all context**: default-on `sections["arudhas"]` in `chart_context.build_chart_context`
        → rendered as one compact line in `_render_context_block` (`AL Taurus, A2 Scorpio, …`).
      - **System prompt**: added rule 8 — use AL for the *perceived* self/image/status (vs the real
        Lagna), UL for the spouse.
      - **Frontend**: added `{ arudhas }` to the Ask page's `CONTEXT_SECTIONS` + `DEFAULT_SECTION_STATE`
        (defaults to "tool" in Smart-lookup). Verified: method + dispatch (12 padas), catalog,
        tri-state gating, pass-all render, prompt rule; backend clean, `npm run build` green.
      - **Table**: decided NOT to add another arudha table — the Advanced page already renders the
        full arudha grid, so the chart overlay + Advanced table + AI access cover it.

Follow-up (optional, not requested): a legend/tooltip explaining the AL/UL/A2.. labels.

### 10.2 Birth-time correction / rectification (P1) — full feature, experimental — SHIPPED 2026-07-02

Owner ask (2026-07-02): a birth date-time **correction** capability. The engine supports it
(BV Raman methods) — but PyJHora **explicitly flags it "experimental — accuracy not
guaranteed"** (`src/jhora/panchanga/README.md`, `const.py`), so this ships with a clear
disclaimer, framed as a *suggestion to verify*, never an authoritative correction.
Owner decisions (2026-07-02): build the **full feature** — all three methods (default
Nakshatra), the on-demand AI reading, and the apply-to-profile button — **with disclaimer**.

Engine entry points (verified in `panchanga/drik.py`):
- `_birthtime_rectification_nakshathra_suddhi(jd, place)` — **self-derives** the expected
  janma star from the birth-time ishtakaal and returns a corrected time (needs **no** known-
  star input, contrary to the original plan's `expected_nakshatra` assumption).
- `_birthtime_rectification_lagna_suddhi(jd, place)` and `_janma_suddhi(jd, place, gender)`
  only return a **yes/no "correction needed"** flag — no time. So the wrapper runs its own
  symmetric ±-search (mirroring the nakshatra loop) to produce a suggested time.
- Tunables: `const.birth_rectification_step_minutes` (0.25) × `birth_rectification_loop_count`
  (120) ⇒ searches ±30 min around the entered time.

- [x] **Backend** `AstrologyCompute.get_birth_time_rectification(dob, tob, place, lat, lon,
      tz, ayanamsa, method, gender=None)` (`astrology.py`) → suggested corrected time, the
      signed delta, which rule fired, before/after Moon & Lagna, and full before/after chart
      summaries (reuses `calculate_birth_chart`). Server-injects birth details + ayanamsa and
      **resets global state after**. Guards the experimental engine calls in try/except. **KEY
      gotcha pinned:** the nakshatra engine returns only a *time-of-day* tuple (no date), so a
      converged time that crossed midnight looks ~24 h away — the delta is wrapped into the
      nearest ±12 h to recover the true small signed shift (the search is bounded to ±30 min).
      janma without a gender returns a clean `failed` (→ 400), not a 500.
- [x] **Endpoint** `POST /api/astrology/rectify-birth-time` (auth), `BirthDetails` body +
      `method`/`gender`/`ayanamsa` query params. Returns 400 on bad input / non-success.
- [x] **Frontend** `BirthTimeRectificationPage.js` (route `/rectify`, dashboard card + drawer
      entry, `Clock4` icon), saffron/terracotta Vedic style. Method toggle (Nakshatra default /
      Lagna / Janma), a gender picker shown only for Janma (not stored on the profile), chart-
      style toggle. Output: entered-vs-suggested time + signed delta pills, a **prominent
      experimental disclaimer** (`.readonly-banner`), a **what-moved** before→after table
      (Moon star/pada + rising sign), the **before/after `Kundali` side-by-side**, and an
      **"Apply suggested time to this profile"** button (confirm dialog → `updateProfile` PUT,
      so the corrected time flows into every other chart).
- [x] **On-demand AI reading** `llm_service.explain_rectification` + `_build_rectification_prompt`
      (~200-250-word jargon-light note on *why* the suggested time fits + how to verify, safety
      footer, no death/disease/precise-date), model-config aware via `_resolve_cfg` +
      rate-limited. `POST /api/astrology/rectify-birth-time/explain` (`RectifyExplainRequest`);
      the page's reading card uses the model picked in Ask AI Astrologer.
- [x] i18n `nav.rectify`, `dashboard.features.rectify` (en/hi/sa) + full `rectify.*` block
      (en; hi/sa fall back). Verified: all three methods round-trip on test charts (nakshatra
      already-consistent on the 1990-05-15 True-Chitra chart; midnight-crossing case wraps to
      −5.75 min correctly; janma no-gender → 400); response JSON-serializable (~3.7 kB); backend
      imports clean + both routes registered; `npm run build` green (+3 kB); ESLint clean;
      locale JSON valid. **Default method = Nakshatra Śuddhi** (self-serve).

**FOLLOW-UP — event-based (interactive) rectification — SHIPPED 2026-07-02.** Owner clarified
they expected the app to *ask questions and rectify the DOB from the answers*, not just run the
silent śuddhi algorithm. Owner decisions: **known life events + dates** as the input,
**deterministic scoring with an AI explanation**, added as a **new mode on the same `/rectify`
page** (not a replacement). This is the classical life-events method.
- [x] **Backend** `AstrologyCompute.get_event_rectification(dob,tob,place,events,lat,lon,tz,
      ayanamsa,window_minutes=120)`. Given dated events, a **two-pass scan** (coarse 15-min over
      the clamped ±window, then fine 2-min around the best) scores each candidate birth time:
      for every event it finds the running **Vimsottari maha+bhukti** (built from
      `vimsottari.vimsottari_mahadasa` + `_vimsottari_bhukti`) and awards points when a period
      lord **rules / occupies** one of the event's significator houses (counted from the
      *candidate's* Lagna) or **is its natural karaka**, plus a small **Jupiter/Saturn transit**
      bonus. Both levers are birth-time-sensitive (house lords via Lagna; dasha balance via the
      Moon's natal fraction). Returns the winning time, signed delta, a 0-100 **fit %**, and a
      per-event **auditable match list**, plus the same before/after Moon/Lagna + charts.
      `EVENT_SIGNIFICATORS` (12 event types → houses + karakas) + `SIGN_LORD` added as module
      constants. Guards empty/invalid events → clean 400.
- [x] **Endpoints** `POST /api/astrology/rectify-birth-time/events` (compute) +
      `.../events/explain` (AI). `llm_service.explain_event_rectification` +
      `_build_event_rectification_prompt` narrate the *pre-computed* per-event matches (~220-280w,
      honest about the fit %, safety footer), model-config aware + rate-limited. New request
      models `RectifyEventsRequest` / `RectifyEventsExplainRequest` (+ `RectifyEventItem`); added
      `List` to the `typing` import.
- [x] **Frontend** — the `/rectify` page gained a top-level **Approach** toggle
      (By rule / By life events). Event mode: an events editor (type dropdown from 12 curated
      events + date picker, add/remove rows), a **search-window** picker (±2h / ±6h / whole day),
      a **Rectify from events** button, and a **"Why this time fits the events"** table (per event:
      Maha/Bhukti + the matched reasons). Reuses the shared what-moved table, before/after charts,
      apply-to-profile, and AI card (which calls the events-explain endpoint in this mode). New
      `api.js` `rectifyByEvents` / `explainEventRectificationAI`; `rectify.*` i18n extended (en;
      hi/sa fall back).
- [x] Verified end-to-end via `TestClient`: events endpoint 200 (1988-11-23 test chart, marriage
      2015 + career 2012 → suggests 23:25, fit 54%, per-event dasha matches shown), empty events →
      400; whole-day scan < 0.1s; `npm run build` green; ESLint clean; locale JSON valid.

**FOLLOW-UP — conversational (chat) rectification — SHIPPED 2026-07-02.** Owner asked for the
interview to also work as a **back-and-forth chat** ("ask questions and rectify"). Added a 3rd
**Conversational** mode on `/rectify`. The AI *only collects* the events; the deterministic
`get_event_rectification` engine still decides the time (stays auditable).
- [x] **Backend** `llm_service.rectification_chat(messages, collected_events, name, config)` — one
      interview turn. Strict-JSON prompt (`RECT_CHAT_SYSTEM` + `RECT_EVENT_TYPES` = the 12 engine
      event keys) → `{reply, events, ready}`; asks one event at a time, maps free text to a valid
      type + ISO date (partial year/month → mid-year/mid-month), returns the **full cumulative**
      event list, and sets `ready` at ≥3 events or when the user is done. Reuses `_extract_json`.
      **KEY:** small local models (gemma4:12b) returned an EMPTY body on later turns (done_reason
      length) — same issue the quiz hit — so the turn uses a **2048-token budget + one retry** on
      empty/unparseable output, then degrades gracefully (keeps prior events, re-asks). Endpoint
      `POST /api/astrology/rectify-birth-time/chat` (`RectifyChatRequest`/`RectifyChatMessage`),
      rate-limited, model-config via `_resolve_cfg`.
- [x] **Frontend** — `/rectify` **Approach** toggle gains **Conversational**. A start button seeds
      the opening question, then a chat log (reuses `components/chat/ChatBubble` + `ChatComposer`,
      new `.rectify-chat__log` CSS) with a "thinking…" bubble while the turn is in flight. Events
      the AI understands show as **chips** (`t(rectify.event.*)` + date); a **"Rectify from these
      events"** button (highlighted once `ready`) runs the shared event-rectify path. The result
      block, per-event match table, before/after charts, apply-to-profile and AI "why it fits" card
      are all shared with the events mode (keyed on `result.confidence != null`, not the mode).
      `api.js` `rectifyChat`; `rectify.*` i18n extended (modeChat/chatTitle/chatIntro/chatStart/
      chatThinking/chatPlaceholder/collected; en, hi/sa fall back).
- [x] Verified: chat endpoint 200 via `TestClient`; **live Ollama (gemma4:12b)** round-trip — the
      opening question, then "married Nov 2015, first job July 2012" correctly extracted
      `marriage 2015-11-20` + `career 2012-07-15` and asked a natural follow-up; `npm run build`
      green (+0.8 kB); ESLint clean; locale JSON valid.

---

## 11. Formerly-parked engine features (build log, 2026-07-02)

The six §9.6 items, owner-approved for a full build — **all SHIPPED 2026-07-03**. Decisions
+ engine notes are in §9.6.

### 11.1 Sensitive Points page — Sphuta + 36 Sahams + Argala (P2) — SHIPPED 2026-07-03
- [x] **Backend** `AstrologyCompute.get_sphuta` (12 sphutas → sign/degree/house — note the
      engine fns take a `drik.Date`, not a tuple), `get_sahams` (36 natal sahams, night-birth
      from natal sunrise/sunset, → sign/degree/house), `get_argala` (per-bhava argala +
      virodhargala planet lists with a net verdict). Each server-injects birth details + resets
      ayanamsa. Shared `_natal_jd_place` helper. `SPHUTA_DEFS`/`NATAL_SAHAMS`/`ARGALA_*` consts.
- [x] **Endpoints** `POST /api/astrology/sensitive-points` (aggregates all three) +
      `POST /api/astrology/sensitive-points-analysis` (AI reading via `_resolve_cfg`,
      rate-limited; `llm_service.analyze_sensitive_points` + `_build_sensitive_points_prompt`).
- [x] **Frontend** `SensitivePointsPage.js` (route `/sensitive-points`, dashboard card +
      drawer, `Crosshair` icon): Sphuta table, Sahams table, Argala table (net argala/
      virodhargala pill), on-demand AI reading card. `.sp-net*` CSS in Dashboard.css.
- [x] **Smart-lookup tools** (§8.9): `get_sphuta`, `get_sahams`, `get_argala` (in `ALWAYS_TOOLS`
      + `_DISPLAY` under a new "Sensitive points" category). Verified via `tools.dispatch`.
- [x] i18n `nav.sensitivePoints`, `dashboard.features.sensitivePoints`, full `sensitive.*`
      (en; hi/sa nav+card, body falls back to en).

### 11.2 Vedic Clock & Retrograde page — both visualizations (P2) — SHIPPED 2026-07-03
- [x] **Backend** `get_vedic_clock` (sunrise/sunset, day length, ghati/vighati snapshot,
      running hora lord via `shubha_hora`, tithi/nakshatra/yoga now) + `get_retrograde`
      (currently-retrograde grahas via `planets_in_retrograde`, next station dates via
      `next_planet_retrograde_change_date`, and the vakra-gathi epicycle (x,y) loop per planet
      recomputed server-side with numpy — no pyqtgraph — normalized to [-1,1]). `RETRO_PERIODS`
      const; Rahu/Ketu flagged perpetually retrograde.
- [x] **Endpoints** `POST /api/astrology/vedic-clock`, `POST /api/astrology/retrograde`,
      `POST /api/astrology/celestial-analysis` (AI reading; `analyze_celestial` +
      `_build_celestial_prompt`).
- [x] **Frontend** `VedicClockPage.js` (route `/vedic-clock`, dashboard card + drawer, `Timer`
      icon): a live SVG ghati/vighati clock — the hand ticks client-side by advancing the
      snapshot ghati by *real elapsed seconds* (1 ghati = 1440 s, timezone-independent, no
      device-tz math) — a shaded day-arc, a digital ghati:vighati + hora-lord readout; the SVG
      retrograde-loop plot with a planet picker; a retrograde status/stations table. `.vc-*` CSS.
- [x] **Smart-lookup tools** (§8.9): `get_vedic_clock`, `get_retrograde` (Timing category).
- [x] i18n `nav.vedicClock`, `dashboard.features.vedicClock`, full `vedicClock.*`.

### 11.3 Almanac extension — Surya-Siddhanta engine toggle + Hijri date (P1) — SHIPPED 2026-07-03
- [x] **Backend** `get_panchanga` gained a `system` param (`drik` default / `surya_siddhanta`
      → computes the limbs under the `SURYASIDDHANTA` ayanamsa mode, reset in `finally`; the
      vendored `surya_sidhantha.py` module itself is buggy so it is NOT called) and always
      returns the `hijri` date via the inline `_hijri_tabular` (pure arithmetic — `hijri.py`
      can't be imported, it needs pyIslam/hijridate). `GET /panchanga` + the `get_panchanga`
      smart-lookup tool pass `system` through.
- [x] **Frontend** `PanchangaPanel`: a Drik ⇄ Surya-Siddhanta engine toggle (persisted in
      `localStorage.panchanga_system`) + a Hijri date line. i18n `panchanga.engine/engineDrik/
      engineSurya/hijri` (en/hi/sa).
- [x] **Almanac AI day-guide** (owner ask 2026-07-03, follow-up): a plain-language reading of
      the day's panchanga + planetary hours (Abhijit/benefic-hora good windows, Rahu-Kalam/
      Yamaganda/Gulika to avoid, honours the SS engine + Hijri). Location-driven, NOT birth-
      chart bound → new `AlmanacAnalysisRequest` (place/lat/lon/tz/date/system + model fields,
      no `BirthDetails`) + `POST /api/astrology/almanac-analysis`; `llm_service.analyze_almanac`
      + `_build_almanac_prompt` (~250-300w, safety footer). Frontend: a self-contained
      `AlmanacReading` card at the bottom of `AlmanacPage` (own date picker, uses the page's
      active location + the persisted engine). `api.js analyzeAlmanacAI`; i18n `almanac.ai*`
      (en full; hi/sa title). Verified: endpoint registered, prompt assembles (~1.5k chars with
      Abhijit/Hijri/SS engine); build green (+325 B), eslint clean, locale JSON valid.
- [x] Verified 2026-07-03: all 5 new endpoints 200 via `TestClient` (dependency-override auth)
      on the 1990-05-15 chart — sphuta 12 / sahams 36 / argala 12; vedic-clock ghati+hora;
      retrograde now=[Mercury,Rahu,Ketu] + 240-pt loops; panchanga SS + hijri 1448 Muharram 17.
      Prompt builders assemble (~2.9k / ~1.3k chars). `CI=true` build green (+4.9 kB), ESLint
      clean, locale JSON valid. 22 tools total.

---

## 12. Settings page — single source of truth (P1, owner ask 2026-07-03)

Decision (owner 2026-07-03): **move ALL scattered controls into one Settings page** and
**remove the per-page copies** (single source of truth, not central-defaults-with-overrides).
Today these live as per-page dropdowns/toggles persisted ad-hoc in `localStorage`:
- **AI model/provider** (`ai_provider_type`, `ai_model`, `ai_base_url`, endpoint override) — Ask page.
- **AI context config**: Answer mode (`ai_mode`), Context sections tri-state (`ai_sections`),
  vargas to consult (`ai_vargas`) — Ask page.
- **Ayanamsa** (`ayanamsa`) — Birth Chart + threaded through most pages.
- **Chart style** North/South (`chart_style`) — Birth Chart / Transit / Compare / Varshaphal / etc.
- **Language** (`lang`) — LanguageSwitcher (Dashboard navbar + PageHeader).
- **Almanac engine** (`panchanga_system`), **varsha dasha system** (`varsha_dasha`), **aspects-on-chart** toggle, etc.
- **Per-user API keys** (already a modal on Ask; move into Settings → "AI & API Keys").

Plan:
- [x] **New `SettingsPage.js`** (route `/settings`, gear icon in the Dashboard navbar +
      NavDrawer). DONE 2026-07-03: tabbed **General** (language, chart style N/S, ayanamsa),
      **AI** (provider + model + endpoint, Answer mode, **Max response length slider** — see §12.1
      below, + links to API keys & AI Capabilities), **API Keys** (fold of the existing per-user
      encrypted-key set/replace/clear, masked status), **Almanac** (Drik/Surya-Siddhanta engine),
      **Account** (change-password form + logout). Saffron/indigo identity, `Settings.css`.
- [x] **Centralize the settings state**: DONE 2026-07-03: `contexts/SettingsContext.js`
      (`SettingsProvider`/`useSettings`) reads+writes the SAME historical `localStorage` keys
      (`lang`/`ayanamsa`/`chartStyle`/`panchanga_system`/`ai_provider_type`/`ai_model`/
      `ai_base_url`/`ai_mode` + new `ai_max_tokens`), so the Settings page is the canonical editor
      and every existing page keeps reading the values unchanged. Wired into `App.js` under
      Auth/Profile providers. Language changes drive i18next immediately.
- [x] **Remove the per-page controls (phase 2a/2b)** — DONE 2026-07-03: pages now consume
      `useSettings` read-only and their inline editors are gone. **Ayanamsa** dropdown removed from
      BirthChart + Advanced; the display/read-only pages (Transit/Varshaphal/Rectification/
      Sarvatobhadra/Compare/Compatibility/Dhasa/SensitivePoints/PanchaPakshi/Learn) read
      `settings.ayanamsa`. **Chart-style N/S** toggle removed from BirthChart/Transit/Varshaphal/
      Rectification; all chart pages read `settings.chartStyle`. **Almanac engine** (Drik/Surya)
      toggle removed from `PanchangaPanel` → `settings.panchangaSystem`. Backing localStorage keys
      unchanged (SettingsContext writes them), so nothing breaks; build + eslint green across all 13
      files. (Owner note: chart-style N/S is now Settings-only — trivial to re-add an inline
      quick-toggle if it's missed mid-task.)
- [x] **Remove the Ask-page AI-config cards (phase 2c)** — DONE 2026-07-03 (owner decision:
      **model + keys only**; keep answer-mode/sections/vargas as per-question controls on Ask).
      - Removed the **provider/model/endpoint selector card** — replaced with a compact read-only
        summary (current model + "Change in Settings" link); the model/provider/endpoint are set in
        Settings now. The page still reads `ai_provider_type`/`ai_model`/`ai_base_url` from the shared
        localStorage keys Settings writes (send path + regenerate-with-model unchanged), and keeps the
        provider list fetch for the regenerate-with-a-different-model menu + on-load model validation.
      - Removed the **API-keys button + modal** (managed in Settings → API Keys now); dropped
        `refreshKeyStatus`/`openKeysModal`/`handleSaveKey`/`handleClearKey`/`refreshProviders`, the
        key state, `KEY_PROVIDERS`, `PROVIDER_ICONS`, `handleProviderChange`, `showAdvanced`, and the
        `KeyRound` import. Build + eslint green.
      - **KEPT on Ask (per-question):** Answer mode (still per-conversation, locked after first turn),
        Context sections tri-state, and the vargas "Charts to Consult" card + question-based varga
        suggestions. These are question-specific context tuning, not global settings.
      - Note: the "view what was sent to the AI" inspector button was preserved (moved into the model
        summary card header).
- [x] i18n `settings.*` (en; hi/sa fall back) + `nav.settings`. DONE 2026-07-03.
- [x] **System-health tab (owner ask 2026-07-04).** DONE: surfaced the backend `/health`
      endpoint (previously never shown in the UI) as a new **Settings → System** tab.
      `astrologyService.getHealth()` (`GET /health`) is fetched on mount; the panel renders one
      status row per service — **API server** (`status==="healthy"`), **Astrology engine
      (PyJHora)** (`pyjhora_available`), **Local AI model (Qwen)** (`qwen_enabled`, optional),
      **Map location picker** (`map_picker_enabled`, optional) — each with a pill: green **OK**,
      grey **Off** for optional/disabled features, red **Down** for required ones. A **Re-check**
      button re-runs the fetch; an unreachable server shows a warning line instead. New
      `.settings-health-*` styles in `Settings.css`; `settings.tabs.system` + `settings.system.*`
      i18n (en full, hi/sa translated). Build + eslint green. Note: `/health` was thin at first
      (4 booleans); it now also probes Ollama and returns a `local_ai` block (see §22) — extend it
      further (DB/ephemeris-path/per-provider key readiness) and the panel picks up new checks
      automatically.
- [x] **AI Capabilities + language → Settings-only** (owner ask 2026-07-03). DONE: removed the
      **AI Capabilities** dashboard tile + its NavDrawer link (page still reachable via Settings → AI
      → "View AI capabilities"; route `/ai-tools` intact). Removed the **`<LanguageSwitcher>`** from
      the Dashboard navbar, the shared `PageHeader` (all inner pages), and the standalone Login/
      Register/ProfileSelection/SharedChart screens — language is changed in Settings → General now
      (i18next browser-language detection + persisted choice still apply; only the manual pre-login
      override is gone). Deleted the now-dead `LanguageSwitcher.js`/`.css`, the `.auth-lang`/
      `.profile-lang-switch` styles, and the unused `nav.aiTools`/`nav.language`/
      `dashboard.features.aiTools` i18n keys (en/hi/sa). Build + eslint green.

### 12.1 Max response length (output tokens) control (P1, owner ask 2026-07-03) — DONE 2026-07-03

Owner: expose a control so a user whose AI answers get cut off can raise the length; give them a
slider.
- [x] **Backend**: `ModelConfig.max_tokens` (optional) is now honored at every provider payload
      site — one `max_tokens = cfg.max_tokens or max_tokens` override in `_complete`, `stream_answer`,
      `_chat_once_openai/ollama/gemini`, and `_complete_chat` — so it flows through the pass-all,
      streaming AND smart-lookup (tool-loop) answer paths. `AskQuestionRequest.max_tokens` (+ the
      transit-chat request) carries it; `_resolve_cfg` sets `cfg.max_tokens` **clamped to 256..32768**
      (None → provider default 4096). Verified live on Ollama gemma4:e4b: `max_tokens=300` → exactly
      300 completion tokens; a tiny value clamps up to the 256 floor.
- [x] **Frontend**: a **Max response length slider** (512–8192, step 256) in Settings → AI with a
      "Use the model's default length" checkbox (0 = auto); persisted as `ai_max_tokens`. The Ask
      page reads it and sends `max_tokens` on every `streamAskQuestion` call (`api.js` stream body).
      Note: SSE streaming uses raw `fetch` so it also bypasses the §13 silent-refresh (tracked there).
- [x] FOLLOW-UP (DONE 2026-07-03): `max_tokens` now threads into **every** AI endpoint, not just
      Ask/transit-chat. Backend: added the optional `max_tokens` field to all remaining AI request
      models — `PredictionRequest` (already had it), Compatibility/Compare/Sarvatobhadra/Varshaphal/
      PanchaPakshi/SensitivePoints/Celestial/Almanac analyses, the three Rectify (explain/events-
      explain/chat) requests, and `QuizGenerate`/`QuizGrade`. No new plumbing: `_resolve_cfg` already
      reads `getattr(request, "max_tokens", None)` and clamps to 256..32768, so the field alone wires
      it through. Frontend: each page's `readModelConfig()` now returns
      `maxTokens: parseInt(localStorage.getItem("ai_max_tokens") || "0", 10) || undefined`, and every
      axios AI call in `api.js` sends `max_tokens: model.maxTokens || undefined`. Build + eslint green.

## 13. User account & auth improvements (P1, owner ask 2026-07-03)

**Root cause of frequent logout (found 2026-07-03):** `config.py:ACCESS_TOKEN_EXPIRE_MINUTES = 30`
and there is **no refresh token** — the JWT simply dies after 30 min and the app kicks you to
login. Decision: **refresh tokens + "Remember me"** (owner pick).

Plan:
- [x] **Refresh-token flow** (backend). DONE 2026-07-03: new `refresh_tokens.py` (`refresh_tokens`
      collection) — opaque `secrets.token_urlsafe(48)` stored **SHA-256 hashed** with
      `username/ttl_days/expires_at/revoked`; `issue/verify/revoke/revoke_all/rotate`. Access token
      stays short (`ACCESS_TOKEN_EXPIRE_MINUTES=30`); `_issue_token_pair()` mints access+refresh on
      register/login. `POST /api/auth/refresh` **rotates** (revokes the presented token, returns a
      new pair — single-use, so a leaked token can't be reused) and `POST /api/auth/logout` revokes.
      Config `REFRESH_TOKEN_EXPIRE_DAYS=30` / `REFRESH_TOKEN_SHORT_DAYS=1`. `Token` model gained
      `refresh_token`. Verified live (curl): register/login return both tokens; refresh rotates (old
      → 401, new → 200); logout revokes (→ 401).
- [x] **"Remember me" checkbox** on Login. DONE 2026-07-03: `remember_me` on Login/Register requests
      picks the 30d vs 1d refresh TTL; a "Keep me signed in" checkbox (default on) on `LoginPage`
      (i18n `auth.rememberMe`); Register always issues a durable (30d) session.
- [x] **Frontend silent refresh**. DONE 2026-07-03: `services/api.js` response interceptor — on a
      401 (non-auth call, once per request) it transparently `POST /auth/refresh`es (a single shared
      in-flight promise across concurrent 401s), stores the new pair, and retries the original
      request; only a *failed* refresh clears tokens + bounces to `/login`. Tokens via
      `setTokens/getRefreshToken/clearTokens` (both in localStorage — known XSS tradeoff vs httpOnly
      cookies, acceptable given the app already used localStorage bearers). `AuthContext` login/
      register take `rememberMe`; logout revokes the refresh token server-side (best-effort).
      This kills the "logged out every 30 min" pain. NOTE: the SSE **streaming** calls
      (`streamAskQuestion` etc.) use raw `fetch`, not axios — they bypass this interceptor, so a
      token that expires *mid-stream* still fails; low-impact, revisit if it bites (could pre-refresh
      before a stream).
- [x] **Change password** (logged-in). DONE 2026-07-03: `POST /api/auth/change-password`
      (auth-scoped) verifies current password, min-6 new, updates the hash, `revoke_all`s existing
      refresh tokens (logs out other devices) and returns a fresh pair so the current session stays
      in. `authService.changePassword` in api.js. Verified live (wrong-current → 400; correct →
      new pair + old refresh & old password both rejected). UI form → Settings → Account (§12).
- [x] **Profile/account management**. DONE 2026-07-03: Settings → Account now shows the account
      overview (username + **Member since** — `register` now stamps `created_at`; `GET /api/user/profile`
      already returned username/email). **Update email**: `PUT /api/auth/email` (validates format via
      regex, rejects an email already used by another account) + an email form. **Delete account**:
      `DELETE /api/auth/account` (password-confirmed, irreversible) **cascade-purges** every user-scoped
      collection — `saved_profiles/charts/user_settings/ai_conversations/ai_tool_traces/shared_charts/
      quiz_sessions` (by `user_id`) + `refresh_tokens` (by `username`) + the `users` row; a danger-zone UI
      with a typed-password confirm, then local logout → `/login`. Birth-profile CRUD already lived in
      ProfileSelection (unchanged). Verified live (curl, isolated `pyjhora_test` DB): register→email
      update (valid/invalid)→change-password→seed profile→delete→login 401, and a Mongo sweep confirming
      **0 leftover docs** across all 9 collections.
- [x] (P2) **Forgot / reset password** via email. DONE 2026-07-03: provider-agnostic SMTP
      (`email_service.py`, stdlib `smtplib` in a thread — no new dep; Gmail app-password/SendGrid/
      Mailgun/SES all work; **graceful no-op that logs the link when `SMTP_HOST` is unset**, so dev
      works). `password_reset.py` stores single-use, TTL'd, **hashed** tokens (mirrors
      `refresh_tokens`); any prior unused token for the user is invalidated on a new request.
      `POST /api/auth/forgot-password` (username OR email; **always** the same generic response so
      it can't enumerate accounts; IP-throttled via the login limiter) emails a
      `{APP_BASE_URL}/reset-password?token=…` link; `POST /api/auth/reset-password` consumes the
      token atomically (race-safe), sets the hash, `revoke_all`s sessions and returns a fresh pair so
      the user is signed straight in. Frontend: `ForgotPasswordPage`/`ResetPasswordPage` (+ routes,
      "Forgot password?" link on Login). Config: `SMTP_*`/`APP_BASE_URL`/`PASSWORD_RESET_TTL_MINUTES`
      in `config.py` + `.env.example`. VERIFIED in-process (TestClient): forgot→token→reset→old-pw 401/
      new-pw 200→token-reuse rejected→bad-token rejected. (Unblocks the email digest channel below.)
- [x] (P2) Optional niceties. DONE 2026-07-03: **"Log out other devices"** — `POST /api/auth/logout-all`
      (`revoke_all` then returns a fresh pair so *this* device stays in; frontend stores it via
      `setTokens`), button in Settings → Account. **Login brute-force rate-limit** — `ratelimit.login_*`
      (a per-client-IP failed-attempt window, default 10 fails / 15 min, env `LOGIN_RATE_MAX_FAILS`/
      `LOGIN_RATE_WINDOW_SEC`); the login endpoint 429s when tripped and clears the counter on success.
      Verified: 429 after threshold, blocks even the correct password until the window passes. **Password-
      strength hint on register** — a no-lib weak/fair/strong meter (length + character-class score) under
      the password field. (Keyed by IP not username to avoid a victim-lockout DoS. A full per-session
      *list* view isn't built — opaque hashed refresh tokens make it possible but it wasn't needed;
      "log out other devices" covers the practical case.)

## 14. Layman FAQ / Help page (P1, owner ask 2026-07-03) — SHIPPED 2026-07-18

> Shipping it was the easy half. Keeping it true is the standing rule at the top of
> this file: **every implementation ends with a pass over the Help / FAQ.**

A friendly, jargon-light FAQ so a non-astrologer understands what the app does.
Owner framing: **"think that a person is not an expert and we have to help him"** —
so the content assumes zero prior knowledge and explains every term where it
first appears.

- [x] **`HelpPage.js`** at `/help` (with `/faq` as an alias people type). 42
      questions across five areas: *Getting started* (what this is, what a birth
      chart is, why the exact time matters, what to do without one, Essentials vs
      Everything, and "do I have to believe in this?"), *Reading your chart*
      (what the square diagram actually shows, North vs South style, houses,
      signs, Rasi vs Navamsa, nakshatras, yogas/doshas, retrograde), *What each
      page does* (a one-line tour of all 16 features, each linking straight
      there), *The AI astrologer* (what it can see, Full context vs Smart lookup,
      which model, how far to trust it, where readings go), and *Privacy & your
      account* (what's stored, share links, API keys, emails, deletion).
- [x] **Maintainable by construction**: structure in `config/help.js`, words in
      the `help.*` i18n block keyed by id. Adding a question = one id + two
      strings; hi/sa fall back to English. `config/help.test.js` (11 tests) fails
      on an id with no text, on orphaned text no section uses, on duplicate ids,
      and on a relative link — so a half-added entry can't ship as a blank row.
- [x] **Entry points**: a "?" button in every page header (via `PageHeader`) and
      on the dashboard navbar, plus a Help entry in the nav-drawer footer beside
      the other always-available actions — it isn't a feature, it's the way out
      when a feature doesn't make sense.
- [x] **Glossary** rendered from `constants/glossary.js`, the same table the
      hover definitions use, so the two can't drift.
- [x] Search filters on the rendered question + answer text (not our ids), and
      answers collapse by default so the whole list stays scannable. `#id` in the
      URL opens and scrolls to one answer — which is what makes the optional
      contextual links possible.
- [x] **Contextual "?" links** — DONE 2026-07-18. Rather than editing 30+ pages,
      the anchor is **derived from the route**: `helpAnchorForPath()` reverse-maps
      the `to` links already in the outline, and `PageHeader` sends its "?" to
      `/help#<anchor>`. One change covers every page, and a new feature gets a
      contextual "?" the moment it joins the tour.
      Resolution order: the feature tour first (that's the "what does this page
      do?" answer), then any **unambiguous** match elsewhere — `/ask-astrologer`
      is explained once in the AI section so it resolves, while `/settings` is
      referenced six times and deliberately falls back to the top of the FAQ
      rather than jumping somewhere arbitrary.
      The tour was completed to all 34 feature pages (18 blurbs added), and
      `help.test.js` now **fails if a feature is added without one** — so the
      guard, not diligence, is what keeps every "?" specific.

**Verified:** 152 frontend tests pass, prod build clean, `/help` serves and the
content is present in the built bundle.

## 15. UI redesign — compact density + tabs (P1, owner ask 2026-07-03) — SHIPPED 2026-07-18

Owner feedback: tiles/cards and their content are **too big**; wants a **more compact** layout and
**tabbed sections** (e.g. one page with tabs for *Nakshatra Information*, *Panchanga*, *Yogas/Doshas*,
etc.), and busy pages **tabbed on desktop**. **Keep the saffron/cream Vedic identity** (no wholesale
re-theme — owner reaffirmed the existing look).

**Process (owner directive 2026-07-03): build a MOCK first, get it verified, THEN do the real
implementation.** Do not start converting real pages until the mock is approved.
- [x] **Density/compact pass** — SHIPPED. Mock built and approved (two rounds:
      v1, then v2 rebuilt once the app had grown to 39 features and gained a dark
      theme). The compact scale lives in `App.css` as density tokens
      (`--card-pad`, `--card-radius`, `--tile-*`, …) consumed by
      `Shared.css`/`Dashboard.css`, so the app re-scales from one place.
- [x] **Tabbed layout** — SHIPPED. Owner picked the **saffron pill** (over the
      underline variant I recommended). Shared `<Tabs>` + `useTabs`
      (`components/Tabs.js`) with the resolution rules as pure, unit-tested
      functions in `config/tabs.js` (17 tests).
- [x] **Owner verified the mock** → decisions captured: compact density; saffron
      pill; the six-tab Birth Chart grouping; full rollout; tab state in the URL;
      restyle the three existing bars; hide the Advanced tab in Essentials.
- [x] **Real implementation** — rolled out page by page, verifying the prod build
      after each.

### How it works
- **Tab state lives in the URL** (`?tab=`), so Back/Forward work, refresh keeps
  your place, and a tab is linkable — load-bearing because AI readings and
  digests already deep-link into pages. Settings' pre-existing one-way `?tab=`
  keeps working: same parameter, now two-way. A second bar on one page takes its
  own key (Compatibility uses `?tab=` + `?system=`).
- **`advanced: true` tabs are hidden in Essentials**, *except* when the URL names
  one — deep-links must never dead-end, mirroring `AdvancedNotice`.
- The initial resolve never writes the URL, so arriving on a page costs no
  history entry.

### Density is a preference, not a decree (owner ask, 2026-07-18)
Settings → General → **Display density**: Compact / Comfortable, applied
instantly and synced across devices like theme. `:root` is compact;
`:root[data-density="comfortable"]` restores the pre-§15 spacing. Also added
`density` to the backend `PREFERENCE_KEYS` whitelist — without it the server
drops the key silently and the choice never leaves the browser.

### Pages tabbed
Settings (10) · Admin (3) · KP (2) — these three already had **divergent**
hand-rolled bars (`.settings-tabs` pill on `--border-color`, `.admin-tabs`
underline on `--border`, KP a segmented control); unifying them deleted the
duplication. Then Birth Chart (6: Chart / Nakshatra & Lagna / Panchanga / Yogas
& Doshas / Aspects / Advanced), Compatibility (two bars), Chakras (4),
Sensitive Points (3), Planetary Strength (4). Per-page AI reading cards stay
**outside** the tabs so they remain visible on every section.

### Where tabs deliberately do NOT go
The mock's rollout table ranked pages by counting `ui-card-header`, which
overstated the work twice over — worth recording so it isn't re-derived:
- **Segmented form controls, not navigation**: Varshaphal's dasha system, Period
  digest's solar/lunar basis, Tithi Pravesha's window rung, Rectification's
  method. They carry `role="group"`/`aria-pressed` and select a *value*. Styling
  them as pills would misreport what they do.
- **Sub-headings inside one card**: Jaimini and Varshaphal use
  `ui-card-header--sm` within a single Card; tabbing would fragment it.
- **Too few real sections**: Nakshatra Profile (syllables live inside the
  attributes card, leaving two sections) — a tab would hide Tarabala for no
  scroll saving.
- **Side-by-side by design**: Compare Charts shows two charts together; tabs
  would hide half the comparison.

## 16. New feature ideas — engine-grounded backlog (P1/P2, owner ask 2026-07-03)

Owner prioritized (2026-07-03): **Muhurta, Prashna, Daily digest/notifications, KP** first; the rest
are the fuller brainstorm. All are grounded in what `src/jhora/...` already supports (audit engine
entry points before building each, same pattern as §9/§11: thin `AstrologyCompute` method that
server-injects birth details + resets global state, auth endpoint, saffron page, on-demand AI via
`_resolve_cfg`, i18n, and a §8.9 smart-lookup tool).

**Prioritized (owner pick):**
- [x] **Muhurta / electional astrology** (P1). DONE 2026-07-03: `AstrologyCompute.get_muhurta(
      activity, start, end, place…)` scans each day in the range (capped 31), scoring it from the
      Panchanga — per-activity favourable **nakshatra** (classical lists per activity:
      general/marriage/travel/business/housewarming/education/medical) + **vaara** + **tithi**
      (Rikta & Amavasya penalised) + **yoga** (the nine inauspicious yogas penalised) + Vishti-karana
      penalty — then for non-"avoid" days extracts concrete **windows**: the Abhijit muhurta (skipped
      for marriage/travel per tradition) + the benefic planetary **horas** (Moon/Mercury/Jupiter/
      Venus) that don't overlap Rahu-Kalam/Yamaganda/Gulika. Returns per-day ratings + a ranked
      `best_windows` list. Reuses `get_panchanga`+`get_planetary_hours`; new constants
      `MUHURTA_*`/`MUHURTA_ACTIVITIES`. `POST /api/astrology/muhurta` (data) + `.../muhurta-analysis`
      (AI rationale via `_build_muhurta_prompt`). Frontend `MuhurtaPage` (route `/muhurta`, card +
      drawer, `CalendarCheck`): activity picker, date range, best-windows list (quality chips),
      day-by-day grid, AI rationale. Also a §8.9 smart-lookup tool `get_muhurta`. Verified live
      (marriage 07-05→07-12 → 8 days, 12 windows). i18n `muhurta.*` (en; hi/sa nav+card labels).
- [x] **Prashna / horary** (P1). DONE 2026-07-03: `AstrologyCompute.get_prashna(question, date,
      time, place…)` casts a chart for the **moment the question is asked** (defaults to now + here)
      by reusing `calculate_birth_chart`, layering the day's Panchanga + running hora lord for
      classical horary context. `POST /api/astrology/prashna` (chart) + `.../prashna-analysis`
      (returns `{reading, chart}`; `_build_prashna_prompt` reads it Prashna-style — Ascendant =
      querent, Moon = mind/matter, house/lord = outcome, with a likely-yes/no/mixed answer + timing).
      Frontend `PrashnaPage` (route `/prashna`, card + drawer, `HelpCircle`): question box → casts
      using the querent's **browser geolocation** (falls back to the profile place), renders the
      moment-chart via the shared North/South `Kundali` + the horary reading side by side. Verified
      live. i18n `prashna.*`.
- [x] **Daily digest & notifications** (P1). DONE 2026-07-03 — all three channels:
      - **In-app "Today"** — `AstrologyCompute.get_daily_digest(dob,tob,place…)` assembles the day's
        Panchanga + running Vimsottari dasha (flagging a Bhukti change within 30 days) + headline
        transits (Sade-Sati by Saturn's house-from-Moon, Jupiter-from-Moon, retrogrades, next Jup/Sat
        ingress) into a `highlights` list + structured sections. `POST /api/astrology/daily-digest`
        (+ `.../daily-digest-analysis` for a warm AI reading via `_build_daily_digest_prompt`).
        Frontend `DailyDigestPage` (route `/daily-digest`, card + drawer, `Sun`): highlights, panchanga
        / dasha / transit cards, AI reading.
      - **Email (opt-in)** — reuses the §13 SMTP layer. `notifications.py` stores per-user prefs
        (`user_settings.notifications`: daily_digest/email/push/profile_id/hour) + `push_subscriptions`.
        `POST /api/notifications/digest/send` computes the chosen profile's digest and delivers on the
        enabled channels (a scheduler/cron — or the "send me a test now" button — calls it).
      - **PWA push** — Web Push via VAPID (`pywebpush`, added to requirements; **graceful no-op when
        VAPID keys unset** → subscribe endpoints 503). `sw.js` gained `push`/`notificationclick`
        handlers; `utils/push.js` subscribes the SW + registers the subscription
        (`POST /api/notifications/push/(un)subscribe`). Prefs UI: a new **Settings → Notifications**
        tab (master switch, profile/hour pickers, email + push toggles with availability badges, test
        button). Config: `VAPID_*` + `python -m notifications genkeys` (now prints **single-line**
        base64url keys that drop straight into `.env`). Verified live (prefs get/set, push subscribe
        503 when unset, digest highlights).
      - **Scheduler** — DONE 2026-07-03: an opt-in in-process asyncio scheduler (`scheduler.py`, env
        `DIGEST_SCHEDULER_ENABLED`/`DIGEST_SCHEDULER_INTERVAL_MINUTES`, started in the app lifespan)
        delivers each opted-in user's digest **once a day at their preferred local hour** (interpreted
        in the target profile's tz). Multi-worker/multi-tick safe: it **atomically claims** the day via
        a conditional `find_one_and_update` on `user_settings` (`notifications.last_sent_date != today`)
        so only the winner sends. Delivery logic is shared with the manual endpoint via a new `digest.py`
        (`send_digest_for_user`). A deployer can leave the scheduler off and cron `/digest/send` instead.
        Verified: tick sends once + claims the date, a second tick no-ops, wrong-hour users are skipped.
      - **FOLLOW-UP 2026-07-17 (digest quality + per-recipient delivery):**
        (1) **Per-profile delivery email** — `SavedProfile.notify_email` (+ `SaveProfileRequest`,
            save/update routes, ProfileContext, ProfileSelectionPage form field `profile.notifyEmail*`
            in en/hi/sa). At send time `send_digest_for_user` **groups blocks by recipient**: a subject
            with their own address gets a personal email carrying only their section(s); everyone else
            stays in the owner's **combined** copy, which always covers all profiles. Push stays
            owner-only. Returns `sent.recipients` count.
        (2) **Shared-sky de-duplication** — `_split_highlights` sorts each block's lines into *sky*
            (panchanga headline, `Retrograde now:`, `… enters … on YYYY-MM-DD` ingresses) vs *personal*
            (dasha, Sade-Sati, Jupiter/Saturn-from-Moon, pravesha lagna, Tajaka yogas). `_shared_sky`
            hoists the common set into ONE "Across the sky today" header when 2+ blocks match, else
            falls back to full per-section (safe when days differ). Renderers updated.
        (3) **One clock for every profile** — `observer_clock(user_id, profiles)` now falls back to the
            first profile's birth offset (via `_offset_clock`) when no current location is set, so a
            multi-profile digest never straddles two calendar days (was: each profile derived its own
            "today" from its own birth tz). Current location still wins.
        (4) **De-clichéd prompts** — `_build_daily_digest_prompt` + `_build_period_digest_prompt`
            demote the shared sky to background context, center the reading on each chart's
            *distinguishing* signal, ban restating mechanical facts verbatim + the stock phrases
            ("slow down", "trust the timing", "audit your projects", "bridge period", …) and the fixed
            "Today's alignment of…" opener, and ask for varied flowing prose over the old bold-labelled
            3-beat template. Tests: `tests/test_digest.py` (7, pure — split/hoist/render/offset-clock).
      - **FOLLOW-UP 2026-07-17 (consent + unsubscribe + Settings input polish):**
        (5) **Double opt-in consent** — new `digest_recipients.py` collection tracks per
            `(owner, email)` state `pending|confirmed|unsubscribed` with a long-lived cleartext link
            `token` (low-sensitivity capability). Saving/updating a profile whose `notify_email` is
            *external* (≠ owner account email) calls `_invite_recipient_if_external` →
            `digest_recipients.ensure` + `email_service.send_digest_confirmation` (once; a standing
            decision incl. opt-out is never re-invited). `send_digest_for_user` now **only** delivers
            a per-recipient copy when status==confirmed (pending/unsubscribed/uninvited are skipped;
            they still appear in the owner's combined copy). Every recipient email carries an
            unsubscribe footer (`email_service.digest_footer_{text,html}`).
        (6) **Public no-auth endpoints** `GET /api/digest/confirm|unsubscribe?token=` (in
            routes/notifications.py; snapshot regenerated). Frontend public pages
            `DigestConsentPage` at `/digest/confirm` + `/digest/unsubscribe` (mode prop), i18n
            `digestConsent.*` (en/hi/sa). Links point at `APP_BASE_URL` (frontend, mirrors reset).
        (7) **Recipient status surfaced** — `list_profiles` attaches `notify_status`
            (owner/pending/confirmed/unsubscribed); ProfileSelectionPage shows a pill on the card.
        (8) **updateProfile no longer wipes notify_email** — ProfileContext omits the field unless
            passed; PUT route only `$set`s it when `"notify_email" in model_fields_set` (rectification
            path was silently erasing it).
        (9) **Settings input look&feel** — `.settings-input` had NO base style → browser-default white
            box on dark theme (hit the API-access token label AND the calendar profile select); added a
            themed base mirroring `.control-input`. `.location-search-input` set a border but no bg/color
            → same white box; added `background:var(--surface)`+`color:var(--text-primary)`+placeholder.
            All token-only (tokens.test.js green).
        Tests: `tests/test_digest_recipients.py` (5, in-memory fake Mongo via asyncio.run). Suites
        green (backend 279, frontend 116).
      - **FOLLOW-UP 2026-07-17 (the four content ideas):**
        (10) **Daily action window** — `get_daily_digest` now calls `get_muhurta_subtools` and, via
             `_next_good_window` (linearises the day+night Choghadiya past midnight), picks the next
             auspicious window from the observer's `current_time`; emits `action_window` + a
             "Favourable window today: …" highlight (classed as SKY so it hoists). Daily prompt gets it
             as an optional anchor for the concrete suggestion.
        (11) **Per-person email deep-link buttons** — `_render_html/_render_text` take `app_url`+
             `open_path`; each section ends with "Open X's reading" + "Ask about the day" buttons
             carrying `?profile=<id>`. New global ProfileContext effect selects the profile from
             `?profile=` on any page (so the link lands on that chart).
        (12) **Weekly cadence per profile** — `SavedProfile.digest_frequency` ("weekly"|None=daily);
             `_clean_frequency` in the routes; `send_digest_for_user` skips weekly profiles on the
             *daily* cadence unless `_is_monday(observer)`. Form select + i18n `profile.freq*`.
        (13) **What changed since your last digest** — `digest_signals` collection snapshots
             {retro set, maha, bhukti, sade_sati} per (user, profile); `_diff_signals` yields "since
             last time" lines (empty on first-ever, no fabrication), rendered "Since your last digest"
             and fed to the daily prompt to LEAD with. Daily cadence only; advances the snapshot each send.
        Tests: test_digest.py now 15 (window/monday/sky/signal-diff). Backend 295, frontend 116 green.
      - **FOLLOW-UP 2026-07-17 (per-subject current location + UI polish):**
        (14) **Per-profile "lives now"** — `SavedProfile.current_location` (same {place,lat,lon,zone,
             source} shape as the account-level; zone derived server-side via `timezones.zone_at` in
             `_resolve_current_location`). `_profile_block` builds a per-profile clock from it
             (`_zone_clock`, factored out of `observer_clock`) and it OVERRIDES the shared observer for
             that section, so a subject abroad gets their own today; the weekly-Monday gate uses the
             subject's own clock too. Form: a second `LocationSearch` ("Lives now") + set/clear display
             + i18n `profile.currentLocation*`. Refactored the form's 3 drifted reset literals into one
             `EMPTY_FORM` const (they were missing notify_email/digest_frequency).
        (15) **Formatting fixes** — `.settings-test-row` had NO css so the "Send a test …" links ran
             together ("nowSend…") → stacked flex-column; mobile `.settings-row{align-items:stretch}`
             was ballooning the inline `.settings-segment` toggles (View/Appearance) full-width with an
             empty track → `align-self:flex-start` under the 640px query.
        Tests: test_digest.py=17 (+zone_clock). Backend 295, frontend 116 green.
- [x] **KP system (Krishnamurti Paddhati)** (P2→P1). DONE 2026-07-04 (full, incl. horary — owner
      pick). `AstrologyCompute.get_kp_details(dob,tob,place…)` forces the **KP (Krishnamurti)
      ayanamsa** and returns, for the Ascendant + all nine grahas, the sign / star (nakshatra) / sub
      / sub-sub lord (via PyJHora's `utils.kp_lords_for_longitude`), the **12 Placidus cuspal
      sub-lords** (`drik.bhaava_madhya_kp`), the **four-fold house significators** (A = planet in the
      star of a house's occupant, B = occupants, C = planet in the star of the owner, D = owner —
      computed from the rasi chart) and the current **Ruling Planets** (day-lord + Moon & Ascendant
      sign/star/sub lords). `get_kp_horary(number 1-249,…)` looks up the classical `prasna_kp_249_dict`
      to fix the horary Ascendant's sign/star/sub, casts the planets for the moment (now+here) and
      reads the ruling planets. Endpoints `POST /api/astrology/kp`, `.../kp-analysis`, `.../kp-horary`,
      `.../kp-horary-analysis` (AI via `_build_kp_prompt` / `_build_kp_horary_prompt`). New module
      helpers `_kp_lords` / `_kp_significators` / `_kp_ruling_planets`. Frontend `KPPage` (route
      `/kp`, card + drawer, `Compass`): **Natal KP** tab (sub-lord table, cuspal sub-lords, house
      significator grid, ruling-planet pills, AI reading) + **Horary** tab (number 1-249 + question →
      casts using browser geolocation, renders the moment-chart on the shared North/South `Kundali`
      + judgement). §8.9 smart-lookup tool `get_kp`. i18n `kp.*` (en; hi/sa nav+card). Verified live
      (KP details, horary #108, HTTP 200 through the app).

**Fuller brainstorm (P2, unprioritized — pick as capacity allows):**
- [x] **Muhurta sub-tools**: Tarabala/Chandrabala, Panchaka, choghadiya. DONE 2026-07-03:
      `AstrologyCompute.get_muhurta_subtools(date, place…, birth_dob/tob…)` returns the day's
      **Choghadiya** (8 day + 8 night parts from sunrise/sunset with the weekday-driven rota, each
      tagged good/neutral/bad + a "current" flag), the **Panchaka** dosha ((tithi+nakshatra+vaara+
      lagna) mod 9 → Mrityu/Agni/Raja/Chora/Roga or Panchaka-rahita, plus a Moon-in-last-5-nakshatras
      note), and — when birth details are passed — the personal **Tarabala** (engine `count_stars`
      from the natal star to today's star → the 9 taras + quality) and **Chandrabala** (transit Moon
      counted from the natal Moon → favourable 1/3/6/7/10/11). New constants `TARABALA_NAMES`/
      `CHANDRABALA_*`/`PANCHAKA_*`/`CHOGHADIYA_*` + `_choghadiya_sequence`. `POST /api/astrology/
      muhurta/subtools` (no AI — factual tables). Added as a **"Day tools"** section on `MuhurtaPage`
      (date picker → status cards for Panchaka/Tarabala/Chandrabala + day/night Choghadiya lists),
      passing the selected profile for personalization. i18n `muhurta.subtools.*` (en; hi/sa fall back).
- [x] **Bhava/house-cusp chart (Sripati/Placidus)** — DONE 2026-07-04, see **§18**. Cusp-based
      Bhava Chalit chart (Sripati/Placidus/KP/Equal) alongside the whole-sign Rasi chart.
- [x] **Jaimini deep-dive**. DONE 2026-07-04. `AstrologyCompute.get_jaimini(dob,tob,place…)` surfaces
      the **8 Chara Karakas** (Atma…Dara, ranked by longitude via `house.chara_karakas`, each with its
      D1 sign + house), the **Karakamsa** (the Atmakaraka's Navamsa sign — read as a second ascendant
      for the soul's agenda) and **Swamsa** (D9 Lagna), each with its occupants and **Jaimini
      rasi-drishti** aspects (`house.aspected_planets_of_the_raasi` on the D9), plus the **Argala /
      Virodhargala** (intervention vs counter) on the Lagna & 7th (`house.get_argala`). `POST
      /api/astrology/jaimini` + `.../jaimini-analysis` (AI via `_build_jaimini_prompt`). Frontend
      `JaiminiPage` (route `/jaimini`, card + drawer, `Layers`): Chara-karaka table, Karakamsa/Swamsa
      cards, argala table, AI reading. §8.9 tool `get_jaimini`. i18n `jaimini.*` (en; hi/sa nav+card).
      (Arudha padas + Chara karakas already existed on the Advanced page; this adds the Karakamsa-
      centred reasoning the item asked for.) Verified live.
- [x] **Nadi / Bhrigu-style yearly markers**. DONE 2026-07-03 (engine support exists —
      `drik.bhrigu_bindhu_lagna` + `next_planet_entry_date`). `AstrologyCompute.get_bhrigu_markers(
      dob,tob,place…, from_age, years)` gives two grounded, clearly-labelled classical devices:
      (1) the **Nadi annual progression** — the one-sign-per-year advance from the natal Moon (age 0 =
      Moon sign; each year's "marker sign" + its lord + the natal planets sitting there, flagging the
      Bhrigu-Bindu and Moon-sign years); and (2) **Bhrigu Bindu activations** — the natal Bhrigu Bindu
      (Rahu–Moon midpoint, sign/deg/house-from-Lagna) plus the next Jupiter & Saturn ingresses into the
      Bhrigu-Bindu and Moon signs as the turning-point trigger dates. `POST /api/astrology/bhrigu-markers`
      + `.../bhrigu-markers-analysis` (`_build_bhrigu_markers_prompt`, framed as an indicative aid not a
      fated forecast). Frontend `BhriguMarkersPage` (route `/bhrigu-markers`, card + drawer, `Waypoints`):
      horizon picker (8/12/20/30 yrs), BB info pills, progression grid, activations list, AI reading.
      New constant `RASI_LORDS`. i18n `bhrigu.*` (en; hi/sa nav+card labels).
      FIX 2026-07-03: the activations used `drik.next_planet_entry_date` which micro-steps 0.01 day —
      finding Saturn's *next* entry into a sign it just left scanned ~29 yrs (~12 s/call, ~20-30 s for
      the 4 calls) → intermittent request timeout ("Couldn't compute the markers"). Replaced with a
      local coarse-scan (1-day steps, safe for slow grahas <0.25°/day) + bisection to the hour, capped
      at one Saturn cycle (~36 yr); ~0.2 s/request now, dates verified identical to the old engine. Also
      fixed the activations-list formatting (date + text ran together — the `.detail-list`/`.kv-*` combo
      didn't space `<li>` children) with a dedicated `.bhrigu-activation` flex row.
- [x] **Transit calendar / ephemeris view** — DONE 2026-07-04, see **§18**. Daily sidereal
      ephemeris grid + a sign-ingress calendar over a selectable window (30/60/92 days).
- [x] **Remedies suggestions** (gemstones/mantras/deities per weak planet). DONE 2026-07-03:
      `AstrologyCompute.get_remedies(dob,tob,place…)` flags a planet as weak/afflicted when it is
      **debilitated** (from hard-coded exaltation/own-sign tables), **shadbala-deficient** (reuses
      `get_shadbala`, ratio < 1.0) or in a **dusthana** (6/8/12 from Lagna), then emits the curated
      traditional remedy per graha — gemstone, beeja mantra (+japa count), presiding deity, weekday,
      charity (daana) and colour — from a new `REMEDIES_TABLE` (Sun…Ketu) with `EXALTATION_SIGN`/
      `OWN_SIGNS`. Also returns a per-planet dignity+strength overview. `POST /api/astrology/remedies`
      + `.../remedies-analysis` (`_build_remedies_prompt` — leads with the gentle upayas, warns gemstones
      need qualified consultation). Frontend `RemediesPage` (route `/remedies`, card + drawer, `Gem`):
      remedy cards per weak planet, a dignity/shadbala table, AI reading, prominent
      traditional-guidance-not-advice banner. i18n `remedies.*` (en; hi/sa nav+card labels).
- [x] **Print-ready "full report" PDF** — DONE 2026-07-04, see **§18**. Single print-ready
      document (chart + D9 + positions + dashas + yogas/doshas + transits) → browser Save-as-PDF
      via `window.print()` + a `@media print` stylesheet.
- [x] **Chart-of-the-moment / "now" chart**. DONE 2026-07-04 (widget **+** standalone page — owner
      pick). `AstrologyCompute.get_now_chart(place,lat,lon,tz,current_time,current_tz,ayanamsa)` casts
      the current sky as a chart for now+here (reuses `calculate_birth_chart` at the present instant,
      like Prashna but no question) + the day's Panchanga + running hora lord. `POST
      /api/astrology/now-chart` + `.../now-chart-analysis` (AI via `_build_now_chart_prompt`).
      Frontend: `NowChartWidget` (a compact current-sky mini-kundali tile at the top of the Dashboard,
      browser-geolocation → falls back to profile place, silent on failure, links to `/now`) **and**
      `NowChartPage` (route `/now`, card + drawer, `Globe`): full moment-chart on the shared North/
      South `Kundali` + panchanga pills + Refresh + AI reading. i18n `now.*`. Verified live.
- [x] **Compatibility upgrades**. DONE 2026-07-04 (combined tabs — owner pick). `get_compatibility`
      now also returns **Dashakoota** (the South/Tamil 10-porutham via `Ashtakoota(method="South")` —
      adds Mahendra, **Rajju**, **Vedha** and Stree-Deergha to the Ashtakoot 8, score /10) and
      **Mangal (Kuja) dosha** for both charts with **cancellation nuances** (new `_mangal_dosha`:
      Mars in 1/2/4/7/8/12 from Lagna/Moon/Venus flags it; parihara from own/exalt sign, sign-specific
      house exceptions, and Jupiter conjunction softens it; both-Manglik → mutual cancellation
      verdict). `CompatibilityPage` gained a three-way tab bar (Ashtakoot / Dashakoota / Mangal) under
      the score box — the Ashtakoot koota grid, the Dashakoota porutham table (Rajju/Vedha shown), and
      per-partner Manglik cards with the cancellation list + verdict. i18n `compat.tabs/dashakoota/
      mangal.*`. Verified live (Dashakoota 7/10, both-Manglik cancellation).

## 17. Unified AI history — every AI reading/chat saved + reopenable (P1, owner ask 2026-07-03)

**Goal:** *Every* AI output across the whole app — not just the Ask-Astrologer/Transit chats — is
automatically saved to history, and clicking a history item takes the user **back to the actual page
that produced it and shows the exact saved reading** (a snapshot, no recomputation).

**Owner decisions (2026-07-03):**
- **Where:** BOTH a new **global History page** (all tools, filterable) AND per-page access on each
  tool (e.g. a "Recent readings" affordance / history control on the tool's page). Also: the current
  Ask-AI history already mixes in saved **Transit** chats — reconcile that into the unified model
  (don't leave a second, parallel history).
- **Click behavior:** show the **exact saved snapshot** — navigate to the source page, restore the
  saved inputs, and render the stored reading text verbatim. No re-running the chart/panchanga
  compute (avoids drift for time-relative tools like transits/digest).
- **Scope:** **Everything AI** — all ~20 one-shot `analyze*AI`/reading endpoints + both chats
  (astrologer, transit) + quiz + rectification interview/explanations.
- **Save trigger:** **Automatic** on every AI generation; user can **delete each item individually**.

**Current state (audit 2026-07-03):**
- Only chat threads persist, in the `ai_conversations` Mongo collection (`conversations.py`), tagged
  `source` = `"astrologer"` | `"transit"`. History UI is a **panel inside `AskAstrologerPage`**
  (filter all/astrologer/transit); clicking loads the thread *in that page* only.
- The ~20 one-shot readings (`analyzeVarshaphalAI`, `analyzePrashnaAI`, `analyzeMuhurtaAI`,
  `analyzeRemediesAI`, `analyzeBhriguMarkersAI`, `analyzeDailyDigestAI`, `analyzeSensitivePointsAI`,
  `analyzePanchaPakshiAI`, `analyzeSarvatobhadraAI`, `analyzeCompatibilityAI`, `compareChartsAI`,
  `analyzeAlmanacAI`, `analyzeCelestialAI`, `explainRectificationAI`/`explainEventRectificationAI`,
  `rectifyChat`, `generateQuiz`, `generatePrediction`, …) return their text **inline and are never
  persisted**. Backend endpoints live at `POST /api/astrology/*-analysis` in `main.py`; each just
  returns `ai_analysis` from `llm_service`.

**SHIPPED 2026-07-03 (core storage + global page + restore-on-open for all 14 AI tool pages).**
Owner follow-up answers baked in: (1) **pile up** a new history item per generation (no dedupe);
(2) retention cap **configurable via `.env`** (`AI_HISTORY_MAX`, default 100); (3) profile-less tools
group under a **"No profile"** bucket. Quiz keeps its own dedicated history/stats — intentionally NOT
double-stored here.
- [x] **Storage model** — reused the `ai_conversations` collection (option A). `conversations.py` adds
      a `SOURCE_META` registry (18 sources → `{label, route, kind}`, `kind` = `chat` | `reading`),
      `save_reading(...)` (one-turn user+assistant doc carrying `source`/`kind`/`route`/`context`/
      `profile_id`/`birth_details`), `prune_history(user)` (keeps newest `AI_HISTORY_MAX`, deletes the
      rest on every write), and `history_max()` reading the env var. `create_conversation` also stamps
      `kind`/`route`/`context`; `list_conversations`/`serialize_conversation` now surface
      `kind`/`route`/`label`/`preview`/`context`/`birth_details` and honour the cap. Verified live
      against Mongo: save→list→get round-trips the exact text + context; `AI_HISTORY_MAX=3` prunes 6
      saves down to the newest 3.
- [x] **Backend auto-persist** — one shared `_save_reading(...)` helper in `main.py` (best-effort,
      swallows errors so persistence never breaks a reading) called at the end of **every** analysis
      endpoint: varshaphal, muhurta, prashna, remedies, bhrigu, daily-digest, sensitive-points,
      celestial/vedic-clock, almanac, pancha-pakshi, sarvatobhadra, compatibility, compare, both
      rectification explains, and `predict`. Each passes the exact `context` inputs (year / activity+
      dates / date / place / question / horizon / method+gender / two-people details …). The chats
      (astrologer + transit) already persisted via `_save_turn`. `profile_id` added to the birth-bound
      analysis request models (location tools omit it → "No profile").
- [x] **API surface** — no new endpoints needed: `GET /api/ai/conversations` (no `profile_id`) returns
      everything; list items now carry `kind`/`route`/`label`/`context`. Added `listHistory()` alias in
      `api.js`. A request interceptor injects the selected `profile_id` into the birth-bound
      `*-analysis` calls so pages don't each thread it through.
- [x] **Global History page** — `HistoryPage` (route `/history`, reachable from a **Dashboard tile**
      (desktop) + the **nav-drawer** `History` entry (mobile)). Groups by
      profile (+ "No profile" bucket), filter chips All / Chats / Readings, each row shows a source
      badge + kind icon, title, a 2-line preview, model + timestamp, and an individual delete. Clicking
      selects the item's profile (so the target page recomputes for the right chart) then navigates to
      `route?reading=<id>`.
- [x] **Per-page restore** — shared `hooks/useRestoreReading.js`: on `?reading=<id>` it fetches the
      item and hands the page `{ context, reading, model, birthDetails }`, then drops the query param.
      Wired into all 14 tool pages with a uniform **pending-reading** pattern (restore inputs from
      `context`, then apply the exact saved AI text once the page's factual load settles so it isn't
      clobbered — no re-compute, no re-generation = true snapshot).
- [x] **Reconcile existing chats** — astrologer/transit now live in the same unified taxonomy/list;
      transit items deep-link back to `/transit`, astrologer to `/ask-astrologer`.
- [x] **i18n** — `nav.history` (en/hi/sa) + a `history.*` block (en; hi/sa fall back).
- [x] **Verify** — frontend production build compiles (+2.49 kB); backend `main.py`+`conversations.py`
      import clean; live Mongo round-trip + prune confirmed. ESLint clean on all touched files.
- [x] **Per-page "Recent readings" control** (DONE 2026-07-03) — reusable `components/RecentReadings.js`
      (collapsible saffron toggle → list, filtered to the page's `source` + optional `profileId`;
      click deep-links `?reading=<id>` on the *current* page so the page's `useRestoreReading` reopens
      it in place; per-item delete; renders nothing when the tool has no saved readings). Wired into all
      14 tool pages (profile-bound pages pass `profileId={selectedProfile?._id}`; location/two-people
      tools omit it). i18n `recent.*` (en; hi/sa fall back). This completes the owner's BOTH global +
      per-page ask. **Quiz stays out of the unified history** (keeps its own dedicated history/stats).
- [x] **Dashboard tile** (DONE 2026-07-03) — `/history` reachable from a desktop Dashboard tile
      (`dashboard.features.history`, en/hi/sa) as well as the nav drawer.
- [x] **RESTORE FIXES (2026-07-03)** — three real bugs found on reopen:
      (1) **Transit chat didn't restore** (route `/transit`, but `TransitChat` had no restore + is
      collapsed by default) → wired `useRestoreReading` into `TransitChat`: loads the whole thread,
      maps `assistant`→`ai`, adopts the conversation id (so a follow-up continues it), and expands the
      panel. (2) **History page never loaded the `profiles` list** (the provider only auto-loads the
      *selected* profile) → it grouped everything under "No profile" and couldn't switch to a reading's
      profile before navigating (so profile-gated pages like Bhrigu loaded the wrong/empty chart) →
      `HistoryPage` now calls `loadProfiles()` on mount. (3) **Restored reading was below the fold** on
      long pages (e.g. Bhrigu's AI card sits after the markers grid) → the hook now polls for the
      reading element and `scrollIntoView`s it. Also: reset the re-restore guard when the param clears
      so clicking the *same* item twice works. Build + eslint green.
- [x] **RESTORE FIXES round 2 (2026-07-03)** — reopening set the saved text but it stayed **invisible**
      on pages whose AI card is gated behind computed data that only loads on user action (looked like
      nothing happened). On restore we now re-run the **factual (non-AI, no-duplicate) computation** from
      the saved `context` so the gated view renders with the saved reading: Prashna → `getPrashna`,
      Muhurta → `getMuhurta`, Compatibility → `getCompatibility` + both charts, Compare → both charts,
      Rectify → rule mode already auto-runs, events mode re-runs `rectifyByEvents`. Also the
      **Ask-Astrologer chat page had no restore hook** (`/ask-astrologer?reading=<id>` did nothing) →
      wired `useRestoreReading` → `loadConversation`. Transit page also got its own Recent-readings panel
      + its model caption now points to Settings (was "Ask AI Astrologer").

**Resolved:** dedupe → **pile up** (individual delete); retention cap → **`AI_HISTORY_MAX` env**
(default 100, pruned on write); tools with **no birth profile**
(Muhurta/Almanac/Prashna-by-place) group under a "no profile" bucket in history.

---

## 18. Ephemeris, Bhava-cusp chart & print-ready Full Report (owner ask 2026-07-04)

Three engine-grounded features shipped together. All three are wired into the nav
drawer (`/ephemeris`, `/bhava`, `/report`), follow the Settings-driven chart-style +
ayanamsa convention, and reuse the shared PageHeader / ProfileBanner / Kundali /
data-table components.

- [x] **Transit calendar / ephemeris view** — `GET /api/astrology/ephemeris`
      (`AstrologyCompute.get_ephemeris`). Walks a date window (default 30, selectable
      30/60/92, clamped ≤92 for payload/perf) computing every graha's sign, degree-in-sign,
      nakshatra and retrograde state at **local noon** each day, and derives the
      **sign-ingress calendar** by watching for a sign change between consecutive days.
      `EphemerisPage` renders (a) an ingress card-grid ("Sign Ingresses" with from→to +
      date + ℞) and (b) a dense **daily ephemeris grid** (dates × 9 grahas, each cell
      `deg° SignAbbr` + ℞), with prev/next window paging, a "Today" jump, and today's row
      highlighted. Anchored to the active profile's place/tz.
- [x] **Bhava / house-cusp chart (Sripati/Placidus)** — `POST /api/astrology/bhava-chart`
      (`AstrologyCompute.get_bhava_chart`), method ∈ {SRIPATI ('O' Porphyry — matches
      Jagannatha Hora's Bhava Chalit), PLACIDUS ('P'), KP (3), EQUAL (1, KN Rao)} via
      `charts.bhava_chart(bhava_madhya_method=…)`. Unlike the Rasi chart (sign = house),
      it divides by **house cusps**, so a graha near a sign boundary can fall in a
      different bhava than its sign. Returns each of the 12 bhavas with start / madhya
      (cusp) / end longitudes + occupants, plus a `planets` map (each graha placed in the
      SIGN of the bhava it occupies) for the North/South Kundali. `BhavaChartPage` has a
      house-system selector, the Bhava Chalit Kundali, and a **house-cusp table**
      (bhava · sign · cusp `d°mm' Sign` · grahas).
- [x] **Print-ready "Full Report" PDF** — `FullReportPage` (`/report`) fans out to the
      existing endpoints (`birth-chart`, `yogas`, `doshas`, `transit`, `dhasa`) with
      `Promise.allSettled` so one failing source (e.g. the env-specific dasha path)
      degrades that section instead of blanking the report. Assembles a single document:
      masthead (name/born/place/ayanamsa/generated), vitals (Lagna/Moon/Nakshatra/Sun),
      Rasi (D1) + Navamsa (D9) charts, planetary-positions table, Vimsottari mahadasha
      timeline (when available), yogas, doshas, and current transits. A **Print / Save as
      PDF** button calls `window.print()`; `Report.css` `@media print` strips the app
      chrome (navbar, drawer, toolbar, background) and adds `break-inside: avoid` +
      `@page` margins so the browser's Save-as-PDF yields a clean paginated report.

Backend compute verified in the venv (all four bhava methods, ephemeris incl. the
92-day clamp, transit `house_from_moon`); routes registered; frontend `npx react-scripts
build` green. NOTE: the running container (:8000) still serves the pre-2026-07-04 build,
so it 404s the two new routes until it's redeployed — the code is correct, it just needs
a rebuild/restart to go live.

- [x] **DESKTOP DISCOVERABILITY FIX (2026-07-04, commit 23dfffc):** owner reported "I do
      not see [them] on the desktop". Root cause: the NavDrawer hamburger is **mobile-only
      (≤768px)** — desktop navigates via the **Dashboard feature tiles**, and the initial
      commit only added nav-drawer links. Added three Dashboard tiles (Ephemeris / Bhava /
      Full Report) with `dashboard.features.{ephemeris,bhava,report}` i18n titles+descriptions
      (en; hi/sa fall back). Build green. LESSON: every new page needs BOTH a NavDrawer link
      (mobile) AND a DashboardPage tile (desktop) to be reachable on all viewports.

---

## 19. Configurable branding / white-labelling (owner ask 2026-07-04)

- [x] **Site title + tagline via `.env`** — the hardcoded "PyJHora" wordmark is now driven by
      two build-time CRA vars (`web/frontend/.env`): `REACT_APP_SITE_TITLE` (defaults to
      "PyJHora") and `REACT_APP_SITE_TAGLINE` (blank → falls back to the translated
      `auth.tagline`). A new `src/config/branding.js` exposes `SITE_TITLE` / `SITE_TAGLINE`;
      the wordmark is wired through the nav drawer, dashboard header, and the login / register /
      forgot / reset / shared-chart pages. `App.js` sets `document.title = SITE_TITLE` on mount
      (the static `index.html` keeps a sensible default for the pre-hydration shell, since CRA
      leaves an *unset* `%REACT_APP_%` placeholder as a literal). Owner deployment set to
      **Jyotir AI** / "Where Vedic Wisdom Meets AI".
- [x] **Brand icon instead of the generic star** — new shared `src/components/BrandLogo.js`
      renders the built app icon (`public/icon-192.png`, the saffron sunburst badge) at any
      size, replacing the lucide `<Star>` in the nav drawer and dashboard header. The dashboard
      keeps the `.brand-icon` class so the saffron `pulse-glow` halo still animates around it.
- [x] **Full brand sweep across the `web/` tree (2026-07-04, follow-up)** — extended the
      rebrand so no *product* surface still hardcodes "PyJHora":
      - **Frontend i18n** — `shared.openApp`, `report.footer` and the push-`insecure` hint now
        interpolate `{{brand}}` (passed `SITE_TITLE` at each call site in SharedChartPage,
        FullReportPage, SettingsPage), across en/hi/sa.
      - **Static shell** — `index.html` uses CRA `%REACT_APP_SITE_TITLE%` substitution for the
        `<title>`/description/apple-title; `App.js` also sets `document.title` + those meta tags
        at runtime as a fallback for an unset build var. `manifest.json` (PWA name) and the
        `sw.js` push-fallback title are static brand assets (CRA can't inject env there), set to
        the owner brand alongside the icons.
      - **Backend** — new `SITE_NAME` setting (`config.py`, default "PyJHora", owner set to
        "Jyotir AI"): digest email subject/body (`digest.py`), password-reset email subject/body
        (`email_service.py`), the FastAPI docs title (`main.py`), and the AI system-prompt phrasing
        that names the chart-data source (`llm_service.py`). Documented in `backend/.env.example`.
- [x] **Full engine/infra rebrand (2026-07-04, owner ask "update engine references too")** —
      swept the remaining internal "PyJHora" mentions to the brand/engine-neutral names:
      - `astrology.py` — comments → "Jyotir AI", the `PYJHORA_AVAILABLE` flag → `ENGINE_AVAILABLE`,
        the `{"error": "PyJHora not available"}` dicts → `"Jyotir AI engine not available"`, and the
        Nominatim `user_agent` → `JyotirAIWeb`.
      - `/health` field `pyjhora_available` → `engine_available` (both `main.py` and the SettingsPage
        consumer). Settings → System label now reads "Astrology engine (Jyotir AI)".
      - `sw.js` cache key → `jyotir-ai-v1`; `dev.sh`, `docker-compose.yml` (container/network names
        `jyotirai-*`) and `Dockerfile`/compose comments rebranded.
      - **Database renamed `pyjhora_db` → `jyotirai_db`** in `config.py` default, `backend/.env(.example)`
        and `docker-compose.yml`. Requires a one-time Mongo data migration (mongodump/restore
        `--nsFrom pyjhora_db.* --nsTo jyotirai_db.*`) — the config change alone points the app at a
        fresh empty DB, so migrate before restarting.
- NOTE: **Real library refs kept.** `jhora` imports, `requirements.txt` PyJHora-4.8.7 deps, the
  README pip-install/fork URLs (`github.com/kunwarmahen/PyJHora`) and the Dockerfile "relative to
  PyJHora/" build-context path still say PyJHora — that's the actual upstream package/repo name.
  CRA bakes `REACT_APP_*` at build time, so title/tagline/icon changes need a rebuild/restart.

## 20. NAS deployment via Cloudflare Tunnel (owner ask 2026-07-05)

Ship the whole stack to the home NAS as Docker containers, fronted by Cloudflare for the
domain + SSL. Mirrors the calorieapp `deploy.sh` pattern (build locally → ship images over
SSH → `sudo docker compose up`) but tunnel-only, so **nothing is exposed on the LAN/router**.

- [x] **Single-origin architecture** — because all 109 backend routes live under `/api`
      (+ `/health`) and the frontend is a static build, one nginx serves the SPA and reverse-
      proxies `/api`,`/health` → `backend:8000`, giving Cloudflare a single HTTP origin:
      `Internet → Cloudflare edge (SSL) → cloudflared → nginx :80 → {static SPA, backend → mongodb}`.
- [x] **`cloudflared` container** (`docker-compose.nas.yml`) runs a *remote-managed* tunnel from
      a `TUNNEL_TOKEN`; the tunnel dials **out** to Cloudflare, so no port-forwarding and no
      published ports. Public hostname → service `http://web:80` is set in the CF dashboard.
- [x] **Same-origin frontend build** — `api.js` now treats `REACT_APP_API_URL=""` as *same-origin
      relative* (`/api/...`): no port, no cross-origin, no CORS. `Dockerfile.nas` bakes the empty
      value in (unset still keeps the LAN `:8000` auto-derive for `./dev.sh serve`).
- [x] **Mongo bundled** as a `mongo:4.4` container (see AVX note below) with a bind-mounted data
      dir (survives Docker reinstalls/firmware updates) + a healthcheck; the backend `depends_on`
      it `condition: service_healthy` since `connect_to_mongo()` pings and raises on startup. Data
      path is configurable via `MONGO_DATA_PATH` in `.env` (absolute, defaults to `./mongo-data`).
- [x] **`nginx/nginx.conf`** — SPA `try_files` fallback, long-cache `/static/`, and `proxy_buffering
      off` + 1 h timeouts on `/api/` for the SSE streaming (`/api/astrology/ask/stream`) and slow
      LLM calls.
- [x] **`dev.sh nas` command group** — `deploy | up | down | logs | ps | shell`. `deploy` builds
      both images locally (`jyotirai-backend`, `jyotirai-web`), ships them over an SSH
      ControlMaster (one SSH prompt), loads + retags on the NAS, and `docker compose up -d`.
      Config comes from `web/.env` / env vars: `NAS_HOST/USER/PATH/SSH_KEY/SSH_PORT`.
      (Originally gzip + `scp` of both images every time — see the deploy-speed section below.)
- [x] **`.env.nas.example`** documents every var (NAS conn, `TUNNEL_TOKEN`, `MONGO_PASSWORD`,
      `MONGO_DATA_PATH`, `SECRET_KEY`, `CORS_ORIGINS`, `APP_BASE_URL`, LLM/SMTP keys, branding
      build-args). **Comments live on their own lines above each var** — the shell/`env_file`
      parsers keep everything after `=`, so an inline `# comment` becomes part of the value.
- NOTE: **One-time owner setup** — create a CF *remote-managed* tunnel (Zero Trust → Networks →
  Tunnels), add a Public Hostname routed to `http://web:80`, copy the token; `cp .env.nas.example
  .env` and fill it in; then `./dev.sh nas deploy`. Assumes the NAS has the `docker compose` v2
  plugin and `sudo` docker (same as calorieapp). Tunnel-only means no LAN-direct fallback by design.

### First real deploy — issues found & fixed (2026-07-08, ASUSTOR AS6102T)

- [x] **Mongo AVX crash → pinned `mongo:4.4`.** The NAS CPU (Celeron J3355 / Apollo Lake) has no
      AVX, and `mongo:5.0+` dies on startup with `Illegal instruction` (SERVER-54407). 4.4 is the
      last AVX-free release. Its data files are an older format, so don't "upgrade" the tag without
      a dump/restore. See the version pin + comment in `docker-compose.nas.yml`.
- [x] **Healthcheck `mongosh` → `mongo`.** `mongosh` only ships in mongo 5.0+, so on 4.4 the probe
      was "not found" — `mongod` ran fine but health never went green, so `depends_on:
      service_healthy` hung and the deploy failed while Portainer showed the container "starting".
- [x] **`npm ci` lockfile mismatch.** The build box's npm 11 wrote a `package-lock.json` that
      `node:18-alpine`'s npm 10.8.2 rejected (`Missing: yaml@2.9.0`). Regenerated the lock **with
      the image's npm** (10.8.2) so both agree; it also validates under npm 11.
- [x] **`.env` inline comments corrupted values.** `NAS_USER`/`NAS_HOST`/`MONGO_PASSWORD` had the
      example's trailing `# ...` comments folded into the values (SSH "invalid characters"; broken
      DB password). Moved all example comments to their own lines (root-cause fix in the template).
- [x] **`OLLAMA_URL` trailing slash → 307.** A trailing `/` made `{url}/api/tags` a `//api/tags`
      double slash; Ollama answers `307` and httpx doesn't follow it. `llm_service.py` now
      `rstrip("/")`s the base URL at every call site so it can't recur.
- [x] **`MONGO_PASSWORD` must avoid `@`** — it's injected raw into `mongodb://user:pass@host`, and a
      literal `@` breaks URI parsing. Documented in `.env.nas.example`.

### Deploy speed — `./dev.sh nas deploy` was much slower than calorieapp's (owner ask 2026-07-22)

Owner noticed `dev.sh` took far longer to build + deploy than `calorieapp/deploy.sh`. Profiled
rather than guessed; three causes, all worth fixing. All figures measured on this box (16 cores).

- [x] **`build-essential` was 354MB — a third of the backend image**, re-shipped every deploy.
      Verified it isn't needed: every pinned dep resolves to a manylinux wheel, and the one sdist
      (`http-ece`, via `pywebpush`) is pure Python. Removed from `web/backend/Dockerfile` with a
      note to use a `FROM … AS build` stage rather than putting gcc back if a future dep needs it.
      **1.01GB → 637MB.**
- [x] **`.dockerignore` now drops the vendored PyQt desktop app** (`src/jhora/ui`, `images`,
      `docs`) and the upstream test suite (`src/jhora/tests`) from the backend context — the
      backend only ever imports the engine. Verified nothing outside `src/jhora/tests` imports
      `jhora.ui`, and `./dev.sh test engine` runs `pvr_tests` from the working tree, not the image.
- [x] **Single-threaded `gzip` over a 1GB image cost ~33s per deploy.** `dev.sh` now negotiates
      the fastest codec *both* ends have (`detect_codec`): `zstd -T0` → `pigz` → `gzip`, with
      `NAS_TRANSFER_CODEC` to pin it. zstd measured **~27x faster than gzip and ~10% smaller**.
      Level 3 throughout — past that, compression costs more time than the bytes save on a LAN.
- [x] **Images are streamed** (`save | codec | ssh`) instead of staged: the old path wrote a
      ~350MB tarball locally, read it back for `scp`, and wrote it again on the NAS. Both local
      disk passes are gone.
- [x] **Skip-if-unchanged.** `.deployed-images` on the NAS records `"<image> <image-id>"` per line,
      rewritten after every successful load; a deploy skips the entire save/compress/ship/load
      chain for any image whose ID matches. Most edits touch one side only, so this usually halves
      the work outright. Deliberately a **plain file readable without `sudo`** — querying
      `docker image inspect` on the NAS would have cost a second password prompt. `--force`
      bypasses it if the NAS state drifts. Single-target deploys (`nas deploy backend`) must
      preserve the *other* image's line — that's the case worth a test.
- [x] **Parallel image builds** — the backend build is mostly cache hits and now hides under the
      web image's cold `npm run build`.
- [x] **Dropped `compose down` before `up`** — compose recreates exactly the containers whose
      image ID changed, so Mongo and the tunnel no longer bounce on every deploy. Hard reset is
      still `./dev.sh nas down && ./dev.sh nas up`.
- [x] **New flags** — `nas deploy [backend|web] [--force] [--skip-build]`.
- NET: export step **33.1s → 3.4s**, wire payload **395MB → 256MB**, and an unchanged image costs
  nothing at all. Verified by running the **full 340-test backend suite inside the slimmed image**
  (exercises the engine against the trimmed `src/`, which is where the `.dockerignore` cuts would
  bite), plus a stubbed-NAS harness over 5 scenarios: first deploy, no-op redeploy, `--force`,
  single-target, and one-image-changed.
- CAVEAT: a real `./dev.sh nas deploy` against the NAS was **not** run — the remote script changed
  materially, so watch the first one. If the NAS lacks `zstd` the codec falls back automatically.

### Deploy prompted for a password twice, the second one mid-deploy (owner ask 2026-09-09)

Two *different* credentials, not one asked twice: the **SSH login** (no key installed on the NAS)
and the NAS's own **`sudo`** password, since every remote command is `sudo docker …`. ControlMaster
already collapsed the SSH side to one prompt, but sudo's landed on a PTY *after* the parallel
builds and the image stream — so a deploy had to be babysat to completion. Owner asked for the
prompts up front instead. (Offered the fully-unattended route — `ssh-copy-id` + a NOPASSWD sudoers
rule — and the owner chose to leave the NAS untouched and have `dev.sh` ask once at the start.)

- [x] **Both credentials collected before the slow work.** `nas_deploy` now opens the SSH master
      and calls the new `nas_sudo_prime` *before* `nas_build_images`. A wrong sudo password fails
      immediately rather than after the whole build + transfer.
- [x] **`nas_sudo_prime` / `nas_sudo_sh`** — detects passwordless sudo (asks nothing), otherwise
      reads the password once with `read -rs` and validates it. `nas_sudo_sh` runs each remote
      script with sudo pre-authenticated; `nas up|down|ps` use the same path. `nas logs`/`nas
      shell` keep the interactive PTY — they're interactive anyway, and prompt immediately.
- [x] **Password never touches the remote command line** (the NAS's own `ps` would show it) — it
      goes over ssh's **stdin**, and no PTY is allocated, so the pty can't echo it back either.
      That echo is exactly why `sudo -S` under `-tt` was rejected.
- [x] **Remote sudo keepalive** (`sudo -n -v` every 60s, killed by an EXIT trap). A cold
      `docker load` can outlast sudo's 5-minute cache, and *without* a PTY a lapsed cache fails
      outright instead of re-prompting — the one real regression risk of dropping the tty.
- [x] **`ControlPersist` 120s → 4h** — the master is now opened before a cold build, so the old
      idle window would have expired mid-build and re-prompted.
- [x] **`NAS_SUDO_PASSWORD`** skips the prompt entirely. Deliberately read from the **environment
      only, never `web/.env`**: that file is scp'd to the NAS every deploy, so a sudo password in
      it would be shipped to the very box it unlocks.
- Verified with a stubbed-NAS harness over the three paths (wrong password → fails fast; correct →
  primed, remote side receives the keepalive wrapper with the password only on stdin; unprimed →
  falls back to the old interactive `-t` prompt), plus `bash -n`. A real deploy was **not** run —
  it needs the owner's password — so the live round-trip is unproven; watch the first one.

**FOLLOW-UP (same day): default the sudo prompt to the SSH password.** Owner: "assume it is same as
the first, give the option to enter as if it is same or enter if it is different." One box, one
account — they usually *are* the same, so the second prompt should be a bare Enter.

- [x] **`dev.sh` now captures the SSH password too.** It couldn't before — `ssh` prompted for it
      itself, so there was nothing to offer as a default. There is no "read the password from here"
      flag, and no `sshpass` on this box, so `nas_askpass_setup` writes a tiny **askpass helper**
      and runs the master with `SSH_ASKPASS_REQUIRE=force` (OpenSSH 8.4+; 9.6 here). The helper
      contains **no secret** — it prints an env var exported for the `ssh` child alone, so the
      password never reaches disk. `NumberOfPasswordPrompts=1` turns a bad password into an
      immediate failure instead of three silent retries.
- [x] **`nas_ssh_prime` asks only when it must** — probes key/agent auth first with
      `BatchMode=yes -o ControlPath=none` (ControlPath=none matters: the probe must not open or
      reuse the master). Key users see no SSH prompt at all.
- [x] **`sudo password for … [Enter = same as the SSH password]`.** Empty input reuses it. If it's
      rejected the message says *why* ("the SSH password is not the sudo password") and re-prompts,
      up to three attempts, rather than exiting.
- [x] **`NAS_SSH_PASSWORD`** joins `NAS_SUDO_PASSWORD` for a fully unattended run. Environment
      only, never `web/.env` — that file is scp'd to the NAS.
- [x] **`nas logs` moved onto the primed path too**; `nas shell` is the deliberate exception —
      an interactive shell needs its own PTY, and sudo's `tty_tickets` means a credential primed on
      a ttyless session doesn't count for it, so sudo still prompts there. Documented.
- Verified with a stubbed-NAS harness over five paths: same password (bare Enter), different
  password typed, Enter-then-mismatch → re-prompt → success, key auth (no SSH prompt), and
  passwordless sudo (nothing asked). The askpass mechanism was additionally proven against a
  **real sshd** (localhost, one deliberate wrong password): ssh invoked the helper instead of
  prompting on the tty, and failed after a single attempt. Trap for a future harness: `nas_read_pw`
  is called inside `$( )`, so a fake-keystroke counter kept in a shell variable is lost every call
  — queue the answers in a file.
- **BUG in the above, found on the owner's first real deploy — and caused by it.** `nas_ssh_key_works`
  probed key auth with `BatchMode=yes`, which on a password-only NAS is a **failed login attempt on
  every single `nas` command**. ASUSTOR's ADM Defender auto-blacklisted the dev box: sshd started
  answering with the banner `Not allowed at this time` and closing the connection, which `dev.sh`
  then reported as "SSH password rejected". Two fixes:
  - [x] **Probe deleted.** Replaced with remembered state in `web/.run/nas-auth` (`<user>@<host> key`,
        written only after a *successful* passwordless connect, erased the moment one fails), plus an
        empty answer being a legitimate "use whatever auth you normally would". Zero extra
        connections, and a key user still gets asked nothing after the first run.
  - [x] **`nas_ssh_open` reports what ssh actually said** instead of assuming a rejected password —
        separate messages for permission-denied, pre-auth close (with the ADM Defender → Black List
        fix spelled out), unreachable host, and anything else, with ssh's own stderr above them.
  - Lesson worth keeping: **a connectivity probe that authenticates is not free.** Anything that
    fails auth counts as a failed login somewhere, and NAS/appliance firmware bans on that.

## 21. Export / import birth profiles (owner ask 2026-07-08)

Let users move their saved birth profiles (name, DOB, time, place, coordinates, timezone)
between accounts/devices as a portable JSON file. Lives on the profile-selection screen.

- [x] **Portable JSON envelope** — `{app, type:"profiles", version:1, exported_at, count, profiles:[]}`,
      where each profile is just `{profile_name, birth_details, is_default}` (no user/DB ids), so a
      file exported from one account imports cleanly into any other.
- [x] **Export** — done client-side in `ProfileContext.exportProfiles(subset?)` from the already-
      loaded `profiles` list (no round-trip); downloads `jyotirai-profiles-YYYY-MM-DD.json`. A
      matching **`GET /api/profiles/export`** endpoint returns the same envelope for API/testing.
- [x] **Selectable export** (owner ask 2026-07-09) — Export enters a selection mode on the
      profile-selection screen: each card shows a checkbox (all pre-selected), with select-all/none
      and a live count; "Export (N)" downloads only the chosen profiles. Edit/delete + the create-new
      card are hidden while selecting. i18n `profile.{cancel,exportSelectHint,exportSelectAria,
      exportSelected,selectedForExport,tapToSelect,selectAll,selectNone}` (en/hi/sa).
- [x] **Import** — **`POST /api/profiles/import`** (`ImportProfilesRequest`) bulk-inserts via one
      `insert_many`. **Dedups** on `(profile_name, dob, tob)` against existing + within the file, so
      re-importing the same file is a no-op; forces `is_default=False` so imports never clobber the
      account's current default. Returns `{imported, skipped}`. Frontend `importProfiles()` accepts
      either the envelope or a bare array and strips to the expected fields before posting.
- [x] **Default profile control** (owner ask 2026-07-09) — `is_default` existed in the schema +
      save/update endpoints but was **unreachable from the UI** (no toggle; `updateProfile` even
      reset it to false on every edit), so no profile was ever default and the digest's
      `resolve_profile` always fell through to "first saved profile". Fixed: new **`PUT
      /api/profiles/{id}/default`** (`SetDefaultRequest`) sets/clears default, clearing every other
      first so at most one is default; the update endpoint no longer writes `is_default` (edits
      can't clobber it). Frontend `ProfileContext.setDefaultProfile(id, bool)`; ⭐ star toggle +
      "Default" badge on each profile card (`ProfileSelectionPage`). i18n `profile.{defaultBadge,
      setDefaultAria,unsetDefaultAria}` (en/hi/sa). Honored by the daily digest fallback.
- [x] **UI** — Import/Export buttons in a `.profiles-toolbar` above the profiles grid
      (`ProfileSelectionPage`), hidden `<input type=file accept=.json>`, resets its value so the same
      file can be re-picked. i18n `profile.{export,import,exportEmpty,importDone,importFailed}`
      (en/hi/sa). README Features §20 + API Endpoints updated.

## 22. Local AI (Ollama) — surface the configured model + survive redeploys (owner ask 2026-07-09)

Two owner-reported bugs: (a) **Settings → System** always showed "Local AI model (Qwen)" as
**Off** and never displayed the model value; (b) `OLLAMA_URL` / `OLLAMA_DEFAULT_MODEL` set on
the server were **not reflected in Settings → AI** — the model field showed blank, so the owner
retyped it by hand every deploy and lost it (it only lived in per-browser `localStorage`).

- [x] **Root cause.** The System tab read `health.qwen_enabled`, which is the **legacy
      `USE_QWEN` flag** (default `False`) — it never looked at the Ollama config, so it read "Off"
      regardless. And the AI-tab model field only fell back to the server default inside the
      `<select>` (shown when Ollama is reachable *and* has models); in the **text-input branch**
      (Ollama unreachable at load, or no models installed yet) it bound to the empty
      `settings.aiModel` with a generic placeholder, hiding `OLLAMA_DEFAULT_MODEL` entirely.
- [x] **Backend `/health` now probes Ollama** (`main.py`) — calls `llm_service._ollama_status()`
      and returns a **`local_ai: {available, base_url, model, reason}`** block (model = effective
      `OLLAMA_DEFAULT_MODEL`, or the first installed model when that isn't pulled). No new docker
      healthcheck depends on `/health`, so the short probe is safe.
- [x] **Settings → System** (`SettingsPage.js`) — the local-AI row is driven by
      `health.local_ai.available` (not the legacy flag), flips to **OK** when Ollama is reachable,
      and shows the value **`<model> · <base_url>`** underneath (new `.settings-health-value`
      style). Visible even when unreachable so the owner can confirm what's configured. Row
      relabelled **"Local AI (Ollama)"** (`settings.system.localAi`, en/hi/sa).
- [x] **Settings → AI** (`SettingsPage.js`) — the model **text input** now placeholders the
      server default (`activeProvider.default_model`), and when the field is blank a hint reads
      *"Using the server default: <model>…"* (`settings.ai.serverDefault`, en; hi/sa fall back).
      Blank = use the server's `OLLAMA_DEFAULT_MODEL`, which is **server-side and survives
      redeploys** — no per-browser setting to redo. The backend already resolves an empty model to
      `OLLAMA_DEFAULT_MODEL`, so this is purely making the existing behaviour visible.

### 22.1 Rip out the dead pre-Ollama "Qwen" path (owner ask 2026-07-09 — "do we really need it?")

The `USE_QWEN` / `QWEN_API_URL` / `QwenPredictor` integration was a **separate, pre-Ollama**
local-LLM client (hit its own server at `QWEN_API_URL` = `localhost:5000/v1/completions`, gated
behind `USE_QWEN`, default off) that the unified `llm_service` (Ollama/OpenAI/Gemini) fully
superseded. It was dead — off by default and never wired into any modern page. Removed it and
moved its one remaining consumer onto the real service.

- [x] **Backend removal** — deleted `qwen_predictor.py`, its import, the `use_qwen && USE_QWEN`
      branches in `/api/astrology/horoscope` (+ the `generate_basic_predictions` rule-based
      fallback) and `/api/astrology/compatibility`, the `use_qwen` request field, the `USE_QWEN` /
      `QWEN_API_URL` settings, the `QWEN_API_URL` fallback in `llm_service`, and the `qwen_enabled`
      `/health` field. `horoscope` and `compatibility` now return deterministic data only; AI lives
      at `/api/astrology/predict` and `/api/astrology/compatibility-analysis`.
- [x] **Predictions page rewired to the unified LLM service** (`PredictionsPage.js`) — the old
      "Use AI (Qwen)" checkbox called `/horoscope?use_qwen=true`, which (USE_QWEN off) silently
      returned the rule-based `generate_basic_predictions`, not real AI. Now: the page fetches chart
      data from `/horoscope`, and when "Use AI" is ticked calls `astrologyService.generatePrediction`
      (→ `/api/astrology/predict`) with the user's Settings → AI provider/model (`readModelConfig()`
      from localStorage), rendering the reading as Markdown (`ReactMarkdown`) with the model name.
      i18n `predictions.{useAi,aiError,aiModel}` refreshed (Qwen wording dropped) in en/hi/sa.
      `api.js`: dropped the `use_qwen` params from `getHoroscope`/`getCompatibility`.
- [x] Docs: README (removed `qwen_predictor.py` / `USE_QWEN` / `QWEN_API_URL` mentions, backend
      component list now lists `llm_service.py`), `backend/.env.example`, and `docker-compose.yml`
      (dropped `QWEN_API_URL`/`USE_QWEN`, added `OLLAMA_URL`/`OLLAMA_DEFAULT_MODEL` with a
      host.docker.internal note). Backend `py_compile` + frontend production build both green;
      `/health` verified against live Ollama (`local_ai.available:true`, model surfaced).

## 23. Daily digest — multi-profile + "how the day looks" narrative (owner ask 2026-07-09)

Two owner asks: (a) the digest only ever went to **one** profile (the chosen `profile_id`, else
default) — extend it to cover **several** profiles; (b) the delivered email/push carried only the
terse rule-based highlights — add a warm **"how the day looks"** reading. Decisions (owner):
**subset + an "All profiles" shortcut**, **one combined message** (a section per profile), and an
**AI narrative with a rule-based fallback** so a scheduled send never fails when the LLM is down.

- [x] **Prefs schema** (`notifications.py`) — added `profile_ids: []` (explicit set),
      `all_profiles: true` (**default**: every saved profile, including any added later), and
      `include_ai: true` (embed the narrative). Legacy `profile_id` kept for back-compat; `set_prefs`
      whitelists/coerces the new keys (list-of-str / bool / bool).
- [x] **BUGFIX (2026-07-09):** the new prefs never persisted — clicking a profile checkbox reverted
      it. Root cause: `NotificationPrefsRequest` (main.py) didn't declare `profile_ids`/`all_profiles`/
      `include_ai`, so Pydantic silently dropped them and the PUT echoed back the old prefs. Added the
      three fields to the request model. Also flipped the default to **all profiles** per owner ask.
- [x] **`digest.py` rewrite** — new `resolve_profiles(user_id, prefs)` returns **every** profile to
      cover, precedence `all_profiles` → `profile_ids` (order-preserving, owned-only) → legacy
      `resolve_profile` (chosen/default/first). `send_digest_for_user` now builds one section per
      profile: `AstrologyCompute.get_daily_digest` + an AI narrative from
      `llm_service.analyze_daily_digest` (server-default config via new `_digest_cfg`, topped up with
      the user's stored key for keyed providers). **Fallback**: any LLM error/empty → that section
      falls back to highlights only (logged, never raised). One combined **email** (`_render_text` /
      `_render_html`, HTML-escaped, per-profile `<h3>` when >1) and a single **push** ("Digests for
      Alice, Bob are ready." when multiple, else the first highlight). Returns
      `{status, sent, profiles:[names], date}`.
- [x] **Scheduler** (`scheduler.py`) — `_profile_tz` now paces off `resolve_profiles(...)[0]` (the
      first chosen profile) rather than the single legacy profile, so multi-profile users still get a
      sensible once-a-day local-hour trigger. The atomic per-day `last_sent_date` claim is unchanged.
- [x] **Settings → Notifications** (`SettingsPage.js`) — the single-profile `<select>` is replaced by
      an **"All my profiles"** checkbox + a per-profile checklist (`.settings-checklist`), plus an
      **"Include AI 'how the day looks' reading"** switch. Saves `profile_ids`/`all_profiles`/
      `include_ai`; migrates a legacy `profile_id` into the checklist on first toggle. New i18n keys
      `settings.notifications.{profiles,allProfiles,noProfiles,includeAi}` + refreshed `intro` (en;
      hi/sa fall back to English as the rest of this block already does).

### 23.1 Sync the LLM/model choice across devices (owner ask 2026-07-09)

The AI provider/model/base-url/mode/max-tokens lived only in per-browser `localStorage`, so the
choice didn't follow the user across devices — and, more importantly, the **scheduled** digest had
no request context to read it from, so its AI narrative always used the server default. Now the
LLM preference is persisted server-side per user.

- [x] **Backend store** (`user_settings.py`) — new `PREFERENCE_KEYS`
      (`ai_provider_type`/`ai_model`/`ai_base_url`/`ai_mode`/`ai_max_tokens`) + `get_preferences` /
      `set_preferences` (whitelisted, string-coerced, upserted under `preferences.<key>` on the
      existing `user_settings` doc — sibling of `api_keys`/`notifications`; non-secret, so plain).
      Endpoints `GET`/`PUT /api/user/preferences` (`PreferencesRequest`).
- [x] **Digest uses it** (`digest.py` `_digest_cfg`) — rebuilds the `ModelConfig` from the user's
      stored preferences (provider/model/base-url + clamped max-tokens) instead of only the server
      default, still topping up the API key from the encrypted `api_keys` store. So a scheduled
      narrative renders with the model the user actually picked. Verified: stored openai-compatible
      prefs → that provider/model/base-url/key; empty prefs → server-default Ollama.
- [x] **Frontend sync** (`SettingsContext.js`) — on login it **pulls** the server copy of the synced
      keys (server = source of truth; seeds the server from this device if it has none yet), and each
      change is **debounced (600 ms) back up** via `authService.putPreferences`. localStorage stays
      the fast local cache so pages read values unchanged and offline still works. `api.js`
      `getPreferences`/`putPreferences`. Only the LLM keys sync today (language/ayanamsa/chart-style
      remain local by design); `SYNCED_KEYS` makes extending trivial.

## 24. Sign in with Google (owner ask 2026-07-09)

Add "Continue with Google" alongside the existing username/password auth. Decisions (owner):
**username = the Google email**, **auto-link** a Google sign-in to any existing account with the same
email (same verified email = same account), and use the **Google Identity Services** button flow
(must also work on `localhost` for testing). Feature is fully optional — unset `GOOGLE_CLIENT_ID`
and nothing changes; password auth is untouched.

- [x] **Backend endpoint** (`main.py`) — new `POST /api/auth/google` (`GoogleAuthRequest{credential,
      remember_me}`). Verifies the GIS ID token with `google-auth`
      (`id_token.verify_oauth2_token`, audience = `GOOGLE_CLIENT_ID`), requires `email_verified`, then
      **find-or-create** keyed on `google_sub`/`email`/`username==email`: an existing row gets
      `google_sub`/`auth_provider` backfilled and is signed straight in (links password ↔ Google); a
      new row is created with `username=email`, `auth_provider:"google"`, **no** `hashed_password`.
      Issues the normal JWT pair via `_issue_token_pair`. Returns 503 when `GOOGLE_CLIENT_ID` unset.
- [x] **Password-path hardening** — Google-only users have no `hashed_password`, so `login`,
      `change-password`, `delete-account` now read `user.get("hashed_password")` (delete lets a
      password-less account confirm with just its valid token). **BUGFIX:** `GET /api/user/profile`
      did `del user["hashed_password"]` → `KeyError` on the first load after Google sign-in; now
      `.pop(..., None)`. A Google-only user can set a password later via forgot-password.
- [x] **Config** — `GOOGLE_CLIENT_ID` in `config.py` (backend) + `REACT_APP_GOOGLE_CLIENT_ID` baked
      into the frontend build (must match). `google-auth==2.38.0` added to `requirements.txt`.
- [x] **Frontend** — new `GoogleSignInButton.js` loads the GIS script once, renders Google's official
      button, and exchanges the token via `authService.googleLogin` → `AuthContext.loginWithGoogle` →
      normal JWT session → `/profile-selection`. Renders **nothing** when
      `REACT_APP_GOOGLE_CLIENT_ID` is unset. Added to `LoginPage`/`RegisterPage` with an "or" divider
      (`Auth.css`).
- [x] **Deploy plumbing** — `dev.sh` passes both vars from `web/.env` into local dev (backend env +
      CRA dev server) and the NAS build arg; `Dockerfile.nas` declares the build ARG;
      `docker-compose.yml` interpolates both; NAS backend picks up `GOOGLE_CLIENT_ID` via `env_file`.
      Documented in `.env.nas.example`, `README.md` (backend + frontend env blocks).
- [x] **Nice-to-have (deferred):** Settings shows **"Set a password"** instead of "Change password"
      for password-less accounts. `GET /api/user/profile` now returns `has_password`; when false the
      Settings → Account form drops the *Current password* field and titles/button read "Set a
      password" / "Set password". `POST /api/auth/change-password` skips the current-password check
      when the account has no `hashed_password` yet (still verifies it for accounts that have one), so
      a Google-only user can set a first password in-app instead of via forgot-password. i18n:
      `settings.account.{setPassword,setBtn,passwordSet,setNote}` (en; hi/sa fall back). (2026-07-11)

### 24.1 Person's name — collect at signup, pull from Google, show in the UI (owner ask 2026-07-09)

The app only ever knew a `username` (= the email for Google users), so the UI greeted people with a
raw email. Owner ask: **collect a Name at registration (required)**, **pull it from Google** on
Google sign-in, and **display it** (dashboard greeting, Settings → Account, nav drawer). Existing
accounts with no name **silently fall back** to username.

- [x] **Backend** (`main.py`) — `RegisterRequest` gains a required `name` (trimmed, non-empty →
      stored on the user doc). Google endpoint already stores `name` for new users; now it also
      **backfills** `name` from the Google profile onto a linked/existing account that has none (never
      overwrites a user-set name). New `PUT /api/auth/name` (`UpdateNameRequest`, ≤100 chars) to edit
      it. `GET /api/user/profile` already returns the whole doc, so `name` flows to the client.
- [x] **Frontend** — `RegisterPage` adds a required Name field (first in the form);
      `authService.register` / `AuthContext.register` thread `name` through. `DashboardPage` greeting
      shows `user.name || user.username`. `SettingsPage → Account` shows Name in the overview + an
      editable Name form (`authService.updateName` → `reloadUser`). `NavDrawer` footer shows the
      name (email as a secondary line) — `nav-drawer-account` styles in `NavDrawer.css`.
- [x] **i18n** — `auth.name`/`auth.namePlaceholder` in en/hi/sa; `settings.account.{name,
      namePlaceholder,updateName,nameUpdated,nameError}` in en (hi/sa fall back to English, as the
      rest of the settings block already does).

## 25. Weekly & monthly readings (owner ask 2026-07-12)

> ⚠️ **Partly superseded — see §25.1.** The **Weekly** rung described below was replaced by a
> **Fortnightly** one once we established that a 7-day week has no rung on *either* pravesha ladder
> (which is exactly why Jagannatha Hora offers daily/fortnightly/monthly/annually and no weekly). The
> Monthly rung and all the notification plumbing here still stand. Kept as-is for the record.

Extend the digest concept beyond the day: a **Weekly** and a **Monthly** reading, delivered the same
three ways as the daily digest (**in-app page**, **email**, **push**) with **independent opt-in per
cadence**. Content should blend **current Vimshottari dasha/bhukti** with the window's **transits**,
and — where a genuine technique exists — layer in a **Varshaphal-style progressed chart**.

**Engine capability (verified 2026-07-12):** `src/jhora/horoscope/transit/tajaka.py` already
supports Tajaka progressions the same way `get_varshaphal` uses annual:
- **Monthly = real technique.** `tajaka.maasa_pravesh` / `monthly_chart(jd_dob, place, dcf, years,
  months)` builds the **Maasa Pravesha** (monthly solar-return) chart. Mirror
  `AstrologyCompute.get_varshaphal` (`astrology.py:2277`) → new `get_masa_pravesh` for the current
  lunar/solar month, then run tajaka yogas + dasha on it exactly as annual does.
- **Weekly = no native Tajaka unit.** Below the month Tajaka only has the ~2.5-day "sixty-hour"
  (`next_solar_date(..., sixty_hours=n)`), not a 7-day unit. So the weekly reading is a **dasha +
  7-day transit aggregate** (ingresses, retrograde stations, key natal aspects over the coming week),
  optionally anchored to the active Maasa-pravesha chart — not a literal "week pravesh."

DONE 2026-07-12 (mirrors §23 daily-digest plumbing throughout):
- [x] **Compute** (`astrology.py`) — `get_masa_pravesh(dob,tob,place,…,date/year/month)` wraps
      `tajaka.maasa_pravesh` (auto-selects the pravesh window containing the date via the linear
      solar-year fraction; returns chart/lagna/planets/muntha/year-lord/sahams/tajaka-yogas + the
      window start→end). `_period_digest(period,…)` is the shared builder behind `get_weekly_digest`
      / `get_monthly_digest`: blends the running dasha with `_transit_events_in_window` (all-graha
      ingresses + retrograde stations scanned across the window via `next_planet_entry_date` /
      `next_planet_retrograde_change_date`) + the opening Panchanga; **weekly = today→+7 days**,
      **monthly = the whole Maasa Pravesha window** (~30.4 days), which also carries the pravesh chart.
- [x] **Endpoints** (`main.py`) — `POST /api/astrology/{weekly,monthly}-digest`
      (+ `…-analysis`). Prompts: one shared `llm_service._build_period_digest_prompt(d,name,period)`
      behind `analyze_weekly_digest` / `analyze_monthly_digest`; readings saved to AI history (§17) as
      new sources `weekly_digest` / `monthly_digest` (registered in `conversations.py` with routes).
- [x] **Notification prefs** (`notifications.py`) — added per-cadence `weekly`/`monthly` switches,
      each with its own day (`weekly_dow` 0-6 / `monthly_dom` 1-28) + hour (`weekly_hour`/
      `monthly_hour`); daily keeps `daily_digest`/`hour`. Channels + `profile_ids`/`all_profiles`/
      `include_ai` are **shared** across cadences. Legacy daily keys untouched (back-compat).
- [x] **Delivery** (`digest.py` + `scheduler.py`) — `send_digest_for_user(user_id,prefs,cadence)`
      + `_profile_block(...,cadence)` route to the right compute + `analyze_*` via a `_CADENCES` map;
      renders cadence-aware subject/noun/push-URL. Scheduler runs a pass per cadence (`_run_cadence`):
      weekly gated on chosen weekday+hour (claim key `%G-W%V`), monthly on day-of-month+hour (claim
      key `%Y-%m`), each with its own atomic `last_sent_weekly`/`last_sent_monthly` claim so only one
      worker sends per window. Manual `POST /api/notifications/digest/send?cadence=` for cron fallback.
- [x] **Frontend** — one shared `PeriodDigestPage` (props `period`) exports `WeeklyDigestPage`
      (`/weekly-digest`) + `MonthlyDigestPage` (`/monthly-digest`): highlights, opening panchanga,
      dasha, transit-events list, the Maasa Pravesha card (monthly only), AI reading + RecentReadings.
      Nav-drawer + dashboard tiles added. Settings → Notifications now has three cadence toggles, each
      with its own day/hour picker, shared channel/profile controls, and per-cadence "send test" links.
- [x] **Tools + conversations** — `get_weekly_digest` / `get_monthly_digest` tools registered in
      `tools.py` (ALWAYS_TOOLS + display catalog) so Ask-Astrologer can pull them; sources + routes
      added to `conversations.py`.
- [x] **i18n** — new `periodDigest.*` block + `nav.weeklyDigest`/`nav.monthlyDigest`,
      `dashboard.features.{weekly,monthly}Digest`, and `settings.notifications.*` cadence keys (en;
      hi/sa fall back to English).

**Note — the monthly window is a *solar-return* month, not a calendar month.** The Monthly page shows
the Maasa Pravesha window the day falls in (e.g. "Jun 15 → Jul 17"), matching how Varshaphal shows the
whole solar year.

### 25.1 Weekly → **Fortnightly**, and the lunar (Tithi Pravesha) ladder (owner ask 2026-07-12)

Owner pushed back on the weekly rung ("why can't weekly be like monthly — at least give an option")
and then made the key observation: **Jagannatha Hora only offers daily / fortnightly / monthly /
annually.** Investigating why closed the question — those four are the **lunar (tithi) ladder**, and
it is complete, whereas the solar one is not:

| Cadence     | Solar basis (Tajaka)              | Lunar basis (tithi)                        |
|-------------|-----------------------------------|--------------------------------------------|
| Daily       | — *(no rung; sixty-hour ≈ 2.5d)*   | **Tithi** (~0.98d)                          |
| Fortnightly | — *(no rung)*                     | **Paksha Pravesha** (~14.8d)                |
| Monthly     | **Maasa Pravesha** (~30.4d)       | **Birth-tithi return** (~29.5d)             |
| Annual      | **Varshaphal** (~365d)            | **Tithi Pravesha** (~354d)                  |

A 7-day week has **no rung on either ladder** — which is exactly why JHora has no "weekly" and why the
first cut of §25 couldn't give weekly a chart. Owner decisions: **replace Weekly with Fortnightly**,
**global basis default + per-page override**, and **build all four lunar rungs**.

DONE 2026-07-12:
- [x] **Engine facts pinned.** `vratha.tithi_pravesha(birth_date, birth_time, place, year)` exists and
      works (also reachable as `charts.rasi_chart(..., pravesha_type=2)`; `const._PRAVESHA_LIST` names
      it) — it is **annual only** (the natal tithi *and* lunar month recurring, ~354d). The sub-annual
      lunar rungs are NOT in the engine, so we solve them off drik's tithi-boundary primitives
      (`_tithi_number_at_jd` + `_tithi_boundary_jd`, a bisection on the tithi change).
      **GOTCHA:** `drik.next_tithi` is marked *UNDER EXPERIMENTATION* and its backward branch is wrong
      (`inc_days = -tithi_ - required_tithi` sums the indices instead of differencing) — never use it;
      walk boundaries instead.
- [x] **Compute** (`astrology.py`) — `_tithi_num` / `_tithi_bound` / `_walk_tithi` primitives; window
      solvers `_tithi_window`, `_paksha_window` (Shukla = tithis 1-15, Krishna = 16-30; walks back to
      the paksha's first tithi and forward to the next paksha's), `_lunar_month_window` (birth-tithi
      return via `_tithi_index_start`); shared `_pravesha_block` (Lagna/planets/Muntha/year-lord/Tajaka
      yogas) now backs **every** rung, solar or lunar. Public: `get_lunar_pravesha(rung=…)` +
      `get_tithi_pravesha()`. Verified: tithi 0.85d · paksha 14.41d (boundaries land exactly on tithi
      16→1) · lunar month 29.44d (both ends on birth tithi #20) · TP 354.00d.
- [x] **Digests reworked** — `get_weekly_digest` → **`get_fortnightly_digest`** (the running paksha +
      its Paksha Pravesha chart; lunar-only by definition). `get_monthly_digest(basis=…)` and
      `get_daily_digest(basis=…)` now take the ladder: solar → Maasa Pravesha, lunar → birth-tithi
      return (monthly) / the day's tithi chart (daily). `_period_digest` returns `basis` +
      `window_label` so the UI/prompt can name the rung honestly.
- [x] **Endpoints** — `POST /api/astrology/fortnightly-digest`(+`-analysis`), `tithi-pravesha`
      (+`-analysis`); `basis` param on daily/monthly (`_basis()` normalizer). New AI-history sources
      `fortnightly_digest` + `tithi_pravesha`. Prompts: `_build_period_digest_prompt` names whichever
      chart was actually cast; new `_build_tithi_pravesha_prompt` (explains TP as the lunar-return
      counterpart, read *alongside* Varshaphal).
- [x] **Notifications** — cadence `weekly` → **`fortnightly`**. The **paksha boundary IS the schedule**:
      no day picker, just an hour; the scheduler's claim key is the running paksha's start date
      (`_paksha_claim_key`, e.g. `Krishna-2026-06-30`), so it fires exactly once per fortnight. New
      shared `basis` pref feeds the delivered readings.
- [x] **Tools** — `get_fortnightly_digest`, `get_monthly_digest(basis)`, `get_tithi_pravesha` (replaces
      `get_weekly_digest`).
- [x] **Frontend** — `WeeklyDigestPage` → **`FortnightlyDigestPage`** (`/fortnightly-digest`); Monthly
      gains a **Solar / Lunar** toggle (defaults to the global setting, overridable per page); new
      global **`praveshaBasis`** in `SettingsContext` (localStorage `pravesha_basis`) surfaced in
      Settings → General; new **`TithiPraveshaCard`** on the Varshaphal page (own fetch + AI reading,
      collapsible, opens by default when the global basis is lunar) — additive, so the solar annual
      flow is untouched and the two annual charts are read side by side, as tradition has it.
      i18n: `periodDigest.*` reworked + new `tithiPravesha.*`, `settings.general.pravesha*`.

- [x] **(P1) BUGFIX 2026-07-12 — Monthly (lunar) failed to load in prod; basis toggle showed no
      selection** (owner report on jyotirai.win). Two separate bugs:

      **(a) Timeout — the whole digest was far too slow.** `_transit_events_in_window` used
      `drik.next_planet_entry_date` / `next_planet_retrograde_change_date`, which search *forward until
      they find the event* — for a slow graha that can mean stepping months (Saturn: much of a 29-yr
      cycle). It cost **2.77s** locally, i.e. tens of seconds on the NAS, and the gateway timed the
      request out; a 504 returns HTML with no `detail` field, which is exactly why the UI showed the
      *generic* "Couldn't build your reading" rather than a real message. Additionally
      `_tithi_index_start` walked every tithi boundary (**1254** `tithi()` calls, each an
      inverse-Lagrange over 17 lunar-phase samples) — lunar-only extra cost on top.
      FIXED: (1) `_transit_events_in_window` now **samples the window daily and bisects any change**
      (`rasi_chart` is 0.04ms, `planets_in_retrograde` 0.01ms, so the scan is bounded by the window,
      not by how far away the next event is); (2) `_tithi_index_start` **jumps straight to the
      estimated recurrence** off the synodic month and settles (69 calls, not 1254) — verified
      **identical** to the old boundary-walk for all 30 tithi indices, both directions; `_paksha_window`
      reuses it (31/31 days of a lunation land exactly on tithi 1↔16).
      Result: **2.7–3.9s → 12–65ms** per digest (~60–100×). The rewrite is also **more correct**: the
      old "next event per planet" scan could only ever report *one* event per graha, so it missed most
      of them (solar month: **2 events → 7**, incl. Mercury stationing *and* re-ingressing in the same
      window). Same events it did find reproduce on identical dates.


      **(b) Toggle had no active state.** The Monthly Solar/Lunar toggle used
      `control-btn is-active` — a class combination that **exists in no stylesheet** (`.control-btn` has
      no active variant). Switched to the app's real segmented control, `.chart-toggle` /
      `.chart-toggle__btn.is-active` (saffron fill), + `aria-pressed`; gave `.chart-toggle__btn`
      `inline-flex`/`gap` so it can carry a leading icon, and a hover state. Same bug in Settings →
      General, where the new basis control wrote `settings-seg` instead of the real
      **`settings-segment`** container — fixed.

### 25.2 Varshaphal timeouts, and Tithi Pravesha promoted to a full annual view (owner ask 2026-07-12)

- [x] **(P1) BUGFIX — Varshaphal "fails sometimes"** (owner report; confirmed as *slow, then a generic
      error* = the gateway-timeout signature). Profiling showed **36,632 `sidereal_longitude` calls per
      Varshaphal** (73k for Narayana, which pays it twice): `dhasa_year_duration` → `true_sidereal_year`
      locates the Sun's ingress into sidereal Aries with `previous/next_planet_entry_date`, which default
      to **0.01-day micro-steps** — so reaching an ingress up to a year away costs ~36,500 steps. ~650ms
      locally → seconds-to-tens-of-seconds on the NAS. (Same micro-stepping trap already pinned for
      `next_planet_entry_date` in §11's Bhrigu fix — it keeps resurfacing.)
      FIXED with a documented module-level patch of `drik.true_sidereal_year` in `astrology.py`: the Sun
      moves ~0.9856°/day, so we predict each ingress to within a day and **seed the engine's own search
      ~5 days short of it**. It micro-steps those few days instead of a whole year — its own search, its
      own tolerance, so the value is **bit-identical** (verified 1970–2075: 18/18 exact) at ~36x fewer
      calls. Annual-dasha output verified identical across mudda/patyayini/narayana × 4 years (12/12).
      **get_varshaphal: 651ms → 24ms.** This also speeds up every other dasha that uses
      `dhasa_year_duration` (chara, sudasa, …).
- [x] **Tithi Pravesha crashed for 29-Feb births** — the engine centres its ±30-day search on
      `Date(year, birth_month, birth_day)`, which does not exist in a non-leap target year (numpy
      datetime error). New `_tithi_pravesha_dates()` clamps the *anchor* to 28 Feb (it only centres the
      window, so the located date is unchanged) while the birth tithi / lunar month still come from the
      true birth date. Non-leap births take the engine's own path untouched. Also guarded a latent
      `IndexError` when next year's TP couldn't be resolved.
- [x] **Tithi Pravesha → a full annual view with a Solar/Lunar toggle** (owner: *"same toggle for them"*,
      **strictly one at a time**). The bottom TP card is gone; `/varshaphal` now has a **Solar / Lunar**
      toggle like Monthly:
      - **Solar** → Varshaphal (Tajaka solar return) — unchanged.
      - **Lunar** → **Tithi Pravesha**, now at **full parity**: Kundali chart, Muntha, year-lord, the 8
        Sahams, Tajaka yogas, **and its own dasha**.
      - **The dasha is Tithi Ashtottari** — owner confirmed this is what Jagannatha Hora pairs with the
        TP chart, and the pairing is the point: a *tithi*-reckoned dasha for a *tithi*-reckoned chart.
        Engine has it at `dhasa/graha/tithi_ashtottari.py`. **GOTCHA:** its public entry point is
        `get_dhasa_bhukthi`; PyJHora's own `horoscope/main.py` calls a `get_ashtottari_dhasa_bhukthi`
        that **does not exist on that module** — that upstream path is broken, so call the real one.
        Rows are `[(lord,), (y,m,d,fh)]` with **no duration**, so ends derive from the next start.
        Verified: 8 maha periods, Jupiter 19 + Rahu 12 + Venus 21 + Sun 6 + Moon 15 + Mars 8 +
        Mercury 17 + Saturn 10 = **108 years** (the exact Ashtottari allotments).
      - The Tajaka annual dashas (Mudda/Patyayini/Narayana) stay **solar-only** — they belong to the
        solar return — so that picker hides on the Lunar side. Both compute layers return the *same*
        shape, so the whole page renders from `result` either way. History deep-links restore the right
        basis (`source === "tithi_pravesha"` → Lunar).
- [x] **⚠️ LANDMINE PINNED — `_set_ayanamsa()` must run on the MAIN thread.** Swiss Ephemeris keeps its
      sidereal mode in process-global C state; calling `set_ayanamsa_mode` from a **worker thread**
      corrupts it, and every later `swe.calc_ut` then gets a garbage JD
      (`jd -0.001010 outside Moshier planet range`) → every compute returns `failed`. Verified: on a
      worker thread `swe.julday` / `rasi_chart` / `planets_in_retrograde` all work **until**
      `_set_ayanamsa` is called, after which they all fail. **We are safe only because all 129 endpoints
      in `main.py` are `async def`** (checked: zero sync ones), so handlers run on the event loop.
      Declaring one endpoint as a plain `def` — or wrapping a compute in `run_in_threadpool` /
      `asyncio.to_thread` — would silently break every chart on the site. This is also why `TestClient`
      (which drives the app from a worker thread) reports failed transits where a real request succeeds:
      a harness artifact of the same root cause, **not** a production bug. Documented in `_set_ayanamsa`.

- [x] **(P1) FOLLOWUP 2026-07-12 — TP dasha spanned a lifetime; basis toggle hopped position** (owner report):
      - **Dasha showed 1958–2066.** Tithi Ashtottari is a **108-year life dasha**, so its *maha* periods
        run 6–21 years each — a whole-life table next to a 354-day Tithi Pravesha window is useless.
        (Mudda doesn't have this problem because it *compresses* Vimsottari into the annual chart's year;
        Tithi Ashtottari is not an annual dasha and has no such compression.) FIXED:
        `get_tithi_ashtottari` now takes `window_start`/`window_end`; when given, it computes at the
        **antara** level (`dhasa_level_index=3` — the granularity that actually subdivides a year) and
        keeps every period **overlapping** the window (not merely starting inside it, or the period
        already running when the lunar year opens would be dropped). Yields ~10–13 rows spanning the
        window with no gaps, the direct analogue of Varshaphal's 9-row annual table, current row flagged.
        Sanity-checked against the allotments: Venus maha 21y → Venus bhukti 21×21/108 = 4.08y →
        Venus antara 4.08×21/108 = 9.5 months, matching the computed row exactly. Without a window the
        full maha-level life timeline is still returned (the standalone tool path).
      - **Basis toggle hopped middle↔right.** `.page-controls` is `justify-content: space-between`, and
        the toggle was rendered *before* the solar-only dasha picker — so with 3 groups it sat in the
        middle and with 2 (Lunar, picker hidden) it jumped to the right. FIXED by ordering the groups
        **Year (left) → Annual Dasha (middle) → Annual Return (right)** and pinning the last with a new
        `.controls-group--end { margin-left: auto }`, so it stays hard right no matter how many sibling
        groups render.

---

## 26. Tithi Ashtottari must be **compressed** into the pravesha window (+ TP for arbitrary timeframes)

### 26.0 ✅✅✅ **SOLVED + SHIPPED 2026-07-13 — verified against TWO JHora charts**

> **§26.1 / §26.5 / §26.6 / §26.6b below are SUPERSEDED.** They reason in *days* and hunt an "anchor
> from birth" — both wrong. The trail is kept for context; **the shipped code follows THIS section only.**

**What shipped** (see §26.9 for the build log; §26.7's ± stepper and §26.10's all-rungs pass landed too —
§26 is now complete):
- `web/backend/varsha_tithi_ashtottari.py` — the elongation engine (new module; PyJHora has no
  annual/compressed Tithi Ashtottari, and its *existing* Tithi Ashtottari functions actively cannot
  be used — see the warning below).
- `AstrologyCompute.get_varsha_tithi_ashtottari` / `get_tithi_ashtottari_children`, wired into
  **every rung** of `get_lunar_pravesha` (§26.10 — the cycle is the elongation the window sweeps, so a
  day compresses exactly as a year does). The old §26.2 code (life-dasha antaras filtered to the window)
  is **deleted**.
- `POST /api/astrology/tithi-ashtottari-children` — one level of the tree, computed on expand.
- `TithiAshtottariTree.js` — the expandable Maha → … → Deha tree, on **Daily · Fortnightly · Monthly ·
  Varshaphal**.

**Everything is Moon−Sun ELONGATION.** Nothing is measured in days. (That is why every day-based model
failed: tithis run 0.79–1.06 days, so equal *angles* give unequal *days* — the ±1-day "noise" was
structural, not rounding. The per-maha implied "year length" scattered over 375.6–394.0 days.)

#### The algorithm

Let `E(t)` = `(sidereal Moon − sidereal Sun) mod 360` at instant `t`, and let
`advance(t, d)` = the instant at which `E` has advanced exactly `d` degrees from `t`
(E moves ~13.2°/day; a tithi = 12°).

1. **Cycle** `C = N × 360°`, where **N = the number of lunar months in the chart's year**
   (ordinary **12 → 4320°**, adhika-masa **13 → 4680°**).
2. **Lord + balance come from the chart's own elongation** — the classic "dasha from the chart" rule,
   but in tithi/elongation space instead of nakshatra space. At the chart moment `T` (for a TP chart,
   the pravesha instant):
   - `tithi = floor(E(T)/12) + 1`  →  `lord = ashtottari_adhipathi(tithi)`
   - **`elapsed_fraction_of_that_lord = (E(T) mod 12) / 12`**  ← *degrees* within the tithi, **not** time
   - `lord_span° = allot[lord]/108 × C`
   - `lord_start = advance(T, −elapsed_fraction × lord_span°)`  (i.e. run the elongation backwards)
3. **Then walk forward.** Each successive lord (Ashtottari order: Sun → Moon → Mars → Mercury → Saturn
   → Jupiter → Rahu → **Venus**) spans `allot/108 × C` degrees.
4. **Sub-levels subdivide the parent's DEGREE span**, recursively, to 6 levels
   (Maha → Antara → Pratyantara → Sookshma → Prana → **Deha**):
   `child° = allot[child]/108 × parent°`, and each child sequence **starts on the NEXT lord after its
   parent** (`antardhasa_option = 3`).
5. **Re-anchored PER CHART.** Each TP year's dasha is computed from *that* TP instant — it is **not** one
   continuous cycle from birth. Proof: the *same* Venus maha differs between the owner's two charts —
   `2027-04-05 04:29:23 → 2027-06-17 23:25:07` (from the TP-2026 chart) vs
   `2027-04-10 05:44:10 → 2027-06-17 08:04:45` (from the TP-2027 chart).

Allotments (sum 108): **Sun 6 · Moon 15 · Mars 8 · Mercury 17 · Saturn 10 · Jupiter 19 · Rahu 12 · Venus 21.**
Tithi→lord table is `tithi_ashtottari.ashtottari_adhipathi_dict` (Venus owns tithis 6/14/21/29 — the
owner's janma tithi is #6 → **Venus**, which is exactly the lord both his charts start on).

#### Verification (owner's chart: 1976-06-04 05:45:02, Aligarh)

- **TP 2026 (adhika, C = 4680°).** All 8 maha dasas reproduce JHora to within **2–5 seconds**.
  Sub-levels too: Sun AD = 6/108 × 910° = 50.5556° → **1 s**; Moon PD = 7.0216° → **1 s**;
  Mars SD = 0.5201° → **1 s**.
- **TP 2027 (ordinary, C = 4320°).** Measured elongation span of every maha in JHora's table is *exactly*
  `allot/108 × 4320`: Ven **840.00**, Sun **240.00**, Moon **600.00**, Mars **320.00**, Merc **680.00**,
  Sat **400.00**, Jup **760.00**, Rah **480.00**. Predicting the table forward reproduces JHora to within
  **3.5 seconds**.
- **Balance rule.** Birth elongation `E = 70.7497°` → tithi 6 ✓, and `(E mod 12)/12 = 0.8958`. JHora's
  observed elapsed-fraction of the Venus maha at the TP instant is **0.89533** (2026) and **0.89531**
  (2027) — identical across both charts, and matching the degree-based fraction. The engine's *time*-based
  `1 − t_frac = 0.8635` does **not** match.

#### ⚠️ Do NOT use the engine's Tithi Ashtottari functions for this

- `tithi_ashtottari_immediate_children` is **day**-proportional (`child_years = parent_years × Y/H`) →
  puts the Sun AD ~**5 hours** off. §26.6b's "compression propagates for free" is a **trap**: it
  propagates the *wrong* (linear-in-days) subdivision.
- `_ashtottari_dasha_start_date` uses the **time** fraction (`get_fraction`), not the degree fraction.
- The engine is still useful for the **tables only**: `ashtottari_adhipathi_dict` (tithi→lord + allotment)
  and `_ashtottari_next_adhipati` (lord order).
- (Also note `tithi_ashtottari`'s public entry point is `get_dhasa_bhukthi` — PyJHora's own
  `horoscope/main.py` calls a `get_ashtottari_dhasa_bhukthi` that does not exist. Broken upstream.)

#### Implementation sketch (~40 lines)

```python
def _elong(jd, place):                      # Moon - Sun, sidereal, degrees
    u = jd - place.timezone / 24.0
    return (drik.sidereal_longitude(u, const._MOON)
            - drik.sidereal_longitude(u, const._SUN)) % 360.0

def _advance(jd0, deg, place, step=0.05):   # JD where elongation has advanced `deg`
    # accumulate (e - prev) % 360 over coarse steps, then bisect. ~13.2 deg/day.
    ...

ALLOT = {Sun:6, Moon:15, Mars:8, Mercury:17, Saturn:10, Jupiter:19, Rahu:12, Venus:21}  # 108
ORDER = [Sun, Moon, Mars, Mercury, Saturn, Jupiter, Rahu, Venus]

def tithi_ashtottari(chart_jd, place, cycle_deg):        # cycle_deg = N*360, N = lunar months
    E = _elong(chart_jd, place)
    lord = adhipathi(int(E // 12) + 1)                   # tithi -> lord
    span = ALLOT[lord] / 108 * cycle_deg
    start = _advance(chart_jd, -(E % 12) / 12 * span, place)   # wind back the balance
    for _ in range(9):                                   # the running lord + a full cycle
        span = ALLOT[lord] / 108 * cycle_deg
        end = _advance(start, span, place)
        yield lord, start, end, span                     # recurse on (start, span, lord) for children
        start, lord = end, next_lord(lord)

def children(parent_start, parent_deg, parent_lord, place):   # one level down; recurse to 6
    lord = next_lord(parent_lord)                        # antardhasa_option = 3
    cur = parent_start
    for _ in range(8):
        d = ALLOT[lord] / 108 * parent_deg
        end = _advance(cur, d, place)
        yield lord, cur, end, d
        cur, lord = end, next_lord(lord)
```

Expand **lazily** — full depth to Deha is 8⁶ ≈ 262k rows. We already have the expandable-tree UI pattern
on the Dasha page. Filter the top level to the maha dasas overlapping the TP window (JHora shows the
running one from the previous cycle first — the owner's *"3/17 one overlaps with last year's"*).

**Remaining unknown: how JHora decides N (12 vs 13).** Our `get_tithi_pravesha` window span already tells
us (354/355 d → 12; 383/384 d → 13), so `N = round(span_days / 29.530588)` is a sound derivation and
matches both verified charts. Confirm on a third year if it ever looks off.
*(Shipped as `vta.lunar_months_in()`. The 2026 → 2027 step flips 13 → 12 by itself, and both years
reproduce JHora, so the derivation is holding.)*

### 26.9 Build log — what the implementation found that the spec didn't (2026-07-13)

The algorithm in §26.0 was right, but two things only surfaced once it was wired to the real chart:

**1. 🔑 The pravesha instant itself has to be solved in DEGREES.** This was the whole ballgame. The
engine's `vratha.tithi_pravesha` finds the right *day*, but interpolates the time linearly between the
tithi's start and end (`t_time = s_end − t_frac × t_len`) — which lands **~50 minutes early**. Invisible
in a date; fatal in a dasha, because the balance rule winds the elongation back by up to a full maha span
(~910°), **amplifying that error ~50× into a 2.5-day shift of every period**. First run with the engine's
instant put Venus at 2026-03-19 (JHora: 03-17) and *nothing* matched. Refining the instant to the moment
the Moon−Sun elongation actually regains its birth value (`vta.refine_pravesha`) snapped all nine maha
rows onto JHora at once. **The pravesha instant is not a date — treat it as an angle.**

**2. ⚠️ Consequence: the TP chart was being cast at NOON.** `get_lunar_pravesha` used
`swe.julday(ty, tm, td, 12.0)` for the annual rung — so the Tithi Pravesha *chart* (lagna, houses,
Sahams) was cast at midday of the pravesha date, not at the pravesha moment. Now cast at the exact
instant, which is ~50 min ≠ noon → **the TP lagna has changed**. The instant is surfaced on the page
(`window.start_at`) so it can be checked against JHora's own TP chart. *Owner: worth one eyeball.*

**3. ⚠️ The table is hypersensitive to birth SECONDS** — ~**75 seconds of dasha shift per 1 second of
birth time** (the same ~5.7-days-per-degree amplification). `get_lunar_pravesha` was silently dropping
the seconds from `tob`; it now honours them when supplied. This also explains the residual vs JHora:
we land within **~90 s**, which corresponds to ~1 second of difference in the assumed birth instant —
i.e. we are at the floor of what the input precision supports, not carrying a modelling error. (§26.0's
"2–5 seconds" was measured by anchoring on JHora's *own* reported TP instant; computing our own instant
from `tob` is what costs the ~90 s.)

**Verified end-to-end in the browser** against both JHora charts: TP-2026 (adhika, N=13) reproduces all
nine maha rows; TP-2027 (ordinary, N=12) reproduces Venus at `05:45` vs JHora `05:44:10`. Drill-down to
Deha works (each level tiles its parent exactly, ~5 ms per expand). Solar/Mudda table unaffected.

**Also fixed in passing:** `VarshaphalPage`'s `formatDate` parsed bare `YYYY-MM-DD` as *UTC* midnight, so
west of Greenwich every date rendered a day early ("Lunar year begins: May 21" under "Pravesha instant:
May 22"). Date-only strings are now pinned to local midnight.

### 26.1 What JHora actually does (verified numerically from the screenshot)

JHora's panel is titled *"Tithi Ashtottari Dasa of Janma tithi in D-1 (useful especially in Tithi
Pravesha charts)"* and lists **Maha Dasas** whose periods are **days, not years**:

| Lord | JHora span | days | allotment/108 × cycle | diff |
|---|---|---|---|---|
| Ven | 2026-03-17 → 2026-05-30 | 74.0 | 74.61 | −0.6 |
| Sun | 2026-05-30 → 2026-06-20 | 20.87 | 21.32 | −0.45 |
| Moon | 2026-06-20 → 2026-08-12 | 53.49 | 53.29 | +0.20 |
| Mars | 2026-08-12 → 2026-09-09 | 28.36 | 28.42 | −0.06 |
| Merc | 2026-09-09 → 2026-11-09 | 60.43 | 60.40 | +0.03 |
| Sat | 2026-11-09 → 2026-12-15 | 36.48 | 35.53 | +0.96 |
| Jup | 2026-12-15 → 2027-02-20 | 66.97 | 67.50 | −0.53 |
| Rah | 2027-02-20 → 2027-04-05 | 43.31 | 42.63 | +0.67 |
| Ven | 2027-04-05 → 2027-06-17 | (next cycle) | | |

**Conclusion — JHora COMPRESSES the whole 108-"year" Ashtottari cycle into ONE lunar year**, exactly as
**Mudda compresses Vimsottari into the solar year**:
- One full cycle (Ven → … → Rah) = **2026-03-17 → 2027-04-05 = 384 days** = a **13-month adhika-masa
  lunar year** (12-month = 354.4d; 13-month = 383.9d). The 9th row is the *next* cycle's Venus.
- Every maha period = `ashtottari_allotment[lord] / 108 × lunar_year_length`
  (allotments Sun 6, Moon 15, Mars 8, Mercury 17, Saturn 10, Jupiter 19, Rahu 12, Venus 21 = 108).
  Every row matches to within ~1 day.
- The sequence **starts at the TP entry** with a (near-)full Venus — so the start lord is *not* simply
  "whatever is running in the life dasha".

### 26.2 What we shipped in §25.2 (WRONG — replace)

We showed the **antara** periods of the **uncompressed 108-year life dasha**, filtered to the TP window
(`get_tithi_ashtottari(window_start, window_end)` → `dhasa_level_index=3`). That is a *different
construct*: different lords, different spans (owner's chart shows `Saturn › Jupiter › Mercury` where
JHora shows `Ven / Sun / Moon / Mars / …`). It was a reasonable guess at "scope it to the year" but it
is not the technique. **Rip it out and implement the compressed annual dasha.**

### 26.3 Engine reality

- **PyJHora has NO annual/compressed Tithi Ashtottari.** `dhasa/annual/` ships only `mudda.py`
  (Varsha Vimsottari) and `patyayini.py`. So this must be written.
- **`mudda.py` is the exact template to port.** Its compression is
  `duration = const.varsha_vimsottari_days[lord] * year_duration / 360.0`, and its start lord is the
  natal Vimsottari lord **advanced by the year count**: `lord = (lord + years) % 9`.
- The Ashtottari pieces we need already exist in `dhasa/graha/tithi_ashtottari.py`:
  `ashtottari_adhipathi_dict` (lord → [tithi_list, allotment]), `_ashtottari_adhipathi(tithi_index)`
  (janma-tithi → lord), `_ashtottari_next_adhipati(lord)`, `human_life_span_for_ashtottari_dhasa = 108`.
- So: **new `varsha_tithi_ashtottari`** = Mudda's algorithm with the Ashtottari lord table + a **lunar**
  year length (the real TP window: 354 **or 384** days — the adhika-masa case is NOT an edge case, it's
  the owner's actual year), anchored at the TP instant.
- ⚠️ Reminder: `tithi_ashtottari`'s public entry point is `get_dhasa_bhukthi` — PyJHora's own
  `horoscope/main.py` calls a `get_ashtottari_dhasa_bhukthi` that does not exist (broken upstream).

### 26.4 Second owner ask — **TP for today / arbitrary timeframes**

> *"we should have tp for today also, as jhora has that capability … Looks like you give tithi
> ashtottari dasa annually or daily or others option and it gets you dasa for that time frame."*

JHora lets you pick the **pravesha timeframe** and computes the chart + its compressed dasha for *that*
frame. We only expose the **annual** TP (via the year stepper). Wanted:
- **TP for today** — the TP window containing today. NOTE: `get_lunar_pravesha("annual", …)` **already
  auto-selects the window containing `date` when `year` is None** — the Varshaphal page just always
  passes an explicit `year`. So this is mostly a UI affordance (a "Today" button / default), not new math.
- **Other timeframes** — a selector so the TP-style chart + compressed Tithi Ashtottari can be cast for
  a day / month / etc. This mirrors the Tajaka ladder (`years → months → sixty_hours`) that
  `drik.next_solar_date` already exposes on the solar side, and pairs naturally with our lunar ladder
  from §25.1 (tithi → paksha → lunar month → TP year).

### 26.5 Owner's chart + what we PROVED (2026-07-12 investigation)

Owner supplied his birth data so the rule could be reverse-engineered against the screenshot:

**DOB 1976-06-04 · TOB 05:45:02 · Aligarh, UP, India · lat 27.845709, lon 78.333733, TZ +5.5.**
Screenshot is his TP chart for **2026**.

**✅ PROVED — the start lord is the janma-tithi lord, with NO year-advancement.**
His janma tithi is **#6 (Sukla Shasti)**. `tithi_ashtottari.ashtottari_adhipathi_dict` maps tithi 6 →
**Venus** (Venus tithis = 6, 14, 21, 29) — and JHora's table starts on **Venus**. So *unlike* Mudda
(which advances the natal lord by the year count, `(lord+years)%9`), this is simply
`_ashtottari_adhipathi(janma_tithi)`. Rule settled.

**✅ PROVED — the compression is `allot/108 × lunar_year`** (see the table in §26.1; all 8 rows match to
within ~1 day, cycle = 383.7d).

**✅ PROVED — our TP *date* is right; JHora's dasha is NOT anchored to it.** Tithi is ayanamsa-independent
(a Moon–Sun elongation), so these are robust:

| Date | tithi | tamil month | lunar month |
|---|---|---|---|
| Birth 1976-06-04 | **#6** | 1 | 3 |
| **Our** TP-2026 start 2026-05-21 | **#6** ✅ | 1 ✅ | 3 ✅ |
| **JHora's** cycle start 2026-03-17 | #28 ❌ | 11 ❌ | 0 ❌ |

Our TP entry (2026-05-21, Sukla Shasti, Vaikaasi) correctly reproduces the birth tithi + Tamil month +
lunar month. JHora's 2026-03-17 matches **none** of them — it is **not** a Tithi Pravesha instant. So the
compressed dasha is a **continuously-running cycle** that the TP screen merely *displays*; it is not
re-anchored to the TP entry each year. (Also confirmed: 2026 is a genuine **adhika-masa** year — the
engine flags lunar month 3 as leap — which is why the cycle is 384d, not 354d.)

**❌ REFUTED — a continuous cycle from birth with a CONSTANT year length.** Simulating the engine's own
balance rule (`_ashtottari_dasha_start_date`: `start = jd_dob − (1 − t_frac) · allot · Y/108`, then
`+= allot · Y/108` per lord, cycling every `Y`) and solving for the `Y` that lands a Venus period on
2026-03-17 08:32:03 fits **nothing**:

| Y candidate | days | best Venus start near target | error |
|---|---|---|---|
| mean lunar year (12 mo) | 354.367 | 2025-09-28 | −169.9 d |
| adhika lunar year (13 mo) | 383.897 | 2026-09-12 | +179.5 d |
| tropical year | 365.242 | 2026-04-04 | **+17.7 d** (best, still bad) |
| sidereal year | 365.256 | 2026-04-04 | +18.4 d |
| `true_tithi_year(birth)` | 354.500 | 2025-10-05 | −163.2 d |

### 26.6 The one open question — ✅ SUPERSEDED by §26.0 (kept for the trail)

✅ **What anchors the cycle at 2026-03-17?** *(ANSWERED 2026-07-13 — see §26.0: nothing does. The
cycle is re-anchored per chart and measured in elongation, not days.)*

The original reasoning, kept for the trail: the leading hypothesis, given the negative result above and
the fact that the observed cycle is 384d (adhika) rather than 354d: **JHora recomputes the lunar-year
length at each cycle** (true lunar year, alternating ~354 ↔ ~384 as adhika months fall), so a constant
`Y` cannot reproduce the anchor after ~50 years of accumulated cycles. NOTE the engine sets
`year_duration = drik.dhasa_year_duration(jd=…)` **once**, from the birth JD — so if this hypothesis is
right, PyJHora's model is structurally different and we must iterate cycle-by-cycle ourselves.

**Concrete experiment:** iterate forward from birth, recomputing `drik.true_tithi_year(jd, place)` (or
`dhasa_year_duration(..., TRUE_LUNAR_YEAR)`) at the start of *each* cycle, and check whether a Venus
period opens at **2026-03-17 08:32:03**. If it does, the algorithm is settled and we assert our output
byte-matches all 9 rows of the screenshot. If not, try anchoring at a lunar new year (Chaitra Sukla
Pratipada 2026 ≈ 2026-03-19 — suggestively close to 2026-03-17, though the tithi there is 28, i.e. two
days *before* the new moon that opens Chaitra).

Remaining smaller questions:
- **Balance at the first period?** Venus shows 74.0d vs a full 74.61d — genuine balance, or rounding?
  Settled automatically once the anchor is solved.

### 26.6b ✅ Drill-down: owner confirms JHora goes all the way to **Deha-antardasa** — and it's FREE

Owner (2026-07-13): *"it has all the breakup until Deha-antardasas."* The screenshot's maha table is just
the top level. Investigated — this is the **easy** part, and it settles the design:

- **The engine's depth levels line up exactly** (`const.MAHA_DHASA_DEPTH`):
  `1 = Maha · 2 = Antara (Bhukthi) · 3 = Pratyantara · 4 = Sookshma · 5 = Prana · 6 = Deha`.
  `tithi_ashtottari` supports `dhasa_level_index` 1..6, so **Deha is reachable**.
- **🔑 KEY FINDING — compression propagates down the tree for free.**
  `tithi_ashtottari.tithi_ashtottari_immediate_children(parent_lords, parent_start, parent_end, …)`
  returns ONE level of children for a given parent span, and its arithmetic is **scale-free**:

  ```
  parent_years = (end_jd - start_jd) / year_duration
  child_years  = parent_years * (Y / H)          # Y = lord allotment, H = 108
  child_end    = jd_cursor + child_years * year_duration
  ```

  `year_duration` **cancels out** — each child is simply `allot/108 × (parent span)`. So once we compute
  the **compressed maha** periods ourselves, we hand each maha's `(start, end)` to
  `immediate_children` and **every level below (Antara → Deha) is automatically compressed**. No
  per-level compression logic needed, and no `year_duration` fiddling.
  **VERIFIED** against JHora's own compressed Venus maha span from the screenshot (73.92 d): the 8
  children come back exactly proportional (Venus 14.37 / Sun 4.11 / Moon 10.27 / Mars 5.48 /
  Mercury 11.64 / Saturn 6.84 / Jupiter 13.00 / Rahu 8.21) and sum **exactly** to the parent — the helper
  even snaps the last child to the parent end (`children[-1][2] = end_jd`), so there is zero drift.
- **⇒ Build it as a lazy expandable tree, not a flat table.** Full expansion to Deha is 8⁶ ≈ **262,144
  rows** — it must be expand-on-demand. `immediate_children` is purpose-built for that, and we already
  have the UI pattern: the Dasha page's tree + `tools.get_dasha_children(lords_path)`.
  `tithi_ashtottari.get_running_dhasa_for_given_date(current_jd, jd_at_dob, place,
  dhasa_level_index=DEHA)` gives the running chain at all 6 levels for "now" highlighting.
- ✅ **ANSWERED — `antardhasa_option`.** *(§26.0 step 4: option **3**, the next lord after the parent —
  verified against both of the owner's JHora charts.)* Originally: it decides where each child sequence *starts*. Engine default is
  `3` = the **next** lord after the parent; option `1` = the **parent** lord itself:

  | option | children of a Venus maha |
  |---|---|
  | 1 | **Venus** → Sun → Moon → Mars → Mercury → Saturn → Jupiter → Rahu |
  | 3 (engine default) | **Sun** → Moon → Mars → Mercury → Saturn → Jupiter → Rahu → Venus |

  Which does JHora use? **A screenshot of any ONE expanded maha in JHora settles this instantly** — if
  the first sub-period repeats the maha lord, it's option 1; if it starts on the next lord, it's 3.

### 26.7 ✅ SHIPPED 2026-07-13 — ± stepper for day / fortnight / month, like the annual one

> *"add that the person can +/- days, fortnight, month just like annual"*
> *"all daily, fortnight, monthly should allow to look ahead and back as well like +/- we have in annual"*

`/varshaphal` had a **year** stepper; the three shorter cadences were hard-wired to *today* and could
only ever show the current window. Each cadence now steps **its own rung of the pravesha ladder**, so
the ± lands on a real window rather than an arbitrary date offset:

| Page | − / + steps by |
|---|---|
| `/daily-digest` | one **calendar day** |
| `/fortnightly-digest` | one **paksha** (~14.8d) |
| `/monthly-digest` | one **month** on the selected basis — Maasa Pravesha (~30.4d) or birth-tithi return (~29.5d) |

**No new math — the backend already took a `date` and snapped it to the window containing it.** The
whole card (opening panchanga, dasha, in-window transit events, the pravesha chart + its Muntha and
Tajaka yogas, and the AI reading) recomputes for whatever window you land on, because `_period_digest`
anchors *everything* to the passed date, not to the wall clock. The **Refresh** button becomes
**Today / Current** whenever you are off the present window.

**Step off the window's own boundaries — never by a nominal length.** Pravesha windows are not a fixed
number of days (a paksha runs 13–16d, a Maasa 29–32d; the observed spans above are all over the place),
so the pages hop using the boundaries the backend just returned: `+` re-anchors to `end_date + 1 day`,
`−` to `start_date − 1 day`. One day past a boundary is always inside the adjacent window whatever its
true length, so the walk stays contiguous with no gaps and no repeats. Verified through the UI: five
consecutive windows on each of the three ladders, ± round-tripping back to the same window.

- 🐛 **Fixed en route — `get_masa_pravesh` could return a window that did not contain the date.**
  It picks the (year, month) index from a *linear* fraction of the tropical year from birth, but the
  true Maasa Pravesha is where the Sun actually reaches natal-longitude + 30°k — which drifts a day or
  two off an even 1/12. For 2026-07-13 it returned `2026-07-15 → 2026-08-15`, a window **starting two
  days after the date being asked about** (so "This Month" was already showing next month), and `−`
  would then re-select that same window and appear stuck. The estimate is now **snapped**: solve the
  window boundaries and walk the month index until the date really falls inside. Both the digest and
  the standalone Maasa Pravesha chart benefit.

### 26.10 ✅ Tithi Ashtottari on **every** rung + the daily lunar basis — SHIPPED 2026-07-13

> *"I do not see any lunar for daily, so does it calculate automatically"* · *"we should add tithi
> ashtottari for each one of them as well"*

**The daily lunar chart was unreachable.** `get_daily_digest(basis="lunar")` has always cast the day's
Tithi Pravesha chart — but `api.js` never sent `basis` and the backend defaults to `"solar"`, so the whole
path was **dead code**. `DailyDigestPage` now carries the same Solar/Lunar toggle the fortnight/month page
has (defaulting to Settings → pravesha basis). The daily *AI* call was missing `basis` too.

**The compressed dasha now runs on all four rungs, not just the annual one** — and the generalization is
free, because the compression is angular. Every rung is a clean fraction or multiple of a turn, since each
is *defined* by an elongation boundary (measured, owner's chart):

| rung | span | elongation swept = `C` |
|---|---|---|
| tithi (day) | 0.85 d | **12°** (one tithi) |
| paksha (fortnight) | 14.41 d | **180°** (half a turn) |
| month | 29.45 d | **360°** (one turn) |
| annual (TP) | 384.03 d | **4680°** (13 turns — adhika) |

So `C` is just **the elongation the window sweeps** (`vta.cycle_degrees`), and the same construction tiles
a day exactly as it tiles a year — verified: one full 8-lord cycle sums to `C` to within 1e-6° on all
four. Sub-annual windows open *on* a tithi boundary, so their balance is zero and the cycle aligns exactly
with the window; only the annual rung carries a running balance from before the window (as JHora shows).

**⚠️ This killed a trap and settled an open question:**
- **`C` is no longer `round(span_days / 29.53) × 360`.** That heuristic is fine for a year but **wrong
  below a month** — it rounds a fortnight's 14.4 days up to *one lunar month*, giving **360° instead of
  180°**, and the dasha would have silently run at **half speed**. Deriving `C` from the sweep is exact at
  every rung. (So do NOT reuse `lunar_months_in` to size a cycle; it is display-only now.)
- It **answers §26.0's last unknown** — *"how does JHora decide N, 12 vs 13?"*. N is simply the whole
  turns the window sweeps: counted, not rounded. Annual still comes out at exactly 4680° / 4320°, and both
  JHora charts still reproduce to the second.

Payload: `get_lunar_pravesha` now returns **`tithi_ashtottari`** on every rung, with `annual_dasha` kept as
an alias on the annual rung so `/varshaphal` reads one key for both the solar (Mudda/Patyayini/Narayana)
and lunar sides. The expandable tree renders on **Daily · Fortnightly · Monthly · Varshaphal**.

### 26.11 ✅ Dedicated Tithi Pravesha page, with the rung selector — SHIPPED 2026-07-13 (**§26 COMPLETE**)

> *"may be can have a dedicated tile and page for TP and user can select daily, fortnight, month and annual"*

**New page `/tithi-pravesha`** (dashboard tile + nav drawer, Moon icon) — one page, four cadences. A
**Window** selector picks the rung (Day / Fortnight / Month / Year) and a ± stepper walks *that* rung one
whole window at a time, hopping off the window's own boundaries (`end + 1d` / `start − 1d`) rather than
adding a nominal length, so the walk stays contiguous whatever the true span. Switching rung **re-anchors
on the current window's start**, so you stay where you are on the timeline instead of being thrown back to
today. Each rung shows: the chart cast at the exact pravesha instant, placements, the compressed Tithi
Ashtottari tree, and an AI reading.

**Owner decisions (2026-07-13):**
1. **The TP page is TP's home — `/varshaphal` is now SOLAR-ONLY.** The Solar/Lunar toggle is gone; the page
   is what its name means (the Tajaka solar return) and links across to the lunar side. No more duplicate
   surface to keep in step.
2. **Muntha, year-lord and the Sahams show on the Year rung only.** They are reckoned from the age in
   *years* — a "year-lord" for a 20-hour window is noise. The AI prompt omits them below annual too.

**Backend was nearly free** (the compute layer already did every rung — see §26.10): one generic endpoint
`POST /api/astrology/lunar-pravesha?rung=` + rung validation. The real work was the **AI prompt**, which was
hard-coded as a *year-ahead* reading: `_build_tithi_pravesha_prompt` is now rung-aware (horizon word, target
length 180→280 words, year-only panels omitted, and it names the **running compressed-dasha lord** — the
sharpest thing to say about a window whose maha periods last hours). Verified live on Ollama: the fortnight
reading came back framed as a fortnight, 232 words against a 220 target.

**⚠️ Don't miss this when moving a page:** saved AI readings carry a **route** (`conversations.py`
`SOURCES`), and `tithi_pravesha` pointed at `/varshaphal`. Left alone, every previously-saved TP reading
would have reopened on a page that no longer renders it. Repointed to `/tithi-pravesha`; the page restores
the rung from the saved context and defaults to annual when absent — which is exactly what those older
readings were. Verified: an existing Paksha reading reopens on the new page with the Fortnight rung and its
original window restored.

### 26.12 ✅ One home per thing — digests decluttered, TP button styled (owner ask 2026-07-13)

> *"read this window on TP is not formatted correctly"* · *"why do we still have Lunar under Annual,
> Monthly, Daily and Fortnight is also there, any reasons"*

**The button.** `Read this window` used `btn btn-primary` — a class that exists in **no stylesheet** (the
app's AI buttons are `ui-btn ui-btn--ai`), so it rendered unstyled. Fixed, and the rest of the new page's
49 classes were audited against the CSS: that was the only invented one. *Lesson: when adding a page, grep
the class names against `styles/*.css` — a bogus class fails silently, it does not error.*

**The Lunar toggles — the honest answer is that "basis" meant two different things:**

| Page | Before | After |
|---|---|---|
| `/varshaphal` (Annual) | Solar/Lunar toggle | **gone** (§26.11 — solar-only) |
| `/daily-digest` | Solar/Lunar toggle | **gone** — it *only* added a chart; a day is the same calendar day on either ladder |
| `/fortnightly-digest` | (lunar by definition) | unchanged — no toggle to remove |
| `/monthly-digest` | Solar/Lunar toggle | **KEPT** — here the basis picks the **window itself** (solar Maasa ~30.4d vs lunar birth-tithi return ~29.5d), a real choice about what the reading covers |

**Owner decision: full cleanup.** The digests are *summaries* ("what's happening"); the TP page is where
*charts* live. So the pravesha chart + Muntha + Tajaka yogas + the Tithi Ashtottari tree came out of all
three digests, which now link across to `/tithi-pravesha`. One home per thing.

**⚠️ The chart card was not the only place it leaked.** After deleting the card, the browser *still* showed
"Muntha" on the fortnight and month pages — it was baked into (1) the backend's **highlight strings**
(`f"…lagna: …; Muntha in …"`) and (2) the digest **AI prompt**, which also fed the model the **year-lord**.
Both removed. And the prompt's *instruction* line still said "what the dasha and the progressed
**Lagna/Muntha** set as the backdrop" — left alone, the model would have been asked for a Muntha reading it
was no longer given, i.e. invited to hallucinate one. *Lesson: removing a panel from the UI does not remove
it from the payload, the highlights, or the prompt — grep all four.*

Why Muntha had to go below the annual rung: it advances **one sign per year of age**, so it is *identical*
for every day, fortnight and month of a given year. Presenting it as insight about "this fortnight" is
dressing a constant up as news. (Tajaka yogas **stay** — they are chart aspects, not age-reckoned.)

The daily page still *sends* the global `praveshaBasis` (it just has no toggle), so the page's narrative
and the scheduled **email** digest — which drives basis from notification prefs — continue to read alike.

**Settings had to follow (owner: *"have we made sure to update our settings page"*).** Settings → General's
pravesha-basis hint still claimed it drove *"the Monthly and **annual** readings"* and that *"pages can
override this"* — both now false: Varshaphal is always solar and the TP page always lunar (neither reads
it), and **only Monthly can override**, because only there does the basis pick the *window*. Rewritten to
say exactly what it does: it casts the **Daily and Monthly** readings, Monthly can override, the Fortnight
is always lunar, and Varshaphal / Tithi Pravesha are untouched by it. Settings → **Notifications** keeps its
own basis (it drives the delivered emails) and was already accurate.
**Follow-up — the Monthly toggle was right, its LABEL was wrong (owner: *"monthly still have solar vs
lunar toggle. Any reason?"*).** It looked like leftover duplication because it was labelled *Basis ·
Solar / Lunar* — word for word the toggle deleted from Daily and Varshaphal. But it is not the same thing.
Measured, for 2026-07-13:

| | window | transit events |
|---|---|---|
| Monthly, solar | **2026-07-06 → 2026-08-06** (Maasa Pravesha) | 7 |
| Monthly, lunar | **2026-06-19 → 2026-07-19** (birth-tithi return) | 6 |
| Daily, solar *vs* lunar | *identical* (same date, same panchanga) | — |

So on Monthly the control answers **"which month are you asking about?"** — two different windows with
different events — while on Daily it only ever attached a chart. Relabelled **Month · Solar month / Lunar
month** (i18n `periodDigest.monthType` / `solarMonth` / `lunarMonth`, replacing the `basis*` keys), so it
reads as the window choice it is. Behaviour unchanged.

Also swept the **18 i18n keys** the removals orphaned (`digest.basis*`, `digest.pravesh*`,
`periodDigest.muntha` / `yearLord` / `pravesh*` / `taHint` …). Four pre-existing orphans in `periodDigest`
(`window`, `yoga`, `ingress`, `station`) were left alone — not mine, and out of scope.

### 26.8 Superseded questions (now answered — kept for context)

- ✅ **Start-lord rule.** Mudda advances the natal lord by the year count (`(lord + years) % 9`). Is the
  annual Tithi Ashtottari the same with 8 lords (`(lord + years) % 8`), seeded from the **janma tithi**?
  The screenshot starts on **Venus** with a near-full period — **to pin this down exactly we need the
  owner's birth details (dob / tob / place) and the TP year shown**, so we can reverse-engineer the rule
  and assert our output byte-matches the JHora table above.
- ✅ **Is the first period a true balance?** Venus shows 74.0d vs a full 74.61d — is that a genuine
  (tiny) balance carried from the previous year, or just rounding in our cycle estimate? The birth
  details would settle this too.
- ✅ **Which year length?** Confirm the compression uses the **actual TP window** (354/384d, which is
  what the data shows) rather than a mean lunar year (354.37d).
- **Keep a drill-down?** Do we want bhukti/antara *within* each compressed maha (JHora's panel shows
  maha only), or is the maha table enough?
- **Which timeframes** should the TP selector offer — today/daily, monthly, annual? Anything else?

## 27. Life Timeline — the flagship dasha–transit view (owner ask 2026-07-15, §5.1 of improvements-2026-07.md) — ✅ SHIPPED
Owner picked the flagship idea from the new review doc (`web/improvements-2026-07.md`). One
horizontal, clickable timeline that composes everything already computed onto a single date axis
around today.

**Backend (`astrology.py`):**
- `_planet_sign_spans(pl_idx, jd_start, jd_end, tz)` — the one new primitive: contiguous same-sign
  spans of a slow graha, daily sample + bisection to the hour (like the Bhrigu ingress scanner). A
  retrograde dip naturally breaks into separate spans (each ingress is real). ~0.4s for the whole
  timeline.
- `get_life_timeline(...,years_before=10,years_after=10)` — Vimsottari maha bands + the running
  maha's bhukti bands (clipped to the window); Saturn **Sade Sati (12/1/2), Ashtama (8), Kantaka
  (4)** phases from the natal Moon, Saturn scanned 3 yr before the window so an in-progress phase's
  true start is caught; Jupiter/Saturn/Rahu **ingress** markers; **eclipses** (reuses `get_eclipses`)
  with the luminary's nakshatra, flagged when it lands on a **natal planet's nakshatra**.
  `_SATURN_PHASE_LABELS` maps house-from-Moon → (kind, phase, description).
- `get_timeline_window_context(...,target_date)` — "what's running" at a clicked date: the Maha +
  Bhukti covering it (resolved from the FULL dasha_sequence so far-future dates still get a bhukti,
  not just the running maha), the Saturn phase, and ingresses/eclipses within ±9 months.
- **KEY gotcha found in verification:** eclipses fail under the FastAPI **TestClient** threadpool
  (`swe.lun_eclipse_when` can't find `seplm48.se1` off the main thread) but work fine under real
  uvicorn — the Almanac eclipse endpoint has the identical behaviour, so it's a harness quirk, not a
  bug. The per-eclipse + outer try/except degrade the eclipse layer to empty without breaking the
  timeline.

**Endpoints (`main.py`):** `POST /api/astrology/life-timeline` (compute) + `.../life-timeline-analysis`
(AI; `TimelineAnalysisRequest` carries `target_date`). AI: `llm_service.analyze_timeline_window` +
`_build_timeline_window_prompt` (~260-word reading of the period — maha/bhukti theme, Saturn's
weather framed calmly, nearest turning-point transit; no fatalism/medical/dates). Saved to history
(source `timeline`).

**Smart-lookup tool (`tools.py`):** `get_life_timeline` (in ALWAYS_TOOLS + _DISPLAY "Timing") — no
date → current overview (maha/bhukti, active Saturn phase, next ingresses/eclipses); with
`target_date` → that window's context.

**Frontend (`TimelinePage.js`, route `/timeline`, `GanttChartSquare` icon, dashboard card + nav):**
a clickable SVG (`viewBox` + explicit CSS height + `preserveAspectRatio="none"` so lanes keep full
height) with stacked lanes — year gridlines, maha band (per-graha colour), bhukti band, Saturn
phases, ingress lollipops, eclipse dots (red-ringed = on a natal nakshatra), a dashed **today** line
and a solid **selected** line. Click anywhere → a "what's running" panel (maha/bhukti chips, Saturn
phase, nearby ingresses/eclipses with natal-nakshatra hits in red) + a **Read this period** on-demand
AI reading. `± 5/10/15/20 year` window picker. `styles/Timeline.css`; i18n `timeline.*` (en full;
hi/sa nav+card). api.js `getLifeTimeline`/`analyzeLifeTimelineAI`.
- **BUG found & fixed in live verification:** `segRect` returned `{x, w, y, h}` spread onto `<rect>`,
  but SVG rects need `width`/`height`, not `w`/`h` — React passed them through as invalid attrs so
  every band rendered **0×0** (invisible). Fixed to return `{x, y, width, height}`. Verified live on
  the owner's chart (Moon→Mars→Rahu maha, Ashtama Shani + Sade Sati-rising phases, eclipses flagged
  on natal Mars/Saturn, click→panel all correct).

**Still open on this feature (v1 limits, non-blocking):** far-future *bhukti* bands aren't drawn on
the chart (only the running maha's are — the panel/AI still resolve them); eclipse markers cluster in
the next ~3 yr (get_eclipses `count` cap); no zoom/pan (window picker only).

## 28. Planet-condition flags + conditional-dasha recommender (§5.2 + §5.4 of improvements-2026-07.md) — ✅ SHIPPED 2026-07-15
Two cheap, high-value follow-ons after the Life Timeline.

**§5.2 Planetary Conditions (`get_planet_conditions`, astrology.py):** the classical point-conditions
that colour a planet but are invisible on a plain chart — **Combust** (`charts.planets_in_combustion`),
**Vargottama** (D1 sign == D9 sign), **Pushkara Navamsa/Bhaga** (`planets_in_pushkara_navamsa_bhaga`),
**Mrityu Bhaga** (`planets_in_mrityu_bhaga` — needs a `drik.Date` + `(h,m,s)` tuple, returns idx or
'Md'/'L'), **Marana Karaka Sthana** (`get_planets_in_marana_karaka_sthana`), **Gandanta** (water→fire
junction: last/first 3°20' of Cancer/Scorpio/Pisces ↔ Leo/Sagittarius/Aries), **Graha Yuddha**
(two tara-grahas sharing a sign within 1°), **Retrograde** (tara-grahas only — Rahu/Ketu are Mean nodes,
perpetually retro = noise; luminaries never retro). Each flag carries a tone
(benefic/challenging/neutral) for UI colour + AI framing. `POST /api/astrology/planet-conditions`
(+`-analysis`; `analyze_planet_conditions`/`_build_planet_conditions_prompt` — honest, no
lifespan/medical, "mrityu bhaga is a degree not a death statement"). Smart-lookup tool
`get_planet_conditions` (ALWAYS_TOOLS + _DISPLAY "Core chart"). Frontend: **Planetary Conditions card
on AdvancedPage** (loads independently like longevity; tone-coloured `.pc-flag` chips per flagged
planet + self-contained AI reading). i18n `conditions.*` (en; hi/sa fall back). Verified live on the
owner's chart: Moon gandanta, Venus combust+vargottama+pushkara, Saturn pushkara bhaga, etc.

**§5.4 Applicable dashas (`get_applicable_dashas`, astrology.py):** wraps
`dhasa.graha.applicability.applicability_check` (BPHS rules) → the conditional nakshatra dashas that
also apply to THIS nativity, each mapped via `_APPLICABLE_DASHA_INFO` to (name, when-it-applies blurb,
DhasaPage picker key | None). `POST /api/astrology/applicable-dashas` (factual, no AI). Frontend:
a **"For this chart, tradition also recommends…" banner** in DhasaPage's `OtherDashaSystems` card —
chips with a picker key deep-link into the system picker (`onChange`), the rest render static.
i18n `dhasa.applicableTitle/applicableNote`. Verified live (owner → Shashtihayani, static; another
chart → ashtottari).

**Verify-skill note:** both were driven in a real browser (Playwright) after the API smoke test — the
Life Timeline (§27) proved that build-green + API-200 is NOT enough for SVG/DOM correctness.

**Still open from §5 of improvements-2026-07.md:** Kundali-hover flag badges + a chart_context.py
conditions block (so every AI reading knows), then §5.1's follow-ons and the rest (strength page,
friendship matrix, avasthas, unknown-birth-time mode, MCP, iCal, …).

## 29. Planet-condition flags — finish the reach (chart_context + Kundali badges) — ✅ SHIPPED 2026-07-15
Completed §5.2's two remaining follow-ons so the flags reach *every* reading, not just the Advanced card.

- **chart_context.py:** new `conditions` section (default-on in `DEFAULT_SECTIONS`) → compact block of
  the flagged planets (planet/sign/house + label/tone per flag). `llm_service._render_context_block`
  renders it as "Planet Conditions (classical flags; …)" so every /ask, /predict etc. reading now
  knows a planet is combust/vargottama/gandanta/… .
- **Tool plumbing fixed:** `get_planet_conditions` moved OUT of `ALWAYS_TOOLS` INTO
  `SECTION_TOOL["conditions"]` so the tri-state seed/tool/off semantics apply (seeded → not also
  exposed as a tool; off → neither). Verified: conditions=tool exposes it, seed/off hide it.
- **Ask page:** added `{ key: "conditions", labelKey: "ask.sectionConditions" }` to `CONTEXT_SECTIONS`
  + `conditions: "tool"` to `DEFAULT_SECTION_STATE`; i18n `ask.sectionConditions`.
- **Kundali-hover badges:** both `NorthIndianChart` (SVG `<title>` + a tone-coloured `●` tspan) and
  `SouthIndianChart` (HTML `title` attr + `.si-cond-dot`) gained an optional `conditions` prop (the
  flagged-planets array; keyed by the planet `fullName` already carried on each item). Tone = worst of
  the planet's flags (challenging > benefic > neutral). BirthChartPage fetches `getPlanetConditions`,
  adds a **"Show conditions"** toggle (persisted `showConditions`, `ShieldAlert` icon, alongside the
  aspects/arudhas toggles) and passes `conditions` to the D1 Kundali. i18n
  `conditions.showOnChart/hideOnChart/hoverHint`.
- Verified live: 5 dots on the owner's D1 with correct colours (Venus #e34234 combust-wins, Moon
  #e34234 gandanta, Saturn/Rahu/Jupiter #2E9E5B), tooltips list the flags; the context block renders
  in the prompt; build + eslint green.

**Still open from §5:** avasthas (§5.3), strength page (§2.2), friendship matrix (§2.5),
unknown-birth-time mode (§5.8), MCP (§2.3), iCal (§5.10), …

## 30. Avasthas — planetary states (§5.3 of improvements-2026-07.md) — ✅ SHIPPED 2026-07-15
Desktop JHora shows the avasthas but the PyJHora engine has NO function for them (the
`deeptaamsa`/`utils.deeptaamsa_range_of_planet` is unrelated Tajaka orb math), so computed web-side
from longitude + dignity — like `_mangal_dosha`/gandanta were.

**`get_avasthas` (astrology.py), seven grahas (Sun..Saturn):**
- **Baladi** (5, by degree): 6° parts → Bala/Kumara/Yuva/Vriddha/Mrita in ODD signs (Aries=0 is the
  1st=odd, i.e. `sign0 % 2 == 0`), **reversed** in even signs. Yuva (prime)=full strength, Mrita=none.
- **Jagradadi** (3, by dignity): own/exalt→Jagrat (awake), friend/neutral→Swapna (dreaming),
  enemy/debilitated→Sushupti (asleep).
- **Deeptadi** (9): dignity base (exalted→Deepta, own→Swastha, friend→Mudita, neutral→Shanta,
  enemy→Deena, debilitated→Dukhita) with **affliction overrides** — combust→Vikala, in graha
  yuddha→Kopa, co-tenant with a malefic (Mars/Saturn/Rahu/Ketu)→Khala. Each state carries a tone.
- Dignity uses `const.planet_relations[planet][sign_lord]` (3=friend/2=neutral/1=enemy/5=self) +
  `EXALTATION_SIGN`; new module consts `_RASI_LORD_IDX`, `_BALADI_*`, `_JAGRADADI_INFO`,
  `_DEEPTADI_INFO`.

**Wiring:** `POST /api/astrology/avasthas`(+`-analysis`; `analyze_avasthas` /`_build_avasthas_prompt` —
frames avasthas as a vitality/mood nuance vs raw Shadbala, no medical/lifespan). Smart-lookup tool
`get_avasthas` in `SECTION_TOOL["avasthas"]` + _DISPLAY "Core chart". Default-on `avasthas` section in
`chart_context.py` (compact Baladi/Jagradadi/Deeptadi line per graha, rendered in
`_render_context_block`) so every AI reading sees it. Frontend: **Avasthas card on AdvancedPage**
(Hourglass icon, 4-col table, Deeptadi as a tone-coloured `.pc-flag` chip, `.av-sub` muted sub-labels,
self-contained AI reading). api.js `getAvasthas`/`analyzeAvasthasAI`; i18n `avasthas.*` (en; hi/sa fall
back). Verified live on the owner's chart: Venus own→Yuva/Jagrat but Vikala (combust), Mars
debilitated→Sushupti/Dukhita, Jupiter co-tenant with Ketu→Khala; context block renders; build green.

**Still open from §5:** strength page (§2.2), friendship matrix (§2.5), unknown-birth-time mode (§5.8),
MCP (§2.3), iCal (§5.10), chart explorer (§5.5), gochara-vedha (§5.6), nakshatra profile (§5.7), …

## 31. Planetary Strength page (§2.2 of improvements-2026-07.md) — ✅ SHIPPED 2026-07-15
Shadbala was computed (Advanced table + remedies + chart_context) but had no dedicated visual.

**`get_strength` (astrology.py)** composes three engine strength measures under one ayanamsa
set/reset (calls `get_shadbala` first — it manages its own ayanamsa — then re-sets for the rest):
- **Shadbala**: reuses `get_shadbala`'s per-planet six-fold (sthana/kaala/dig/cheshta/naisargika/drik,
  in virupa — they sum to total_shashtiamsa = total_rupa×60), total vs required rupa, ratio, rank.
- **Bhava Bala**: `strength.bhava_bala(jd,place)` → `[shashtiamsa, rupas, ratio]`×12; returned with
  house significations (`_BHAVA_SIGNIFICATION`) + rank.
- **Vimsopaka Bala**: `charts.vimsopaka_{shadvarga,sapthavarga,shodhasavarga}_of_planets` → each
  returns `{planet_idx: [count, "varga list", score]}`; the **score (index [2]) is the 0-20 value**
  (NOT the count — the docstrings mislabel it). All 9 planets.

`POST /api/astrology/strength`(+`-analysis`; `analyze_strength`/`_build_strength_prompt` — reads
strongest/weakest grahas + strongest houses, insists "strength ≠ good/bad", points weak planets at
the Remedies page, no medical/lifespan). Smart-lookup tool `get_strength` (ALWAYS_TOOLS + _DISPLAY
"Strengths & afflictions"). Frontend: **`StrengthPage`** (route `/strength`, `Gauge`, dashboard card +
nav drawer) with CSS-bar visualizations (`Strength.css`): ranked Shadbala **ratio bars** (fill vs a 1.0
threshold marker, green sufficient / red below), a **six-fold stacked bar** per planet (6-colour legend),
**Bhava Bala** bars (12 houses), **Vimsopaka** 0-20 bars, + AI reading. api.js `getStrength`/
`analyzeStrengthAI`; i18n `strength.*` (en full; hi/sa nav+card). Verified live on the owner's chart
(Venus #1 ratio 1.65, Saturn #7 0.95 red; H9/H10/H12 weak; Vimsopaka Moon 16.43/Venus 16.18 top).

**Gotcha:** the `planets` derived list must NOT be a `useMemo` after the `if (!selectedProfile) return`
early-return (react-hooks/rules-of-hooks) — made it a plain sorted const.

**Still open from §5/§2:** friendship matrix (§2.5), unknown-birth-time mode (§5.8), MCP (§2.3),
iCal (§5.10), chart explorer (§5.5), gochara-vedha (§5.6), nakshatra profile (§5.7), marriage
workspace (§2.6), Ashtakavarga transit chips (§2.4), Sade-Sati page (§2.1).

## 32. Sade Sati page (§2.1) + "No Profile" bug fix (owner report) — ✅ SHIPPED 2026-07-15
**Bug (owner report):** readings from the new features (timeline/conditions/avasthas/strength) all
saved under "No Profile" even with a profile selected. ROOT CAUSE: `api.js` has a request interceptor
that injects `profile_id` from `localStorage.selectedProfile`, but ONLY for paths in the
`PROFILE_READING_PATHS` allow-list — and the new `*-analysis` endpoints weren't in it. FIX: added
`life-timeline-analysis`, `planet-conditions-analysis`, `avasthas-analysis`, `strength-analysis`,
`saturn-transits-analysis` to the set. Verified live: all three captured request bodies now carry
`profile_id`. **When adding a new AI-reading endpoint, add its path to PROFILE_READING_PATHS** or its
history lands in the wrong bucket.

**Sade Sati (§2.1):** `get_saturn_transits` (astrology.py) reuses `_planet_sign_spans` (the timeline's
daily Saturn sign-scan) over birth→now+37y, maps each span to house-from-Moon:
- **Sade Sati cycles** = spans in houses 12/1/2, grouped into cycles when the gap between qualifying
  spans exceeds 1 year. Per cycle: the three **phase windows** (12=rising, 1=peak, 2=setting) merged
  across retrograde re-entries via `merge_house` (keeps `sub_windows` + a `retrograde_reentry` flag),
  cycle start/end, is_current/is_past, current_phase.
- **Ashtama** (house 8) and **Kantaka** (house 4) periods via `group_periods` (same >1yr-gap grouping).
- **current** = whichever of sade_sati/ashtama/kantaka covers today.
`POST /api/astrology/saturn-transits`(+`-analysis`; `analyze_saturn_transits`/
`_build_saturn_transits_prompt` — calm, growth-not-doom, no misfortune/illness/death, points to
Remedies for Shani upayas). Tool `get_saturn_transits` (ALWAYS_TOOLS + _DISPLAY "Timing"). Frontend
`SadeSatiPage` (route `/sade-sati`, `Aperture` icon — Orbit was taken by Transit): status banner
(active/warn/clear tones), per-cycle cards with a proportional CSS phase bar (`.ss-bar`) + phase rows
(dot, phase, sign, dates, ℞) + current-cycle red outline, Ashtama/Kantaka two-column list with a "now"
tag, AI reading. `SadeSati.css`; i18n `sadeSati.*` (en full; hi/sa nav+card). Verified live on the
owner's Leo Moon: Sade Sati 1976-82 / 2004-12 (past) + 2034-41 (upcoming), currently Ashtama Shani
2025-2028; 9 phase segments, retrograde re-entries flagged.

**Gotcha (again):** derived values used across the JSX must not be `useMemo` AFTER the
`if (!selectedProfile) return null` early-return — plain const/ternary instead (react-hooks/rules).

**Still open from §5/§2:** friendship matrix (§2.5), unknown-birth-time mode (§5.8) — doing these next;
then MCP (§2.3), iCal (§5.10), chart explorer (§5.5), gochara-vedha (§5.6), nakshatra profile (§5.7).

## 33. Friendship matrix + house-lord placements (§2.5) — ✅ SHIPPED 2026-07-15
`get_friendships` (astrology.py) exposes the engine's `house._get_compound_relationships_of_planets(h2p)`
(compound = natural friendship folded with this chart's temporal placement; returns a 9×9 matrix coded
4=Adhimitra/3=Mitra/2=Sama/1=Shatru/0=Adhishatru — diagonal left 0, treated as self):
- **7×7 matrix** (Sun..Saturn, the classical grahas) with per-cell label + tone (4/3 benefic, 2 neutral,
  1/0 challenging), via new `_COMPOUND_REL`.
- **house-lord placements**: for each house 1-12 from the Lagna, its sign lord (`_RASI_LORD_IDX`) and the
  house that lord occupies, with significations.
- **Parivartana**: planet pairs in mutual sign exchange (lord of A's sign == B AND lord of B's sign == A).
`POST /api/astrology/friendships`(+`-analysis`; `analyze_friendships`/`_build_friendships_prompt`).
Tool `get_friendships` in `SECTION_TOOL["friendships"]` (+_DISPLAY "Core chart"). Default-on
`friendships` section in chart_context (compact: house-lord wiring `L{h} in H{lord_house}` + Parivartana;
the matrix is a visual reference, not seeded) rendered in `_render_context_block`. Ask-page
`sectionFriendships` toggle. Frontend: **Friendships card on AdvancedPage** (`Users` icon) — colour-coded
7×7 matrix grid + house-lord table + Parivartana pills + AI reading; `.fr-*` CSS. i18n `friendships.*`.
- **UI gotcha:** `.slice(0,2)` made "Adhimitra" and "Adhishatru" both read "Ad" (only colour
  disambiguated), and "Sama"→"Sa" clashed with Saturn. Fixed with an explicit `REL_ABBR`
  map: AM / Mi / Nu / Sh / AS.
- Verified live (owner's chart: Sun→Moon/Mars/Jupiter Adhimitra, →Venus Adhishatru, →Saturn Sama;
  house lords correct; no Parivartana).

**Remaining of the three requested:** unknown-birth-time mode (§5.8) — doing next.

## 34. Unknown / approximate birth-time mode (§5.8) — ✅ SHIPPED 2026-07-15
Honest handling of the most common real-world problem: no reliable birth time.

- **`BirthDetails.time_accuracy`** (database.py): `"exact"` (default/None) | `"approximate"` | `"unknown"`.
  Since profiles AND every analyze endpoint use `BirthDetails`, adding it here persists it on the
  profile and threads it to the AI in one shot.
- **Profile form** (ProfileSelectionPage): a "Birth time accuracy" `<select>` after the time field;
  added to formData default + edit-populate + both resets + the saved birth_details.
- **`<BirthTimeBanner>`** (new component + CSS): renders nothing for exact; for **unknown** a red
  banner ("Ascendant/houses/vargas/dasha unreliable — read Moon-based only"), for **approximate** a
  softer amber one; both link to `/rectify`.
- **Chandra Lagna re-base** (BirthChartPage): when unknown, the D1 Kundali gets `lagna={moon sign}`
  (the shared North/South chart already takes a `lagna` prop, so houses re-base to the Moon; planets
  keep their signs) and the subtitle becomes "D1 · Chandra Lagna". Moon sign read from
  `result.planets.Moon.house`.
- **AI context**: `build_chart_context` seeds `time_accuracy`; `_render_context_block` injects a strong
  per-accuracy caveat (unknown → "read Moon-referenced, caveat Lagna/houses"; approximate → "tentative,
  suggest rectification") right under Birth Details, so EVERY reading adjusts.
- i18n `profile.timeAccuracy`/`accuracy*` + top-level `birthTime.*` (en; hi/sa fall back).
- Verified live: seeded an `unknown` profile → banner shows, D1 re-based to Chandra Lagna (Leo=H1, As
  at the Moon), context caveat present for approximate+unknown, exact unchanged.

**Note (not done, possible follow-up):** the D9/varga section still renders under the (unreliable) real
Lagna with only the banner warning — could grey it out when unknown. The banner + Chandra-lagna D1 +
AI caveat deliver the honest-disclosure value for v1.

**§2.1 + §2.5 + §5.8 — the three requested — all shipped.** Remaining §5/§2 backlog: MCP (§2.3),
iCal (§5.10), chart explorer (§5.5), gochara-vedha (§5.6), nakshatra profile (§5.7), marriage
workspace (§2.6), Ashtakavarga transit chips (§2.4), life report (§5.11), RAG citations (§5.12).

## 35. Desktop hamburger nav + the entire leftover §5.x backlog (owner ask 2026-07-16) — ✅ SHIPPED

Owner ask: "add a hamburger for desktop (stop having to go back → down → pick another tile),
then implement all leftover 5.x, update the md files, and make sure every functionality is an
AI tool if it should be." All done in one pass; full frontend prod build green, backend imports
clean (156 routes). Details live in `improvements-2026-07.md` §5.5/5.6/5.7/5.9/5.10/5.11/5.12.

- **Desktop hamburger.** `NavDrawer` was already mounted everywhere (in `PageHeader` + the
  Dashboard nav) but CSS hid the toggle above 768px. Removed that restriction → the drawer now
  opens on every screen size, so you can jump between features from any page. Added the new pages'
  links to the drawer (+ Gochara/Nakshatra/Journal/Life-Report).
- **§5.7 Nakshatra profile** — page `/nakshatra`; tool `get_nakshatra_profile`.
- **§5.6 Gochara-phala with vedha** — page `/gochara`; tool `get_gochara_phala`.
  (Both back onto new `reference_data.py` classical tables + methods on `AstrologyCompute`.)
- **§5.5 Interactive chart explorer** — `<PlanetExplorer>` on the Birth Chart page (chip strip →
  slide-in panel, "Ask AI about this placement" deep-link). Frontend-only; no new tool needed
  (existing tools already expose the underlying data).
- **§5.9 Astro-journal + dasha diary** — page `/journal`; `journal.py` + Mongo CRUD; tool
  `get_journal_entries` (pre-fetched + injected onto `bd._journal` to cross the async/sync
  boundary of tool dispatch).
- **§5.10 iCal feed** — `ical.py` (signed token + RFC-5545); Settings → Calendar tab. Read-only
  feed, not an AI tool (it's a calendar-subscription serializer).
- **§5.11 Composed Life Report** — page `/life-report`; 7-chapter sequential generation + save +
  print. A composition of existing context, so no single new tool (it *uses* the whole context).
- **§5.12 RAG with citations** — `rag.py` (Ollama embeddings, disk-cached, graceful-degrade);
  tool `search_classical_texts`; `rag_corpus/` with an honest seed (no fabricated verse numbers)
  + README; AI-Tools page shows citation on/off.

**AI-tool coverage:** every feature that *should* be model-callable is — new tools
`get_nakshatra_profile`, `get_gochara_phala`, `get_journal_entries`, `search_classical_texts`
(all in `ALWAYS_TOOLS` + the `/api/ai/tools` catalog). iCal and Life Report are deliberately not
tools (a calendar serializer and a full-report composition, respectively — neither is a discrete
datum the model fetches). Nakshatra & Gochara readings are registered in `conversations.SOURCE_META`
so their saved readings deep-link correctly from the unified history; Life Report too (`life_report`).

**Still open after this pass:** §2.3 MCP/public API, §2.4 Ashtakavarga transit chips, §2.6 marriage
workspace, §2.7 more chakras; §3.2 golden-value backend tests; todo.md §14 Help/FAQ, §15 compact/tabs.

## 36. Essentials vs Everything — hide the depth from newcomers (owner ask 2026-07-16) — ✅ SHIPPED

Owner feedback: **we have built too much**. A newcomer opened the app to 40+ feature routes
(Jaimini, KP, Pancha-Pakshi, Sarvatobhadra, Bhrigu markers, Tithi Pravesha…) and couldn't tell what
they actually cared about. Shipped a view mode that shows the everyday set by default.

**Owner decisions (settled at ask time):** naming **Essentials / Everything** (not Simple/Advanced —
"Advanced" reads as *the good stuff is hidden from you*); the Essentials set below; **UI only — the
AI is untouched** (same prompt, same tool catalogue: a view toggle must not silently rewrite the
user's model prefs; the layman prompt is its own separate Settings control).

- **The feature registry** — `frontend/src/config/features.js`, the load-bearing piece, done first.
  One declarative list (`{key, path, Icon, tier, group, navOnly, gradient}`) that the NavDrawer, the
  Dashboard tiles and the mode filter all render from. They each used to keep their own hard-coded
  copy and **had already drifted** (the drawer and dashboard disagreed about what existed).
  DashboardPage 367 → 121 lines as a result. Add a route here once; it appears everywhere.
- **The Essentials set (11)**: Dashboard, Birth Chart, Ask AI Astrologer, Today (daily digest),
  Compatibility, Dhasa, Transits, Remedies, Life Report, AI History, Settings. Everything else is
  `tier: "advanced"`.
- **The mode**: `uiMode: "simple" | "advanced"` in `SettingsContext` (localStorage `ui_mode`, in
  `SYNCED_KEYS` → follows the user across devices). Internal values stay simple/advanced; only the
  **labels** are Essentials/Everything.
- **Grandfathering** (`config/uiMode.js`, kept out of SettingsContext so it is unit-testable —
  SettingsContext pulls in axios, which CRA's jest can't transform): new user → Essentials; a
  browser with prior settings → Everything; and on login, an **account with server prefs but no
  `ui_mode`** is promoted to Everything and written back — that covers an existing user on a fresh
  browser, where localStorage is empty and the local heuristic would wrongly say "new".
- **Not gated.** Advanced pages still render on a direct URL (bookmark / shared link / AI history /
  AI suggestion); they show `<AdvancedNotice>` + a one-click "Switch to Everything". Mounted once in
  `PageHeader`, which every feature page already uses. `isFeatureVisible` treats **unregistered**
  routes (login, profile-selection, /share/:token) as visible — otherwise the login page would get
  an "advanced feature" banner.
- **In-page simplification**: `<AdvancedOnly>` collapses depth behind one disclosure in Essentials
  and renders children **plainly** in Everything (zero visual change from before). Applied to Birth
  Chart's divisional/varga charts + Graha Drishti.
- **Toggle** in the NavDrawer (top), the Dashboard footer, and Settings → General — deliberately
  *not* Settings-only, or someone in Essentials never discovers there's more.
- i18n `uiMode.*` + `common.dismiss` + `birthChart.aspectsAdvanced` in en/hi/sa. **en `/advanced`
  relabelled "Chart Deep-Dive"** — with the MODE owning the word "advanced", a page called
  "Advanced Details" meant two different things on screen. (hi/sa already said "detailed
  information"; no collision.)
- Backend: **`ui_mode` added to `user_settings.PREFERENCE_KEYS`** — that tuple is a whitelist, and a
  key missing from it is dropped *silently*.
- Tests: `config/features.test.js` + `config/uiMode.test.js` (41 frontend tests pass; 234 backend).

### Two real bugs this surfaced (both pre-existing traps worth remembering)

1. **`resolveUiMode` must WRITE ITS ANSWER BACK, not re-derive it.** The prior-use evidence is keys
   that *ordinary use goes on to create* — `AskAstrologerPage` writes `ai_model`, and Ask AI is
   itself an Essentials feature. Re-deriving each load silently promoted a brand-new user to
   Everything as soon as they used the app. Decide once, record it; only an explicit choice moves
   it afterwards. Caught by verifying in the browser (`ui_mode` was still `null` after a session);
   regression test added.
2. **`SettingsContext` was calling `authService.putPreferences` / `.getPreferences`, but both live
   on `astrologyService`** — so the whole cross-device preference sync had **never worked**. It
   failed inside a `.catch()` chain and a `setTimeout`, so nothing ever surfaced; the ui_mode push
   tripped over it. Fixed; server round-trip verified (`GET /api/user/preferences` now returns the
   pushed values). The AI model choice syncing across devices — a §12 promise — works for the first
   time.

**Verified live** (Playwright, owner's chart): fresh account → 9 tiles / 11 drawer links in
Essentials vs 37 / 39 in Everything; `/kp` deep-linked in Essentials renders fully with the banner;
the banner CTA and both toggles switch modes; Birth Chart shows exactly 2 disclosures which expand
to the real content; **no uncaught page errors**.

### Follow-up pass — in-page depth across the Essentials pages (owner ask, same day) — ✅ DONE

**Rule established: `<AdvancedOnly>` is for depth on ESSENTIALS-tier pages only.** An advanced-tier
page reached in Essentials already shows `<AdvancedNotice>`; collapsing its body behind a disclosure
too would be doubly annoying. So the Chart Deep-Dive page (`/advanced`) is deliberately untouched.

- **Dhasa** — keeps the current period + the Vimsottari tree; the other 14 dasha systems and the
  three-wheel Sudarshana Chakra collapse into one disclosure.
- **Transits** — the Ashtakavarga bindu column ("AV Support") is hidden in Essentials. It's a table
  *column*, so it takes a `settings.uiMode` conditional, not a wrapper (the `<th>`, the `<td>` and
  the support footnote all key off one `showBindus`).
- **Remedies** — the gemstone/mantra/charity advice stays; the dignity + strength-ratio table (the
  working behind it) collapses.
- **Ask** — answer mode, the per-section seed/tool/off context toggles and the vargas "Charts to
  Consult" picker collapse. **Trap:** `.ask-grid` is a CSS grid, so an `<AdvancedOnly>` *inside* it
  would collapse three cards into one cell — the knobs needed their own second `.ask-grid` under the
  wrapper.
- **Deliberately not touched:** Compatibility (already tab-gated — a tab bar *is* progressive
  disclosure, and Ashtakoot defaults first), Daily Digest (already digest-shaped), Life Report,
  History.

**Ask page: the AI-model tile was spending a whole grid cell on one line of text** (owner ask). Now a
small chip — model name + "View data sent" + "Change in Settings" — **right-aligned directly on top
of the chat area**, in both modes, with the examples getting the tile space back. (First attempt put
it in `PageHeader`'s `right` slot; owner rejected the location — it belongs with the transcript it
describes, not in the page chrome.) Deliberately understated at ~24px tall and 0.69rem: it's a status
readout, not a control the eye should land on. Removed the four CSS rule sets it orphaned
(`.ask-model-summary`, `.ask-model-summary__name`, `.ask-viewdata-btn`, `.ask-link-btn`). Under 700px
"View data sent" falls back to its icon while "Change in Settings" keeps its text — it has no icon,
so hiding its label would leave an empty button.

**Verified live** in both modes: Essentials → exactly 1 disclosure each on Dhasa/Remedies/Ask, no AV
column, model chip in the header; Everything → 0 disclosures, AV Support column + 9 bindu chips back,
content plain. No uncaught page errors. (**Test trap:** poking `localStorage.ui_mode` does NOT switch
the mode — the login sync correctly reasserts the server's value over it. Drive the real toggle.)

## 37. Dark mode / light mode toggle (owner ask 2026-07-16)

Owner ask: let the user switch between **light and dark**. Today `App.css` hard-codes a light
saffron/cream palette in `:root` and 24 stylesheets reference those tokens — plus a long tail of
**hard-coded hex/rgba literals** (charts, badges, chips) that would stay light-on-light in a dark
theme. The work is mostly *auditing the literals*, not writing a dark palette.

- [x] ✅ **Token audit — DONE 2026-07-16.** 625 literals / 251 distinct across 25 stylesheets →
      **~55 semantic tokens** in `App.css :root`. Every CSS colour literal in the app now lives in
      that one block; `src/styles/tokens.test.js` fails the build if one reappears (it also
      asserts no token is referenced-but-undefined). Owner decision: **cluster** near-duplicates
      rather than preserve every literal — measured drift is ≤ 0.04 luminance, largest being
      `#2b2113→#3a2e22` (two near-black browns) and `#999→#8b8fa8` (grey → the indigo-tinted
      muted grey). Light is *imperceptibly* different, not byte-for-byte.

      What the audit turned up, which matters for the palette step:
      - **Clustering was already the author's intent.** `var(--border-color, …)` was written with
        6 different fallback literals, `--card-bg` with 2 — the codebase already treated those
        families as one token.
      - **10 tokens were referenced but never defined** (`--border`, `--card-bg`, `--cream`,
        `--cream-dark`, `--text`, `--ink-light`, `--border-color`, `--indigo`, `--radius-pill`,
        `--gold`), silently rendering their fallback literal — i.e. **invisible to theming**.
        Now defined. (`--lvl-accent` / `--avatar` are legitimately set from JS — see DhasaPage.)
      - **`--indigo` was overloaded**: violet `#5e60ce` in the chakra rules but `#2D3561`
        (= `--text-primary`) on `.now-widget__head`. Split; alias retired for `--indigo-accent`.
      - **Tints keep exact alpha** via channel triples: `rgba(var(--accent-rgb), 0.08)`. The
        saffron tint alone spanned 10 alphas — clustering those would have flattened real depth.
        Dark mode reassigns the *triple*, so every tint follows for free.
      - ⚠️ **Off-brand leftover**: `#667eea → #764ba2` (a bootstrap-ish violet gradient) in
        `Forms.css` + `LocationSearch.css`, tokenised as-is to `--info`/`--info-dark`. It is not
        part of the saffron identity — decide whether to retire it during the palette step.
      - 🗑️ **Two dead duplicate stylesheets deleted** (2026-07-16): `Dashboard.css` (repo root)
        and `web/frontend/Dashboard.css` — leftovers from `b0eb113`, whose extracted CSS landed at
        the wrong path. Nothing imported either (all 39 imports resolve to `src/styles/`), all 48
        of their selectors were duplicated live, and they sat outside `src/` so the token audit
        never reached them. The CSS bundle was byte-identical after removal, hash included.
- [x] ✅ **Dark palette — DONE 2026-07-16.** Night-sky indigo ground (`#12162b`) with the saffron/
      marigold/gold accents, not a grey theme. Every dark token measured AA for body text against
      both `--bg-primary` and `--surface-raised` (lowest: `--text-muted` 4.80 on raised).
      **The spec's premise here was wrong and is corrected in the CSS:** "the light `--saffron-dark`
      will fail contrast" measures *false* — it is 5.8:1 on the dark ground, and plain `--saffron`
      8.4:1, both already AA. Saffron is lifted `#ff9933`→`#ffa64d` for **tone** (the dark ramp
      reads muddy on indigo), not contrast. Don't "restore" it citing contrast.
- [x] ✅ **The setting — DONE 2026-07-16.** `theme: light|dark|system` in `SettingsContext`
      (`SYNCED_KEYS` + `PREFERENCE_KEYS` server-side), default **system**, pre-paint stamp in
      `index.html` that resolves *system* (not the stored literal), `matchMedia` listener for an OS
      flip with the tab open. Toggle in `PageHeader` **and `DashboardPage`** (the Dashboard rolls
      its own `nav-right` and does not use PageHeader — easy to miss) + Settings → General.
      **Fixed a real race while verifying:** the 600ms debounced server push meant a toggle
      followed by a reload inside that window left the server holding the OLD value, and the login
      sync then reasserted it over the correct local one — the click silently reverted. Discrete
      toggles (`theme`, `uiMode`) now push immediately (`IMMEDIATE_KEYS`).
- [x] ✅ **The awkward surfaces — DONE 2026-07-16.** The audit had TWO blind spots, both of which
      left light slabs sitting in the dark theme; each is now covered by a guard test:
      - **CSS colour keywords.** `background: white` ×66 and `color: white` ×47 sailed through the
        hex/rgba audit. This is what kept the Dashboard cards, tiles and chips white.
      - **JS: SVG paint attributes + inline styles.** `fill="white"` on the Kundali rect, the
        VedicClock SVG's whole palette, and `SarvatobhadraPage`'s `CELL_BG` chakra rings — none of
        it is CSS, so no stylesheet audit could ever have seen it.
      - `--cosmic-indigo` **is re-tinted in dark** (`#9a9bef`), unlike the other brand hues: it is
        not used as a hue but as the app's dark *ink* (chart strokes, rasi labels, `--lvl-accent`
        from JS). Re-tinting the token fixed every call site at once, JS included, with zero light
        drift. `--surface-inverse` is overridden separately since a surface must go the other way.
      - `--forest-green` was one more never-defined token living on a fallback; now `--success`.
      - **Print/PDF stays light** via a trick worth keeping: the dark block is wrapped in
        `@media screen`, so print simply never sees it and the light `:root` wins unopposed — no
        duplicated palette to rot. `exportChart.js` additionally forces light *during capture*
        (`withLightTheme` / html2canvas `onclone`), because it inlines **computed** styles: a chart
        captured in dark would otherwise export as dark glyphs onto its white canvas.
      **Verified live** (playwright, real toggle): Dashboard/BirthChart/Settings/Ask/Chakras/Dhasa
      all dark, no page errors; print emulation under `data-theme="dark"` resolves `--surface:#fff`
      and body white; mobile 390px collapses the toggle to an icon with no overflow.
- [x] ✅ Verify every page in both themes, prod build, mobile — done for the pages above.
      **Owner swept the remainder manually on 2026-07-19 and reported dark mode correct
      everywhere** — the ~30 remaining feature pages, the Kota/Kaala/Tripataki canvases and
      Life Report included. The "covered ≠ looked at" gap is now closed by eye, not just by
      the token guard.
      (**South Indian chart** cleared in dark on 2026-07-17 under §38 — grid, sign labels,
      centre caption and the aspect overlay all read correctly on the night ground.)

### Owner decision (2026-07-16)

**Three-way: Light / Dark / System, defaulting to System.** So `prefers-color-scheme` is the
first-run behaviour (a user whose machine is already dark never sees the light theme), with a
manual override that sticks. The pre-paint `data-theme` stamp in `index.html` must resolve
*System* too, not just the stored literal — and it must react to the OS flipping while the tab is
open (`matchMedia("(prefers-color-scheme: dark)")` listener), which is the bit that's easy to miss.

## 38. Chart houses label the RASI + the chart's name stops eating the middle (owner feedback 2026-07-17) — ✅ SHIPPED

Owner relayed two pieces of feedback on the North Indian chart:

1. **"The house number 1, 2 … people confuse with Aries, Taurus."** They were right and we were
   wrong. By convention the numeral inside a North Indian house **is the rasi number**
   (1 = Aries … 12 = Pisces) — the house is never numbered, because the geometry fixes it (top
   diamond = 1st house, always). We printed the *house* number in the sign's place and then
   repeated the sign as an abbreviation beside it. JHora, AstroSage and every printed kundali
   number the rasi.
2. **"`Rasi Chart D1 - Natal Indian` is ugly and eats important space."** The title was drawn
   **twice** — once as the card heading and again across the diagram's centre, which is where the
   inner diamond's four houses meet and where the graha-drishti lines converge.

### Shipped

- **The numeral is the sign.** `getSignForVisualHouse()` already computed it; the label just
  stopped rendering `house.num`. Numbers and glyphs are **language-neutral**, which spares the
  in-progress §P3 i18n work from inventing rasi abbreviations that don't exist in hi/sa.
- **Setting: Sign labels** — `config/signLabel.js` (pure module, jest-testable, kept out of
  SettingsContext for the axios reason §36 documents) + `settings.signLabel`, localStorage
  `sign_label`. Four values: **Number / Glyph / Number + glyph / Abbreviation**, default
  `number_glyph`. **One setting with four values, not three toggles** — toggles allow "none", i.e.
  a chart of unlabelled houses; `signLabelParts()` falls back to the default on junk. Both charts
  read it via `useSettings()` directly — do **not** prop-drill it through the ~17 pages the way
  `chartStyle` is. Not in `SYNCED_KEYS` (consistent with `chartStyle`). Hovering a house names the
  sign in full in every mode, so a bare `1` or `♈` is always resolvable.
- **Glyphs coloured by tattva** — fire vermillion, earth emerald, air gold, water indigo, cycling
  from Aries every 4 signs (so trines share a colour). Owner liked the colour of the *emoji*
  rendering; this is the reproducible version of that — emoji badge art is per-platform font
  (Noto vs Apple vs Segoe), so no two users would see the same chart. `rasiTattvaColor()` returns
  `rgb(var(--tattva-*-rgb))`, never a literal.
- **Captions travel with the export.** North: a `<text>` in a `CAPTION_STRIP` band added to the
  viewBox *below* the square — the bottom-right **interior** is a thin wedge shared by houses 8/9
  and would collide once they fill. South: back in the grid's **inner 2x2** (owner: "for south keep
  it in the center") — that space is purpose-built and nothing else can use it. Card heading now
  carries the subtitle as a `.chart-card-sub` chip. North's centre is deliberately empty.

### Traps worth keeping

- **U+2648..U+2653 default to EMOJI presentation.** Bare zodiac glyphs render as colour badges
  wherever an emoji font exists — verified, Chromium/Linux picks Noto Color Emoji and the chart came
  out as little coloured circles. `RASI_GLYPHS` appends **U+FE0E** to force the text form.
  `signLabel.test.js` pins the selector because it is **invisible** — a reformat could drop it and
  nothing else would notice. (SVG glyph *paths* were planned as the robust fix and proved
  unnecessary: VS15 works and exports were verified carrying real glyphs.)
- **`--tattva-*-rgb` alias existing brand triples** rather than defining new hues, which is exactly
  what lets them need **no dark override** — each triple they point at already has one, so the
  elements follow the theme for free (water flips navy → periwinkle on the night ground).
  `tokens.test.js` demanded a dark value for every themed token and failed on them; it now knows the
  general rule that **`--x: var(--y)` inherits its target's dark value** — by *value*, not by name,
  so a literal that later replaces an alias is caught again.
- **The South caption needs `z-index: 3` + a plate behind the text.** `.si-aspect-overlay` is
  `z-index: 2` — declared in `Aspects.css`, not the chart's own stylesheet, which is why a first
  attempt at `z-index: 1` silently lost — and it converges on that exact point. The drishti lines
  ran through the old centre label too, so this is a fix, not a new avoidance.
- **`.settings-row` is a two-child flex** (label | control). A `.settings-hint` *inside* it lands
  **beside** the control and squeezes it (owner caught this: the segment clipped mid-word). Hints go
  as a **sibling after** the row — as every other hint on the page already does.
- **Export bug found and fixed en route**: `elementToPngBlob()` searched a container for a
  descendant `<svg>`, and the South grid nests the aspect-line overlay `<svg>` — so exporting a
  South chart **with aspects shown** produced bare lines on white paper, no chart. Only an element
  that **is** an `<svg>` takes the serializer path now.
- **Screenshot-testing**: `theme` and `uiMode` are in `SYNCED_KEYS`, so writing localStorage is
  futile once logged in — the login sync pulls the server copy and reasserts it; click the control.
  `chartStyle`/`sign_label` are not synced, so localStorage works for those. `showAspects` persists,
  so clicking its toggle is **not idempotent across runs** — set the key, don't click.

**Verified live** (playwright, owner's chart 1976-06-04 Aligarh): Ascendant 25.1° Taurus sits in
house 1 labelled `2 ♉`; all four label modes; North + South in **light and dark**; PNG exports from
both styles with aspects on, carrying glyphs + caption and pinned light. 71 frontend tests, prod
build clean.

## 39. Sign-in resumes your profile instead of always asking (owner ask 2026-07-17) — ✅ SHIPPED

Part 1 of two pieces of owner feedback (§40 is the other: birth-timezone vs. where-you-live-now).

> "When the person logs in it should just load the last profile or the default profile and just
> goes in, or at least gives the user the option to select in settings?"

Right, and it was nearly free: `selectProfile` **already** cached the profile in localStorage and
restored it on mount. The picker wasn't holding state that didn't exist — `LoginPage` just
unconditionally `navigate("/profile-selection")`-ed over it. Most people read one chart, their own,
and the picker was a click between them and it on every single login.

### Shipped

- **`config/startupProfile.js`** — the resolution rule, as a pure function: last-used → default →
  the only profile there is → the picker. Same reasoning as `uiMode.js`/`signLabel.js` for living
  outside `SettingsContext` (which pulls in axios, and with it a module graph jest can't
  transform), so the one rule that can actually strand someone is directly unit-testable.
  **18 tests.**
- **`ProfileContext.resumeProfile()`** — the single entry point: loads profiles, resolves, selects,
  and returns the path to navigate to. Every arrival route goes through it — `LoginPage`,
  `ResetPasswordPage` (the reset signs you straight in), `GoogleSignInButton`, and the new
  `StartupRedirect` at `/`.
- **`StartupRedirect` at `/`** — the root used to hard-`Navigate` to the picker, so *reopening the
  app with a live session* still landed there. Which is the common case: the PWA icon and a
  bookmarked root both hit `/`. Resuming only on login would have fixed the rarer half.
- **Settings → General → "On sign-in"**: *Open my last profile* (default) / *Always ask*. In
  `SYNCED_KEYS`, so the choice follows the user across devices, and in `IMMEDIATE_KEYS` because
  it's a one-click toggle — the 600 ms debounce exists to coalesce typing, and for a toggle it only
  opens the race §37 documents (reload inside the window → login sync reasserts the OLD value →
  the click silently reverts). Whitelisted as `startup_profile` in `user_settings.PREFERENCE_KEYS`,
  which drops unknown keys **silently**.

### Traps

- **The cached profile is a stale snapshot, and must never be resumed into directly.** It can have
  been renamed, edited, or deleted from another device. `resolveStartupProfile` therefore uses the
  cached `_id` only to *look up a fresh record* in the list just fetched from the server, and
  returns an element of **that** list. A deleted profile falls through to the default, then to the
  picker — resuming into a dashboard for a chart the server no longer has is the failure mode this
  exists to prevent.
- **The mode is read from localStorage, not `SettingsContext`.** On login the context is still
  pulling the server copy of the preferences; reading it there would race that fetch and could show
  the picker to a user who chose *resume*. Same shape as `resolveUiMode()` being callable
  standalone.
- **A lone profile opens rather than showing a one-card picker.** Not in the stated precedence, but
  with exactly one saved profile the picker can only be a click on the one card — which is the
  friction the setting exists to remove.
- **`RegisterPage` deliberately still hard-codes the picker.** A new account has no profiles, so
  the picker *is* the destination (it's where the first profile gets created); routing it through
  `resumeProfile` would only buy a wasted fetch to reach the same screen.
- The ~40 `navigate("/profile-selection")` calls on feature pages are **"no profile selected"
  guards**, not arrival routes. They stay.

**Verified**: 90 frontend tests (18 new), eslint clean on every touched file, prod build clean.

## 40. Where you were born vs. where you live now (owner ask 2026-07-17) — ✅ SHIPPED

Part 2 of the owner's two-part feedback (§39 was the first).

> "Person born in India and now living in the US — the timings are off. Notifications and many
> other things are being sent from the Indian timezone but it should be local. Can we store the
> last place where the person logged in as a reference and show info as per that location?"

Confirmed in the code before touching anything. `scheduler.py` took its clock from
`resolve_profiles(...)[0].birth_details.timezone` — the **birth** offset. So a 7am digest for a
US resident fired at 7am **IST**, i.e. 8:30pm the previous evening for them. Reproduced live
against the running DB with the owner's chart:

    no location set    -> 2026-07-17 10:18  (Aligarh)
    location = Chicago -> 2026-07-16 23:48  (Chicago)

Note the **date** differs, not just the hour — so the scheduled digest was about the wrong *day*,
which is the "many other things" half of the report.

### The distinction the whole section rests on

- **Birth details are a constant of the chart.** One instant, one place; the offset in force then
  is true forever. They are **never touched** by any of this. The chart does not move when the
  person does.
- **Current location is a property of the reader**, not of any chart — so it lives on the
  **account**, not per-profile, and there is exactly one.

### Shipped

- **`timezones.py`** — zone lookup (`timezonefinder`, offline) + DST-aware offset/`local_now`
  (`zoneinfo`). **24 tests.**
- **A current location stores an IANA zone name, NEVER an offset.** An offset cannot express a
  DST zone: whichever number you store, you are wrong for half the year. India has no DST, which
  is precisely why a codebase grown on IST never had to learn this. The offset is derived from the
  zone *for the moment it's needed*; `utc_offset` is served alongside the zone so callers needing
  a number (the engine takes hours-as-float) don't each re-derive it and each get it wrong.
- **`user_settings.{get,set,clear}_current_location`** + `GET/PUT/DELETE /api/user/location`
  (3 new routes, snapshot regenerated — the inventory guard caught them, as designed). Structured,
  so deliberately **not** a `preferences` string.
- **The fix**: `scheduler._user_local_now()` paces off the user's zone; `digest.observer_clock()`
  feeds the scheduled digest its `date` (+ `current_time`/`current_tz` for daily) so it's about
  the reader's today.
- **Frontend**: `LocationContext` (server-stored, so `LocationProvider` wraps the app),
  Settings → **Location** tab, and `LocationPrompt` — a detect-**and-confirm** banner on the
  Dashboard. `config/currentLocation.js` holds the rule, **16 tests**.

### Traps

- **The in-app pages were already right; only the scheduled path was broken.** `TransitPage` and
  `DailyDigestPage` already send the browser's own DST-aware offset and date. The scheduler has no
  browser — that asymmetry *is* the bug, and it's why the fix is server-side. Don't "fix" the
  pages.
- **Detection suggests; it never sets.** Silently adopting the browser's zone would let a week in
  London rewrite someone's panchanga and move their digest with no visible cause. Travel is
  ordinary; emigrating is not.
- **The banner links to Settings rather than resolving the location itself.** The browser knows a
  *zone* but not *where* — and a stored location needs real coordinates for the astrology to mean
  anything. Synthesising a representative point for a zone would be a fabrication that later reads
  as fact. Only the user can name their city.
- **For an unset user the prompt compares OFFSETS, not zones** — forced, because a birth profile
  has no zone name, only a number. Coarse (it can't tell Chicago from Mexico City, and it goes
  quiet for half a DST year), but it only decides whether to *ask*, and its answer is never stored.
- **`useLocation` was renamed `useCurrentLocation`** — react-router exports a `useLocation`, and in
  a router-heavy app the collision is a live footgun.
- **`btn-primary`/`btn-secondary` don't exist in this codebase.** Both were invented and rendered
  unstyled until the screenshot showed it; the real class is **`.control-btn`** (`Shared.css`, so
  it's legitimately available outside Settings) with `--ghost`/`--danger` variants in `Settings.css`.
- **`timezonefinder` covers open water** with the nautical `Etc/GMT±N` zones rather than returning
  None, so even a mis-dropped map pin yields a usable zone. (A test asserting None caught this —
  the assumption was wrong, not the code. `Etc/GMT` is sign-inverted: `GMT+2` is UTC-2.)
- **`.settings-row` is a two-child flex**, so a long geocoded place name ("Chicago, South Chicago
  Township, Cook County, Illinois, United States") wraps the **label** unless the value gets
  `min-width: 0`. Same family as the §38 hint-inside-the-row trap.
- **Settings tabs are now derived from one `TAB_ICONS` list** rather than a hand-written array, so
  `?tab=` validation and the tab bar can't drift. Every label was already `settings.tabs.<key>`,
  which is what made the derivation possible.

### Known gap (deliberate, not done)

**Panchanga is still computed at the BIRTH place**, in both the scheduled digest and the in-app
Daily Digest page — `get_daily_digest` hands one `place/lat/lon/tz` to both the natal calc and
`get_panchanga`, so there is no observer place to pass. Sunrise in Aligarh and Chicago differ by
hours, so a US resident's tithi/vaara labels are cast on an Indian sunrise. Fixing it means an
`observer_*` parameter through the digest computes (all three cadences) and the endpoints. Called
out rather than half-done: §40 makes the digest arrive at the right hour, about the right day, but
its panchanga is still the birth place's.

**Verified live** (playwright, owner's chart, browser zones faked to Chicago/London/Kolkata):
scheduler pacing + the date shift above against the real DB; the `Etc/GMT` and DST offsets
(`America/Chicago` → **-5.0** in July, i.e. CDT, where a stored offset would have said -6);
`PUT/GET/DELETE /api/user/location` incl. a junk zone falling back to coordinate derivation; the
real Nominatim search saving `America/Chicago · UTC-5`; the unset/moved/silent prompt cases; a
dismissal surviving reload; and both light and dark. 106 frontend + 261 backend tests, lint and
prod build clean.

## 41. The location banner sets the location (owner feedback 2026-07-17) — ✅ SHIPPED

Owner, on §40 the same day:

> "It does identify my timezone, but when I hit set my location it just takes me to the settings
> page and expects me to type. Should it already set it also? Also it says set my location or
> ignore, for now?"

Both fair, and the first one was **§40 being too cautious**. §40 reasoned: the browser reports a
*zone*, not a *place*, and a stored location needs real coordinates — so rather than invent them it
sent the user to Settings to type. But IANA names every zone after a representative city, so
`America/Chicago` → geocode "Chicago" is a **real lookup**, not a fabrication. Detecting the zone
and then asking the user to type its name back is silly.

### Shipped

- **`POST /api/user/location/from-zone`** — geocodes the zone's representative city and
  **verifies** it: derives the zone back from the geocoded coordinates and refuses unless it matches
  what the browser reported. Without that check a geocoder returning the wrong "Chicago" would be
  stored silently as fact. Every failure is a 4xx the caller falls back from by asking; never a
  silent wrong answer.
- **`timezones.representative_place`** ("America/Argentina/Buenos_Aires" → "Buenos Aires"), with
  `config/currentLocation.js`'s `zoneCity` mirroring it **for the button label only** — the server's
  copy is the one that decides what's stored, and it's the one that verifies.
- **The banner now reads "I'm in Chicago" / "Ignore for now"** — two plain choices. The dismiss was
  an unlabelled ✕ whose only clue was a tooltip; the owner asked for the words. One click, in
  place, no page hop, then a green confirmation (the banner just vanishing is too quiet to read as
  "saved"). A failure to confirm still falls back to Settings.

### Traps

- **The zone's city is not the user's city.** It's the city that *defines* the zone — someone in
  Milwaukee is `America/Chicago`. So the timezone is **exact** (which is what "now" runs on, and the
  entire reported bug) and the coordinates are **metro-accurate**. Owner accepted that trade
  explicitly: panchanga is cast at the birth place anyway today (the §40 gap), so metro coordinates
  cost nothing until that's fixed. Do not present this as a *detected position*.
- **`Etc/GMT±N` names no city** and its POSIX-inverted naming would mislead anyway, so
  `representative_place` returns None for it and the endpoint 422s rather than guessing. Same for
  bare regions and the `SystemV`/`US` legacy aliases.
- **The confirmation shows `zoneCity`, not the stored place.** Nominatim returns the full postal
  address ("Chicago, South Chicago Township, Cook County, Illinois, United States") — a mouthful to
  confirm back at someone. Settings shows the full thing.
- **`.control-btn--ghost` moved `Settings.css` → `Shared.css`**, next to the `.control-btn` base it
  varies. The banner is on the *Dashboard*; it only worked from Settings.css because CRA bundles all
  CSS globally, which is luck, not design.

**Verified live** (playwright): one click from the Dashboard sets it with **no navigation**, the
confirmation renders, and it survives a reload; `Etc/GMT+2` → 422 "names no city", `Mars/Olympus`
→ 400; light and dark. 111 frontend + 272 backend tests, lint and prod build clean.

## 42. Two stylesheets fighting over one input (owner feedback 2026-07-17) — ✅ SHIPPED

Owner, with screenshots of the login field and the Settings language dropdown:

> "can you see why the input text field is weird and dropdowns are larger"

Two unrelated causes, both cosmetic, both from the app having grown **two form systems** that never
got reconciled: the compact `.form-group input/select` in `Forms.css` (10px/12px padding, 14px,
1px border) and the roomier `.form-select` / `.control-input` / `.control-btn` in `Shared.css`
(2px sandalwood border, `--radius-md`).

### The box-in-a-box

The login markup is `.form-group > .input-wrapper > input`: the **wrapper** draws the border and the
input is meant to sit bare inside it. But `.form-group input` is a *descendant* selector, so it
matched the wrapped input too — and at **exactly the same specificity** as `.input-wrapper input`
(0,1,1: one class, one element). A tie, so the winner was whichever file CRA happened to bundle
later. `Forms.css` won, the input painted its own 6px-radius border and background *inside* the
wrapper's, and the extra 12px of horizontal padding pushed it past the wrapper's right edge.

Fixed in `Auth.css` by adding `.form-group .input-wrapper input` (0,2,1) alongside the original
selector, plus a `:focus` reset — `.form-group input:focus` was also outranking `.input-wrapper
input`, so focusing drew a second ring inside the wrapper's.

### The oversized dropdown

`.form-select` used `padding: var(--space-md)` (16px on all four sides) and `font-size: 1rem`, while
its own siblings in `Shared.css` — `.control-input`, `.control-btn` — already used `var(--space-sm)
var(--space-md)` and `0.9375rem`. It was the odd one out **within its own system**, not just against
`Forms.css`, so it was aligned to the siblings it shares rows with rather than restyled to a new
scale. 41px tall now, in line with the segmented toggles beside it in Settings → General.

### Traps

- **Specificity ties are decided by bundle order, and bundle order is not a design.** This is the
  same hazard §41 noted from the other side ("CRA bundles all CSS globally, which is luck, not
  design"). A rule that *looks* like it wins locally can lose to a file it has never heard of. When
  a component styles its own children, it needs specificity that survives being bundled next to
  anything — not a coin flip.
- **`.form-group input` reaches further than it reads.** It's a descendant selector, so it claims
  every input anywhere under a `.form-group`, including ones a component deliberately wrapped. Any
  new wrapped control under a `.form-group` will hit this.
- **`Forms.css` duplicates its own `.form-group select` block** (lines ~74 and ~334, near-identical).
  Left alone here — noting it because the second copy silently wins and editing the first has no
  effect.

**Verified live** (playwright, dark theme, the owner's screenshots reproduced): the login input
computes to `borderWidth: 0px`, transparent background, no box-shadow, focused *and* unfocused;
`.form-select` computes to `8px 16px` / `15px` / 41px tall. 111 frontend tests pass.

## 42. The banner names your TIMEZONE, not a city (owner feedback 2026-07-17) — ✅ SHIPPED

Owner, on §41's "I'm in Chicago" button, same day:

> "It should just say which timezone I am in and not the city, as the user would be confused."

Right, and sharper than it first looks. **"I'm in Chicago" claims a city the user may not be in.**
The zone's representative city *defines* the zone — someone in Milwaukee is also America/Chicago —
so §41's own documented caveat ("the zone's city is not the user's city") had leaked into the copy
and was being asserted back at the user as fact. It stated the one thing the flow doesn't know. The
timezone is the part it knows **exactly**, and the part everything about "now" actually runs on.

### Shipped

- **`zoneDisplayName` / `zoneLabel`** (`config/currentLocation.js`, 12 tests) — "America/Chicago" →
  **"Central Time (UTC−5)"**. The raw IANA name is no better than the city for this: it *is* a city
  name, and a developer-facing identifier. `Intl` `timeZoneName: "longGeneric"` gives the name
  people recognise, and unlike `"long"` it's **stable across DST** ("Central Time", not Central
  Daylight for half the year and Central Standard for the other). Intl localises it, so hi/sa get it
  with **no translation table of ours** (verified: `sa` → "उत्तर अमेरिका: मध्य समयः").
  `America/Indiana/Indianapolis` → **"Eastern Time"**, which is the right answer and one the city
  name could never have given.
- **Copy**: "You seem to be on Central Time (UTC−5), not your birth timezone. Use it for “today” and
  your digests?" → **Use this timezone** / **Ignore for now**. Confirmation: "Your times now follow
  Central Time (UTC−5)."
- **`source: "zone" | "place"` on the stored location**, and Settings tells the truth with it: the
  **timezone leads** (it's what the user chose), the place is secondary and reads **"near Chicago
  (approximate)"** when it came from a zone, plain when they searched it. Without this the banner
  would carefully avoid naming a city and then Settings would assert "your location is Chicago,
  South Chicago Township, Cook County, Illinois, United States" one screen over — the same confusion,
  relocated.
- The zone path now stores the **plain city** ("Chicago") rather than the geocoder's full postal
  address: street-level precision is a lie about a metro-level guess, and it only ever renders
  inside "near X (approximate)".

### Traps

- **Don't reach for the IANA name when avoiding the city.** `America/Chicago` fails for exactly the
  reason "Chicago" fails.
- **`longGeneric`, not `long`.** `long` flips with DST and makes the banner look like it changed its
  mind twice a year. A test pins that the label contains neither "Daylight" nor "Standard".
- **`Etc/GMT±N` has no friendly name** — Intl returns "GMT-02:00", which is fine, and
  `representative_place` still refuses it server-side, so it can't be set anyway.
- The offset uses a real **minus sign (U+2212)**, not a hyphen — pinned by a test, because a hyphen
  beside a digit reads as a dash in most UI fonts.
- `zoneCity` (frontend) is **gone** — replaced by `zoneDisplayName`. The server's
  `representative_place` still exists and still does the real work; it's the geocoding input, never
  a label.

**Verified live** (playwright, browser faked to America/Chicago): banner and confirmation name only
the timezone; Settings shows "Central Time (UTC−5)" + "near Chicago (approximate)"; then searching
**Milwaukee** — the exact case the wording exists for — yields the same Central Time with an exact,
unmarked place. 116 frontend + 272 backend tests, lint and prod build clean.

## §44 Admin console — deployer-only cross-account view + moderation (SHIPPED 2026-07-18)

**Ask:** the deployer wanted a page to see all data across every account. The
original idea was "a vague URL + a shared secret token only I hold." Rejected as
security-by-obscurity (leaks via logs/history/Referer, not tied to a person, no
audit trail). Built a real, auditable admin surface instead.

### Identity — env allowlist is the source of truth
- `ADMIN_USERNAMES` (`.env`, comma-separated; matches a user by **username OR
  email**, case-insensitive) is authoritative. `reconcile_admins()` runs at
  startup (main.py lifespan) and mirrors it onto a new `users.is_admin` flag —
  granting listed accounts, **revoking** de-listed ones. So an operator grants
  admin by editing the deploy secret and redeploying, **never** by touching
  Mongo (which is pod-internal). This directly answered the deployer's question
  "how do I flip a DB flag when the DB is only reachable inside the pod?".
- `get_admin_user` (deps.py) requires a normal session (real login/JWT) **and**
  admin identity. Non-admins get **404, not 403**, so a logged-in probe can't
  confirm the console exists. `is_admin_user()` checks the env list live (works
  before the next reconcile) then the DB flag.
- The admin logs in with their **own** password — no shared token anywhere.

### Data scope — metadata always, content is "break glass"
- Always available: user list + per-user counts, deployment aggregates
  (total/new-7d/30d/suspended/admins/google), stored-record totals.
- Drilling into a user's **actual private content** (readings/chats/journal/
  birth data) is gated behind `ADMIN_CONTENT_ACCESS` (default **false**;
  `require_content_access` → 403). Flip it + redeploy only when something is
  genuinely wrong; every content view is **audit-logged** (`admin_audit`).

### Moderation (Read + moderate, per owner)
- Suspend/unsuspend (blocks login + refresh via `assert_not_suspended` on the
  login/google/refresh routes — takes effect within one access-token lifetime).
- Cascade delete: `admin.py`'s `USER_COLLECTIONS` map (collection → user-key
  field; most `user_id`, but api_tokens/refresh_tokens/password_reset_tokens use
  `username`) drives both the counts and a full delete across all 13 per-user
  collections + the `users` doc.
- Guardrails: can't suspend/delete yourself or another admin; delete requires
  typing the username to confirm.

### Surface
- Backend: `admin.py` (logic), `routes/admin.py` (8 endpoints under
  `/api/admin/*`), wired in main.py; `/api/user/profile` now returns `is_admin`.
- Frontend: `AdminPage.js` (Overview / Users / Audit tabs; detail + delete
  modals), `styles/Admin.css` (all colours via theme tokens — dark/light safe),
  `adminService` in api.js, `/admin` route, and a **conditional** NavDrawer entry
  shown only when `user.is_admin`.
- Tests: `tests/test_admin.py` (allowlist parsing, identity, content toggle,
  the 404 gate, `/me`) — DB-free paths only, hermetic like the other smoke
  tests. Route snapshot regenerated (8 new routes appended).

**Verified:** 98 backend tests pass, token-literal guard passes, prod build
clean. Grant an admin by setting `ADMIN_USERNAMES` and redeploying.

## 45. iPhone layout fixes + Life Report that survives the phone sleeping (owner ask 2026-07-18)

Four owner-reported issues, all shipped.

### 45.1 Navbar icons invisible on iPhone
The settings gear rendered as an empty box and the logout button showed only its
text. Root cause was **not** colour: lucide icons are flex children, and once
`.nav-right` overflowed at phone width they shrank to zero. `.theme-toggle > svg`
was the only icon in the app with a `flex-shrink: 0` guard, which is exactly why
the theme toggle was the only visible one.
- [x] `flex-shrink: 0` on every `.nav-right` / `.navbar-brand` svg (and on
      `.logout-btn` itself) — applies to **all** pages, since `PageHeader` reuses
      the same `.navbar` classes.
- [x] New ≤640px block: tighter navbar padding/gaps, smaller brand, and
      **icon-only** actions (`.logout-btn span` hidden) to reclaim the width.
      Added `title`/`aria-label` to the logout button so the icon-only form keeps
      an accessible name.
- [x] Brand pinned to one line **scoped to `.dashboard-container`** — a blanket
      `white-space: nowrap` on `.navbar h1` would have overflowed long PageHeader
      titles like "Birth Time Rectification".

### 45.2 Profile name tile reformatted for phones
`.profile-avatar-large` had no `flex-shrink: 0` (circle squashed to an oval) and
`.profile-meta` was a nowrap flex row (the three birth fields crushed into narrow
columns).
- [x] `flex-shrink: 0` on the avatar at all widths; `min-width: 0` +
      `overflow-wrap` on `.profile-info` so long names/places wrap instead of
      widening the banner past the viewport.
- [x] ≤640px: avatar (56px) left with the name beside it, birth details stacked
      one per line, bullet separators hidden. **Owner picked this layout** over a
      centered card / compact single row.

### 45.3 Life Report no longer dies when the phone sleeps
Generation was a **client-side loop** of 7 sequential chapter requests. iOS
suspends a backgrounded page's JavaScript and kills in-flight fetches, so locking
the screen stopped the run — and since the report was only persisted once *every*
chapter finished, everything generated so far was lost.

**Owner chose the server-side background job** (over "client loop + resume", which
would only stop losing work rather than keep going).
- [x] New `life_report.py`: job documents in `life_report_jobs`, per-chapter
      persistence, cancel, and a **staleness reaper** — a run whose heartbeat is
      >15 min old (pod restart mid-job) is flipped to error so the UI can't spin
      forever and a restart isn't blocked.
- [x] 3 endpoints: `POST life-report/start` (idempotent — re-attaches to a run
      already going for that profile, so a reconnect can't start a second one),
      `GET life-report/job`, `POST life-report/cancel`. Run via FastAPI
      `BackgroundTasks`; the resolved model config (incl. API key) is passed in
      memory and never written to the job doc.
- [x] Frontend polls every 4s and **also refreshes on `visibilitychange`** — iOS
      freezes timers while the screen is off, so this gives an instant catch-up
      the moment you unlock. Client loop + the save-on-complete effect deleted;
      orphaned `generateLifeReportChapter`/`saveLifeReport` service wrappers
      removed (the endpoints themselves stay as public API).
- [x] A "this keeps running, you can leave" note while generating, plus a Stop
      button.

### 45.4 Report persists and stays in AI history
- [x] The page loads the latest job for the profile on open, so it shows your
      last report instead of a blank slate; **Regenerate** starts a fresh run.
- [x] **Owner chose "keep old versions"** — a regenerate never overwrites: each
      finished run files its own reading in the unified AI history (`source:
      "life_report"`), so previous reports stay browsable there.

**Verified:** 328 backend tests (11 new in `tests/test_life_report.py`, DB-free)
+ 116 frontend tests pass, prod build clean, route snapshot regenerated (3 new
routes, nothing lost or changed). Also driven end-to-end against live Mongo with
a stubbed LLM: full run → 7/7 chapters + history entry; regenerate → 2 jobs and
2 history entries (old kept); **interrupted run → the 2 chapters already done
survive** (the actual bug); cancel, cross-user cancel rejection, and the stale
reaper all behave.

## 46. Nadi karaka reading — significators + event timing (SHIPPED 2026-07-21)

Owner asked whether a Nadi system could be added, and pointed at a Nadi-karaka
predictive text (a *karaka + transit* method, distinct from the D-150 Nadiamsa
and from palm-leaf reading, both of which we ruled out — leaf-reading has no
algorithm; D-150 the owner didn't want). We built the karaka method as its own
page. **The source book/author is deliberately named nowhere in code or docs** —
the karakatwas, significator rule and transit-timing are all traditional; only
the phrasing is ours.

**What it computes** (`AstrologyCompute.get_nadi_reading`, in
`astrology/compute_reference.py`; karaka + theme tables in `astrology/engine.py`
as `NADI_KARAKAS` / `NADI_THEMES`):
- **Karakas & significators** — for each graha: its naisargika significations,
  the sign it sits in (+ that sign's lord = dispositor), its nakshatra and
  star-lord, the sign(s) it owns, and whom it is conjunct. A graha *signifies*
  its occupied sign + owned signs + its star-lord's sign. Houses and aspects are
  deliberately set aside; **conjunctions carry the weight**.
- **Life themes** — 9 areas each headed by its karaka (marriage carries both
  spouse karakas). Marriage/spouse karaka is gender-sensitive (Venus = man's
  wife-karaka, Jupiter = woman's husband-karaka); `gender` (0/1) only picks which
  to foreground, both are always shown.
- **Transit triggers** — next ingress of the slow movers **Jupiter, Saturn,
  Rahu** into the pivot karaka signs (Moon, Ascendant, marriage, career,
  children), via the same coarse-scan+bisect helper as the Bhrigu markers. A
  slow graha reaching a karaka's sign is the timing device.

**Wiring** (mirrors the Bhrigu-markers feature end-to-end):
- Backend: `POST /api/astrology/nadi` (data) + `POST /api/astrology/nadi-analysis`
  (AI reading, prompt `_build_nadi_prompt` — declares the computed data
  authoritative, no invented placements). `NadiAnalysisRequest` model; saved
  readings register `source: "nadi"` in `conversations.py` (route `/nadi`).
- **Ask agent tool** `get_nadi` (tools.py) — added to `ALWAYS_TOOLS` and the
  catalog (category "Systems") so the chat agent can pull a karaka reading.
- Frontend: `NadiPage.js` (`/nadi`), `features.js` entry (advanced, group
  "analysis", `ScrollText` icon), `getNadiReading`/`analyzeNadiReadingAI` in
  api.js, Help/FAQ entry `featNadi`, i18n `nadi.*` (en full; hi/sa nav+tile per
  the established page-body-falls-back-to-en convention), `.nadi-*` CSS.

**Verified:** 340 backend tests (5 new — 3 golden in `test_golden.py` pinning
Chart-1's karakas/conjunctions/gender/themes/triggers, 1 endpoint smoke, tools
catalog) + 159 frontend tests pass, prod build clean, route snapshot updated
(2 new routes, nothing lost or changed).

## 47. Dashboard type-to-filter launcher (SHIPPED 2026-07-21)

Owner asked for "just start typing on the dashboard and it filters the tiles."
Built as a **collapsible icon-reveal launcher** (owner chose the hybrid over an
always-visible box or a fully-hidden one — an invisible box is undiscoverable):

- A small **"⌕ Type to filter" pill** sits under the section header (the label
  states the interaction so the ambient-typing affordance is discoverable — owner
  asked how to signal it; the button carries the verb). Click it to reveal the
  search box; **typing anywhere** on the dashboard also opens it and seeds
  the query (the first keystroke is captured via a document `keydown` listener,
  added to state, then an `[open]` effect focuses the freshly-rendered input so
  the seed char isn't lost). Esc or the × clears **and collapses** back to the
  icon; blurring an empty box collapses it too. **Enter opens the top match**, so
  it doubles as a launcher.
- Filtering matches each tile's **localized title + description PLUS English
  keyword aliases** (`FEATURE_ALIASES` in `config/features.js`) so intuitive
  words find the right tile — "marriage"→Compatibility, "gemstone"→Remedies,
  "star"→Nakshatra, etc. Multi-word queries require every token to hit. Respects
  the current Essentials/Everything mode (only filters what's already shown).
- Guards: ambient capture ignores Cmd/Ctrl/Alt combos and any keystroke while a
  real input/textarea/contenteditable is focused, so shortcuts and other fields
  are untouched. All colours are theme tokens (focus ring via
  `rgba(var(--accent-rgb), …)`, passes the `tokens.test.js` literal guard).

Files: `pages/DashboardPage.js`, `config/features.js` (`FEATURE_ALIASES`),
`styles/Dashboard.css` (`.dashboard-search*`), i18n `dashboard.search.*` (en +
hi + sa, since it's dashboard chrome). 159 frontend tests pass, prod build clean.
No backend change.

## 48. Dashboard search — deep-link into sub-tools (SHIPPED 2026-07-21)

Follow-up to §47: the tile filter only knew the ~40 top-level tiles, so a sub-tool
buried inside one (owner's example: **Sudarshana Chakra**, which lives in the
Dhasa picker) couldn't be found by name. Added a searchable **sub-feature index**
that deep-links straight to the exact sub-tool.

- `FEATURE_SUBITEMS` in `config/features.js`: each entry is `{ label, parent,
  keywords, to }`. `to` is a deep-link — tab pages use `?tab=` (already honoured
  by `useTabs`, zero page change), the Dhasa picker uses `?system=<key>` (the
  backend `SUPPORTED_DASHAS` keys verbatim). Covers all 15 conditional/rasi dasha
  systems, the Kota/Kaala/Tripataki chakras, and the Sahams/Argala/Sphuta points.
- Dashboard search now also matches these (label + keywords + parent tile title,
  every token must hit) and renders them as their own result rows below the tile
  grid — "Sudarshana Chakra Dasha · in Dhasa", parent icon + click-through.
  Shown regardless of Essentials/Everything (a deep-link must never dead-end).
  Enter prefers a tile match, else opens the top sub-tool.
- **Only page needing code:** `DhasaPage` reads `?system=` and preselects+loads
  that dasha once the catalog + chart are ready (one-shot via a ref), then
  **scrolls the section into view once its table has rendered** — the picker sits
  far below the long Vimsottari tree, so without the scroll a deep link lands
  silently at the top of the page and looks like nothing happened (caught in live
  verification). Its "Other systems" section is behind `<AdvancedOnly>` (collapsed
  + unmounted in Essentials), so the page also passes `defaultOpen` when
  `?system=` is present — otherwise the picker wouldn't mount and the deep-link
  would dead-end. The Chakras and Sensitive-Points tabs already survived
  Essentials via `useTabs`.

Files: `config/features.js` (`FEATURE_SUBITEMS`, `featureForKey`),
`pages/DashboardPage.js`, `pages/DhasaPage.js`, `styles/Dashboard.css`
(`.dashboard-subresult*`), i18n `dashboard.search.{insideTools,inTile}` (en/hi/sa).
159 frontend tests pass, prod build clean. No backend change.

## 49. Public marketing landing page (SHIPPED 2026-07-23)

Owner ask: a commercial front door for signed-out visitors, "with image and all
the bells and whistles" and Log in top-right. Until now `/` was a `ProtectedRoute`
→ `StartupRedirect`, so any anonymous visitor was bounced straight to `/login` —
there was no public page at all. Design was finalized as a private Artifact mockup
first, then ported verbatim.

- **Routing.** `/` now renders `<RootRoute>` (`components/RootRoute.js`): signed-in
  → `StartupRedirect` (resume-to-dashboard, unchanged); signed-out → `LandingPage`.
  Renders nothing while `isLoading` so a user about to be redirected never sees a
  flash of the landing page. `App.js` no longer imports `StartupRedirect` directly
  (RootRoute owns it).
- **The page** (`pages/LandingPage.js` + `styles/Landing.css`). Night-sky hero,
  cosmic saffron, old-style serif display (Palatino/Hoefler-class stack — no Inter/
  Space Grotesk, no monospace anywhere). Sections: nav → hero → trust strip →
  6 feature cards → 3-step how-it-works → AI-differentiator (cited-reading mock) →
  practitioner depth band → pricing (gated) → privacy → final CTA → footer.
- **Signature = the North Indian diamond chart** (unmistakably Jyotish, not a
  Western wheel), glowing only on the linework, with planet **glyphs** (☉☽♂☿♃♀♄☊☋).
  It **crossfades continuously** with a South Indian fixed-sign chart of the *same*
  horoscope (Lagna Aries, Ju Taurus, Mo+Me Cancer, Ma Libra, Su+Ve Sagittarius,
  Sa Capricorn, Ke Virgo, Ra Pisces) on a slow 24s loop; captions crossfade in sync.
  Ambient starfield canvas with a slow spiral **galaxy** tucked in the hero's
  top-right corner. All motion respects `prefers-reduced-motion` (freezes to the
  North chart, static galaxy).
- **CSS is fully scoped under `.landing`** — its own editorial token system must not
  leak into the app and App.css must not bleed in. Tokens still key off the app's
  `<html data-theme>`, so Light/Dark/System from the header works here too; the hero
  deliberately commits to the night sky in both themes.
- **Theme toggle** in the nav drives the real `settings.theme` (Light/Dark/System
  cycle via `useSettings`), not a private mechanism. Log in → `/login`, Get started
  free → `/register` (nav, hero, final CTA). Brand name from `SITE_TITLE`.
- **Pricing behind `REACT_APP_SHOW_PRICING`** (`.env` + `.env.example`, default
  hidden). `true` shows Free / Pro ($9·mo, $84·yr) / Practitioner ($29·mo, $276·yr)
  with a monthly/annual toggle; any other value drops the whole section AND its nav
  link (a live check confirmed `#pricing` count 0 when off). **Tier numbers are
  hardcoded placeholders in `LandingPage.js` (`PLANS`)** — that's the one place to
  edit when finalized.
- **Trap:** the scroll-reveal (`.reveal` starts `opacity:0`, `IntersectionObserver`
  adds `.in`) means a full-page screenshot shows mid sections blank — the observer
  never fires for off-screen elements in a static capture. On real scroll they
  reveal to `opacity:1` (verified). Not a bug; don't "fix" it by removing reveal.

Files: `pages/LandingPage.js`, `styles/Landing.css`, `components/RootRoute.js`,
`App.js` (`/` route), `.env` + `.env.example` (`REACT_APP_SHOW_PRICING`). Verified
live in-browser (hero, features, AI card, theme toggle, pricing gate); ESLint clean,
webpack compiled successfully.

## 50. OpenRouter provider + model dropdowns that aren't frozen in time (owner ask 2026-07-25)

Owner ask: "add the capability to provide openrouter or aistudio token as well as
the llm provider", then — mid-implementation, from live use — "I had to refresh the
AI tab to show that Gemini is available", and "why is gemini3.5 not showing in the
drop down".

**AI Studio was deliberately NOT added as a provider.** An AI Studio key *is* a
Gemini API key: the existing `gemini` provider already calls
`generativelanguage.googleapis.com`, which is the AI Studio API. A second entry
would have been a duplicate that only confused the picker. Owner agreed ("if it
there, then ignore it"). Paste an AI Studio key into the Gemini row.

- **OpenRouter as a first-class `ProviderType`** (`openrouter`). It speaks the
  OpenAI `/chat/completions` schema, so completion, streaming and agentic tool mode
  reuse `OpenAIMixin` unchanged. The five dispatch sites that each spelled out
  `(OPENAI, OPENAI_COMPATIBLE)` inline now test **one** shared tuple,
  `OPENAI_STYLE_PROVIDERS` in `llm/base.py` — that was the actual risk here: miss
  one tuple and the provider silently answers "Unsupported LLM provider" from
  whichever path you didn't edit. A test asserts every enum member is dispatchable.
- **Per-user key** (`Settings → API Keys`, Fernet-encrypted like the others) or
  server-wide `OPENROUTER_API_KEY`. Model ids are `vendor/model`.
- Gets the **300s** timeout (its reasoning models routinely exceed 120s) and
  OpenRouter's `X-Title` / `HTTP-Referer` attribution headers (`SITE_URL`).

**Why Gemini 3.5 was missing: the model lists were hardcoded arrays.** Gemini's
stopped at `gemini-2.0-flash-lite` and OpenAI's at `o1-mini`, so *no* model released
after that code was written could ever reach the dropdown. Every catalogue is now
fetched live from the vendor and cached (`LLM_MODEL_CACHE_TTL`, default 900s, via
one shared `_cached_models` helper):

- Gemini → ListModels, filtered to `supportedGenerationMethods` containing
  `generateContent` (drops the embedding-only entries).
- OpenAI → `/v1/models`, filtered to chat-capable id prefixes (drops embeddings,
  whisper, tts, dall-e).
- OpenRouter → its public catalogue (no key needed to enumerate; 345 models today).
- No key / vendor unreachable → the old static list still shows, so the picker is
  never empty. A cold cache + outage degrades the dropdown, never the provider.
- **`_pick_default_model`**: `default_model` is handed straight to the next request,
  so a default the live catalogue no longer lists is a guaranteed error. If it's
  gone, substitute the first known-good id that IS listed; if none is, keep the
  configured one (an empty catalogue means "couldn't read it", not "it's gone").
- `list_providers` now runs all five status probes under `asyncio.gather` —
  sequentially they would stack five timeouts on a cold cache and stall Settings.

**The refresh bug.** `SettingsPage` fetched `/api/llm/providers` **once on mount**,
so availability was computed before the key existed; adding a key left the provider
reading "— unavailable" until a full page reload. `loadProviders()` is now called
after every key save *and* delete — provider-agnostic, so it fixes all five, which
is what the owner asked for ("fix that too for all models"). The API Keys rows also
now show each provider's real label ("OpenRouter", "OpenAI (ChatGPT)") instead of
the raw type, which CSS `capitalize` rendered as "Openrouter" / "Openai-Compatible".

**Still hardcoded, deliberately:** the Max-response-length slider caps at 8192
(`MT_MIN`/`MT_MAX` in `SettingsPage.js`) regardless of provider, and "Auto" sends no
cap at all so the backend's 4096 default applies. Gemini 2.5 Pro can emit far more.
Making the cap provider-driven is a separate change and was not made here.

**SUPERSEDED 2026-09-09 — both halves of that paragraph fixed.** The owner asked why
the ceiling was 8192 when their Ollama models hold 32k, which surfaced two things:
(1) the slider stopped at 8192 while `deps._resolve_cfg` has always clamped to
**256..32768**, so the UI offered a quarter of what the API accepted — `MT_MAX` is now
32768, matching the clamp; (2) **"Use the model's default length" did not use the
model's default.** It sent no `max_tokens`, and every provider method's own
`max_tokens: int = 4096` default then sent `num_predict: 4096` (and `max_tokens` /
`maxOutputTokens`) anyway — a hardcoded cap *lower* than the slider's midpoint, and
lower than any modern local model manages. Auto now genuinely omits the field: new
`output_cap(max_tokens, key)` in `llm/base.py` returns `{}` for an unset budget and is
spread into all ten provider payload sites, and every `max_tokens` default became
`Optional[int] = None` (`_complete`, `_complete_once`, `stream_answer`,
`_complete_chat`(`_once`), `_call_ollama`/`_call_openai_style`/`_call_gemini`, the
three `_chat_once_*`). The three *explicit* call-site budgets are deliberate and stay:
rectification chat 2048, quiz generate/grade 8192 (the 2026-06-29 empty-response fix).
Note this is the **output** budget throughout — the app has never set Ollama's
`num_ctx`, so the context window remains whatever the host is configured for.

Files: `llm/base.py` (`OPENROUTER`, `OPENAI_STYLE_PROVIDERS`, `_KEY_ENV_VAR`,
`_request_timeout`, `_missing_key_error`), `llm/providers/openai.py` (OpenRouter
status/catalogue, `_openai_models`, shared `_openai_style_headers`),
`llm/providers/gemini.py` (`_gemini_models`, async status), `llm_service.py`
(`_cached_models`, `_pick_default_model`, gather), `user_settings.py`
(`KEYED_PROVIDERS`), `pages/SettingsPage.js`, `.env.example`, `.env.nas.example`,
`README.md`, `docs/AI_TOOL_CALLING_DESIGN.md`.

**Tests: `backend/tests/test_llm_providers.py` (16, no network/DB)** — dispatch
coverage, key-error text, timeouts, cache hit/miss, live-catalogue-replaces-static
(a `gemini-3.5-flash` fixture must reach the dropdown), outage degradation,
retired-default substitution, `KEYED_PROVIDERS` completeness. 356 backend tests
pass. Verified live in-browser on a fresh account: before saving, Gemini and
OpenRouter both read "— unavailable"; after saving keys and switching tabs (one
navigation entry — no reload) both read available.

## 51. Readings for the two layers we computed but never interpreted — arudhas + planetary nakshatras (owner ask 2026-07-25)

Owner ask: "I have been looking through the birth chart of mahen and realise we show
arudhas, but if someone asks what the arudhas are saying about a person, I have no
clue — should we add an AI reading for these arudhas or do we already have it?"
Then, mid-implementation: "btw same may apply for nakshatras as well".

**Both were half-built, in the same shape.** The data was computed and drawn; the
interpretation was missing. Arudhas: `get_arudha_padas` existed, the "Show arudhas"
overlay existed, `get_arudha_padas` was a registered AI tool and `chart_context`
already shipped an `arudhas` section — so *Ask Astrologer* could answer if you
typed the question, but there was no one-click reading, unlike ~30 other topics.
Nakshatras: per-planet star + pada was computed for every graha in
`calculate_birth_chart` and shown in the chart, but the only nakshatra *reading*
was the **janma (Moon) star** on `/nakshatra`. Nothing ever interpreted the other
nine bodies' stars. (Jaimini's reading covers Chara Karakas / Karakamsa / argala
and deliberately does **not** touch arudhas, so this was a real hole, not a dupe.)

### The part that mattered: enrich before prompting

`get_arudha_padas` returns `{bhava, label, short, sign, sign_name}` — literally "AL
is in Aquarius". A reading built on bare signs would have been horoscope filler.
Owner chose "enrich first". New **`get_arudha_analysis`** adds, per arudha: the
**sign lord and where it sits relative to its own arudha** (the standard way to
judge whether an arudha is supported), the **occupants**, the planets casting
**rasi drishti** (`house.aspected_planets_of_the_raasi` — the Jaimini sign-aspect
arudhas are actually judged by, not graha drishti), and the house from the Lagna.

On top of that it derives the houses counted **from** AL and UL, because an
arudha's meaning comes from what surrounds it: **2nd/10th/11th/12th from AL** and
**2nd/7th from UL**. Each carries its classical signification as a `signifies`
string — the 12th from AL as the seat of loss, expenditure and detachment being
the best known. We supply the signification and the occupants; **the verdict is
left to the reading** (same discipline as Tripataki in §2.7 — no invented rules).

`get_arudha_padas` is unchanged, so the chart cells and pass-all context keep their
existing contract; a test asserts the two calls never drift apart on the signs.

### Selectable, not all-twelve

Owner: "may be selectable, AL+UL+key few automatically selected but user can select
or unselect others". The panel shows all twelve as chips (code + the sign it falls
in) with **AL/UL/A10/A11 pre-ticked** — those carry the most distinct classical
meaning, and reading all twelve turns a reading into a list. The prompt reads
**only** what was ticked, and AL's/UL's derived houses ride along only when their
parent arudha is selected. Unknown codes from the client are filtered against
`ARUDHA_MEANINGS`, never interpolated raw; an empty/garbage selection falls back to
AL+UL rather than emitting an empty reading.

The panel appears **under the chart once the "Show arudhas" overlay is on**, so the
AL/UL chips refer to labels the user can actually see.

### Nakshatras — extended `/nakshatra` rather than a new page (owner choice)

`get_nakshatra_profile` now also returns **`planetary_nakshatras`**: every graha
*and the Lagna* with its star, pada, **star lord**, deity, symbol and theme, with
the janma row flagged. Rendered as a table on `/nakshatra` with the birth-star row
marked, and given its **own** reading kept separate from the janma-star profile so
neither dilutes the other. The prompt leans on the one fact that makes this layer
worth reading at all: a graha delivers its results through its **star lord**, which
is exactly why Vimsottari runs on the star lord and not the sign lord.

### History — owner follow-up: "the ai conv could be accessed through AI history page like others"

Both readings save via `_save_reading` and appear in `/history` with correct badges.
Two gaps that had to be closed for "like others" to be true:

- **`/birth-chart` had no `useRestoreReading` at all** — clicking an arudha reading
  in History would land on the page with nothing reopened. Added, and it **turns the
  arudha overlay on and switches to the Chart tab**, since the panel only renders
  with the overlay up; deep-linking to a page where the restored reading is
  invisible would look broken. The chips restore to the selection the reading was
  generated with (from the saved `context.selected`), so the controls match the text.
- **`/nakshatra`'s restore was source-blind** — it always wrote into the janma panel,
  so a `planetary_nakshatras` snapshot would have reopened inside the *birth-star*
  card. It now routes on `r.source`.
- `RecentReadings` accepts an **array** of sources (needed: `/nakshatra` now owns two
  reading kinds). An array prop is a fresh literal each render, so the load effect
  depends on a joined string — otherwise it re-fires forever.
- Fixed: `ArudhaAiPanel` sent `profile?.id`; profiles use **`_id`**, so readings were
  saving unbound to the profile and grouping under "No profile". Also added the
  missing `profile_id` to *both* nakshatra reading calls (the janma one never sent
  it either — pre-existing).

Files: `astrology/compute_charts.py` (`get_arudha_analysis`),
`astrology/compute_reference.py` (`planetary_nakshatras`), `llm/prompts.py`
(`ARUDHA_MEANINGS`, `_build_arudha_prompt`, `_build_planetary_nakshatras_prompt`),
`llm_service.py`, `models.py` (`ArudhaAnalysisRequest`), `routes/astrology_ai.py`
(2 routes), `conversations.py` (2 `SOURCE_META` entries),
`components/ArudhaAiPanel.js` (new), `components/RecentReadings.js`,
`pages/BirthChartPage.js`, `pages/NakshatraProfilePage.js`, `services/api.js`,
`styles/Shared.css`, `styles/Nakshatra.css`, the three locale files, `README.md`.

**Tests: 25 new (`test_arudhas.py`, `test_planetary_nakshatras.py`,
`test_arudha_nakshatra_endpoints.py`) — 380 backend tests pass.** The two strongest:
the derived houses are asserted to be counted **from their own arudha, not the
Lagna** (the obvious way to get this silently wrong), and the new per-planet
nakshatras are asserted to **agree with the birth chart's own nakshatra fields**,
since the two derive independently and drifting apart would be the worst failure.
The route-inventory guard caught both new endpoints; the snapshot was **appended
to, not regenerated**, keeping the diff to the new routes only.

Verified in-browser end to end against a live `gemma4:12b`: generated both readings,
toggled chips (AL+A7+UL — the title records the selection), reopened both from
`/history` into the correct panel, and confirmed the model did not hallucinate —
Pushya's "cow's udder" and Bharani's deity Yama both trace back to `reference_data`.

---

### 11.3 Special lagnas, upagrahas & Varnada — matching Jagannatha Hora's table (P2) — SHIPPED 2026-07-25

The owner compared JHora's full body table against ours and asked which of the
extra rows are worth having. Four families were genuinely missing; all four
already existed in the PyJHora engine and were just never surfaced.

- [x] **Bhava / Hora / Ghati / Vighati Lagna** — the time-based *kaala lagnas*
      (`drik.bhava_lagna` etc., all `(jd, place)`). These are the ones that carry
      real predictive rules: **Hora Lagna = wealth and income** (judge the 2nd and
      11th from it), **Ghati Lagna = power and authority** (the 10th from it),
      **Bhava Lagna = the body**; the three are read as a trio.
- [x] **Varnada Lagna V1..V12** (`charts.varnada_lagna`, `house_index=1..12`).
- [x] **Kaala / Mrityu / Artha Prahara / Yama Ghantaka** — the four kaala-vela
      upagrahas we had skipped, joining Gulika and Maandi (six total).
- [x] **Sookshma Tri Sphuta + Rahu Tithi Sphuta** — completes the Sphuta table.

**Varnada method is a Settings choice** (Almanac tab, `varnadaMethod` in
`SettingsContext`, local-only like `panchangaSystem`). PyJHora ships four
published derivations that genuinely disagree; **method 1 (Sanjay Rath) is the
default because it is the only one that reproduces JHora's V1..V12** — all
twelve signs, degrees within 2″. Methods 2/3/4 miss all twelve. Pinned by
`test_other_varnada_methods_differ`, which fails if the choice ever silently
becomes a no-op.

**BUG FIXED — the five solar upagrahas were ~23.5° wrong.** `get_chart_details`
passed `swe.calc_ut(jd, 0)[0][0]` into `drik.solar_upagraha_longitudes` — the
**tropical** Sun (at a local-time jd, not UT), where the function wants the
sidereal one. Dhuma, Vyatipata, Parivesha, Indrachapa and Upaketu were all out by
a whole ayanamsa, i.e. nearly a full sign, for as long as the feature has
existed. Now taken from the already-sidereal rasi chart; **all five match JHora
exactly.**

**What was deliberately NOT done.** Adding longitudes does not improve readings;
adding *rules* does. Only Bhava/Hora/Ghati/Varnada Lagna + Gulika are seeded into
the prompt and narratable (`INTERPRETED_SPECIAL_LAGNAS`, asserted narrow by
`test_interpreted_subset_is_narrow`). The rest — Vighati, the solar upagrahas,
V2..V12 — are computed and displayed as reference data with the prompt explicitly
told not to invent verdicts for them. Same call as Tripataki (§2.7): draw it,
don't make up a meaning. Vighati Lagna moves a full sign every four minutes and
is labelled as meaningless without a second-accurate birth time.

**Kaala-velas in Muhurta: caution, not exclusion.** `get_panchanga` now emits
`kaala_velas` (the four eighth-part windows) and `get_muhurta` tags each candidate
window with `kaala_vela` + demotes it in the ranking. They are *not* filtered out:
they are eighth-parts of the same day as Rahu Kalam / Yamaganda / Gulika Kalam and
frequently coincide with them (on the test Saturday, Kaala **is** Rahu Kalam), so
barring all of them would rule out three-quarters of every day — which no muhurta
tradition does.

**Surfacing.** New "Special Points" tab on `/sensitive-points` (special lagnas /
upagrahas / V1..V12 tables); AdvancedPage picks the new rows up for free since it
maps the same arrays. `POST /api/astrology/special-points` (snapshot **appended
to**, one route). AI: `get_special_points` tool + `special_points` section, seeded
by default (`SECTION_TOOL`, so the chip can turn it off and the tool can still
fetch the full table on demand).

**RESOLVED — the 13.91′ ascendant gap was a wrong birth place.** JHora's data
file for this chart is **Shahgarh, 78 E 20′ 03″, 27 N 50′ 43″** (78.334167,
27.845278); the app had **Aligarh, 78.08 / 27.88**, ~0.25° west. **The owner has
confirmed Shahgarh is correct** (entered into JHora manually from Google Maps),
so `conftest.CHART1` now holds it. With it the ascendant matches JHora to **11″**
and sunrise to **2 s**. Never an engine bug: raw Swiss Ephemeris always agreed
with us and every planet matched to 0.01″. Exactly **one** pinned golden value
moved — `CHART1_LAGNA` 24.83 → 25.06 — since planets don't depend on longitude
and no sign changed. Every golden value is now directly checkable against JHora.
⚠ **The owner still needs to fix the stored birth profile in the running app** —
that lives in Mongo, not in the repo.

**SECOND BUG FIXED — PyJHora's kaala lagnas are ~13-16′ wrong.**
`drik.special_ascendant` (behind `bhava_lagna` / `hora_lagna` / `ghati_lagna` /
`vighati_lagna`) does `jd_at_sunrise = srise[2] + place.timezone/24`, but
`srise[2]` is already in the local-clock JD convention `charts.divisional_chart`
expects — the same one the natal jd uses, which is why the natal planets are
fine. Adding the offset evaluates the Sun a **full timezone late** (5.5 h for
IST ≈ 13.2′ of solar motion), and all four kaala lagnas inherit it. Since Hora
and Ghati Lagna are two of the four points we give *predictive rules* to, this is
recomputed in our own layer (`engine._kaala_lagna`) rather than lived with:
Bhava/Hora/Ghati Lagna go from **13.7′–15.8′ off JHora to 0.4′/0.8′/2.5′**, i.e.
within the API's own 2-dp rounding. `test_kaala_lagnas_beat_the_pyjhora_bug`
asserts both that ours matches JHora *and* that drik's still doesn't — so if
upstream ever fixes it, the test tells us `_kaala_lagna` can be retired.

**JHora 7.33 release notes** (owner asked): the only relevant change is Swiss
Ephemeris 1.64.01 → 1.76, which for modern dates is "less than a fraction of
arc-second". Nothing about lagna, special lagnas, upagrahas, sunrise or the place
database. Irrelevant to a 1976 chart.

**The upstream bug also hit Longevity.** `get_longevity` called
`drik.hora_lagna` directly, and Ayu turns on the Hora Lagna's *sign* — so a 14′
error flips the whole verdict whenever HL sits near a cusp. On the owner's own
chart it sits at **0 Ge 14′**, i.e. 14′ past the Taurus/Gemini boundary: the bug
is exactly the width of the margin. Now routed through `_kaala_lagna`. (For the
record, the coordinate fix moved HL from 29 Ta 47′ to 0 Ge 15′ and flipped the
owner's Ayu category from Alpa to Purna — a good illustration of why neither
error was cosmetic.)

**Bug report written for upstream** (kept out of the repo, gitignored — it is a
write-up for PyJHora's own tracker, not part of this project):
reproduction, root cause, the one-line diff, and a regression test that needs no
external reference (the Sun at sunrise must never be ahead of the Sun at a later
birth time).

**Surfacing gaps found by driving the running app (owner report, verified in a
real browser).** Two of the three reported problems were a **stale backend** —
`./dev.sh` has no `--reload`, so the process predating the work never had
`/api/astrology/special-points` registered at all, which is why the Special
Points tab read 0 everywhere and `get_special_points` was absent from the tool
catalogue. Restarting fixed both; the Advanced page ("Chart deep dive") was
likewise fine once restarted — it renders all 10 special lagnas and all 11
upagrahas, its labels are just uppercased by CSS. Genuinely missing and now
added:
- `special_points` was absent from `AskAstrologerPage`'s `CONTEXT_SECTIONS` /
  `DEFAULT_SECTION_STATE`, so the chip could never be seen or toggled. Added,
  defaulting to **seed** to match the backend.
- **Muhurta had no UI at all** for the kaala-velas — the data was in the API and
  the ranking, but nothing rendered. Now: an amber ⚠ chip on any flagged window
  and a per-day kaala-vela list in the day cards, styled from `--warning*`
  tokens so both themes and `tokens.test.js` stay happy.
- The **type-to-search filter** (`config/features.js`) knew none of the new
  vocabulary. Added a "Special Points" deep link to `?tab=special` plus keywords
  for every new point, and kaala-vela terms to muhurta.
- **Help/FAQ** updated: a new `featSpecialPoints` entry, a `whatIsKaalaVela`
  FAQ explaining why a flag is "prefer another slot" and not "don't", and the
  Sensitive Points blurb rewritten to mention the new tab. `help.test.js` (which
  fails if a feature lacks an entry) and `features.test.js` both pass.

**Full sweep of the upstream bug's blast radius in our code.** Direct callers of
`drik.bhava_lagna` / `hora_lagna` / `ghati_lagna` / `vighati_lagna`: only
`get_chart_details` (now `_kaala_lagna`) and `get_longevity` (now `_kaala_lagna`).
Indirect, via PyJHora modules we import — `house.longevity` / `house.maheshwara`
and the Varnada *dhasa* both use it, but **we call neither**. The one place it
still reaches us is `charts._varnada_lagna_sanjay_rath`, which we cannot patch
without reimplementing the derivation: it calls `drik.hora_lagna` internally, but
consumes only whether that sign is ODD or EVEN, so a 14′ error only matters when
the Hora Lagna is within 14′ of a cusp. On this chart it is (0 Ge 15′) and the
parity still agrees, so V1..V12 match JHora 12/12 — but that is luck, not
immunity. `test_varnada_is_not_silently_corrupted_by_the_same_bug` asserts the
parity and says what to do if it ever breaks.

**Phase 2 — the rules are now *directed*, not merely available.** Seeding
Hora/Ghati Lagna into the context made them visible, but available is not
applied: without an instruction the model reads the natal houses and leaves them
on the table. So —
- Life Report **Career** chapter judges the 10th *from the Ghati Lagna*; **Wealth**
  chapter the 2nd and 11th *from the Hora Lagna*.
- `_build_prediction_prompt` gains a per-type `extra_technique` block: **career**
  gets the Ghati Lagna 10th, **general** gets the Bhava/Hora/Ghati trio.
  **health** and **relationships** deliberately get nothing — no settled rule, and
  inventing one is the failure mode this whole section exists to avoid.
Each is framed as a second opinion on the natal house, never a replacement, and
asked to name the tension when the two disagree (the informative case).

**THIRD BUG FIXED — `udhayadhi_nazhikai`'s tharparai units.** It scales at
9000/hour and 150/minute — i.e. **2.5 per second** — but adds seconds raw, at 1:
`int(hours)*9000 + int(minutes)*150 + int(seconds)`. Pranapada advances 4 signs
per ghati (5°/minute), so that 60% shortfall on the seconds term is heavily
amplified: **84′ off JHora, more than a quarter of a sign.** Recomputed in
`engine._pranapada_lagna` → **12′**, and the residual is the ~2 s sunrise
difference, which at 5°/minute is already 10′ and cannot be reduced here.
`test_pranapada_beats_the_tharparai_unit_bug` also asserts the raw engine call is
*still* wrong, so the workaround can be retired if upstream fixes it.

**Remaining known deltas, documented not swept away:** Kunda Lagna ~15′ (*correct* — Kunda is ascendant × 81, so the 11″
ascendant residual is amplified 81×), Sookshma Tri Sphuta ~9′ (a composite,
inherits its inputs' residuals), Vighati Lagna (advances a full sign every two
minutes; not meaningfully comparable).

Files: `astrology/engine.py` (`SPECIAL_LAGNA_DEFS`, `KAALA_VELA_DEFS`,
`SOLAR_UPAGRAHA_DEFS`, `KAALA_VELA_PLANETS`, `VARNADA_METHODS`,
`INTERPRETED_SPECIAL_LAGNAS`, `_hours_from_dms`, 2 new `SPHUTA_DEFS`),
`compute_charts.py` (`get_chart_details` + the solar-Sun fix),
`compute_points.py` (`get_special_points`), `compute_panchanga.py`,
`compute_muhurta.py`, `chart_context.py`, `llm/prompts.py`, `tools.py`,
`routes/astrology.py`, `contexts/SettingsContext.js`, `pages/SensitivePointsPage.js`,
`pages/SettingsPage.js`, `services/api.js`, the three locale files.

**Tests: 31 new (`test_special_points.py`) — 412 backend tests pass**, frontend
builds clean. (`styles/tokens.test.js` has 3 failures that pre-date this work.)

---

## 52. The dasha the app recommended but could not open (owner report 2026-07-25)

> "I have looking at mahen's dasha and it says tradition also recommends
> Shashtihayani (Shashti-sama) but I cannot find it in the drop down"

Exactly right, and it was a wiring gap, not a UI subtlety. The Dhasa page has two
independently-maintained lists of dasha systems:

1. **the recommendation chips** — `_APPLICABLE_DASHA_INFO` (`compute_dashas.py`)
   maps the engine's `applicability.applicability_check()` results to a display
   name, a when-it-applies blurb, and a **picker key**;
2. **the dropdown** — `SUPPORTED_DASHAS` (`engine.py`), served by
   `/api/astrology/dasha-systems`.

Three of the seven conditional systems the engine can test for carried
`picker_key = None`: **Shashtihayani, Chaturaaseeti Sama and Dwisatpathi**. Their
chips rendered greyed-out and unclickable and they had no dropdown row at all —
the app recommended a reading it had no way to show. The engine modules
(`graha/shastihayani.py`, `chathuraaseethi_sama.py`, `dwisatpathi.py`) had been
there the whole time; nothing was ported, only connected.

### Shipped

- **All three systems added to `SUPPORTED_DASHAS`** (60 / 84 / 112-year, all
  `lord_type: graha`) + compute branches in `get_dasha_periods`, normalizing to
  the same flat maha-period shape as the other 15. **Now 18 systems** — the
  dropdown, the AI tool description and `/api/v1` all read that one dict, so they
  updated themselves.
- **Every `picker_key` now resolves**, so all seven recommendation chips are
  clickable and jump straight to the table.
- **New AI tool `get_applicable_dashas`** (`ALWAYS_TOOLS`, Timing category). The
  model could already *read* any system but had no way to know which one tradition
  gates open for this nativity; it now gets the name, the reason, and the
  `dhasa_type` to pass to `get_dasha_periods`. The returned note says explicitly
  that these are read *alongside* Vimsottari, never instead of it — the same
  framing the FAQ uses, so the AI and the docs can't drift apart.
- **Dashboard search** (`FEATURE_SUBITEMS`): three deep-links, with the
  `shastihayani` / `shashti sama` spelling variants as keywords, so typing either
  romanization finds it whether or not the parent tile is visible in Essentials.
- **Help/FAQ**: new `conditionalDashas` question in the *reading* section —
  what a conditional dasha is, which precondition gates each of the seven, and
  that they cross-check Vimsottari rather than replace it.

### Traps

- **The two lists are the trap.** `picker_key` is a *third* namespace: the
  applicability keys are the engine's (`satabdika`, `shashtisama`), the picker
  keys are ours (`shatabdika`, `shashtihayani`). They will never be equal, so
  nothing but a test can tell you the mapping is complete.
- `applicability_check` also declares `shattrimsa_sama` and `shodasottari` in
  `_conditional_dhasas`, but **never emits them** — upstream leaves both as a TODO
  (they need deva/pitri hora day/night reasoning). Shodasottari is in the picker
  anyway; Shattrimsa Sama deliberately is not.
- Chaturaaseeti Sama returns **7 rows, not 16** — 84 years in twelve-year periods
  is a single cycle at the default `dhasa_cycles=2`. Not a truncation bug.
- First-period start dates precede the DOB (Shashtihayani opens ~2 months before
  birth on chart 1). That is the elapsed balance of the birth nakshatra's period,
  same as Vimsottari.

### Tests

Two new guards in `test_tools_catalog.py`, both aimed at this *class* of bug
rather than the three instances of it:

- `test_every_catalogued_dasha_system_computes` — parametrized over
  `SUPPORTED_DASHAS`, so any key added to the dropdown must actually return dated
  periods. Would have caught a stale entry; catches the next one.
- `test_every_recommended_dasha_is_openable` — asserts no
  `_APPLICABLE_DASHA_INFO` entry has a missing or unresolvable `picker_key`. This
  is the exact bug, frozen.

**432 backend tests pass** (412 + 20: the registry parametrize expands to 18);
frontend 156 passing, lint clean — `styles/tokens.test.js`'s 3 failures pre-date
this work. Verified through the web layer on chart 1: Shashtihayani 16 × 6y,
Chaturaaseeti Sama 7 × 12y, Dwisatpathi 16 × 9y, and the new tool reports
Shashtihayani as this chart's one applicable system (Sun in the Lagna).

Files: `astrology/engine.py`, `astrology/compute_dashas.py`, `tools.py`,
`tests/test_tools_catalog.py`, `config/features.js`, `config/help.js`,
`pages/DhasaPage.js`, `i18n/locales/en.json`, `web/README.md`,
`web/improvements-2026-07.md`, `.claude/skills/wire-a-feature/SKILL.md` (new).

---

## 52.1 Shashtihayani was 6.3 years out — PyJHora's balance-at-birth bug (owner check against JHora, 2026-07-25)

The owner ran the newly-exposed system in Jagannatha Hora and pasted the maha
dasas. Lord order and durations matched us exactly (Mars 10, Moon 6, Merc 6, Ven
6, Sat 6, Rah 6, Jup 10, Sun 10 — 60 years). **Every date was 6.3 years off.**

### The bug

`shastihayani._dhasa_start` computes the balance at birth as

```python
nak = int(planet_long / one_star)      # one_star = 360/27
rem = planet_long - nak * one_star
period_elapsed = rem / one_star * period
```

— the fraction through a **single nakshatra**. That is the *Vimsottari* rule, and
it is correct there because a Vimsottari lord's three stars are spread every 9th
and **each one re-runs the lord's full period**.

Shashtihayani doesn't work that way. Its lords own **contiguous blocks**:
Jupiter 1-3, Sun 4-7, Mars 8-10, Moon 11-14, Mercury 15-17, Venus 18-21,
Saturn 22-24, Rahu 25-27. The balance is the fraction through the *whole block*.

Chart 1's Moon is in Magha — the **third** of Mars's three stars, 5.6% into it.
True balance `(2 + 0.056)/3 = 68.6%` of Mars's ten years; the engine said 5.6%.
Hence 6.3 years, and it propagates to all 16 rows since they tile off the first.

**`ashtottari.py` (~line 190) already has the right formula** for exactly this
shape — `start_deg` / `total_span` over the lord's star span. Shashtihayani is the
only other contiguous-block system in the engine and it borrowed the wrong
`_dhasa_start`. The interleaved systems (Chaturaaseeti Sama, Dwisatpathi,
Shodasottari, Dwadasottari, Panchottari, Shatabdika) share that `_dhasa_start`
too but are **correct** — their groups are every-7th/8th/9th, Vimsottari-shaped.
Checked all seven group tables before concluding this; only Shashtihayani is
contiguous.

### Fix

`_shashtihayani_rows()` in `compute_dashas.py` reimplements Ashtottari's span
formula, then shifts the engine's rows onto the corrected phase — the engine's
lord order, durations and tiling are all fine, only the phase was wrong, so a
uniform JD shift is the whole correction. Reuses `shastihayani.year_duration`
(the module caches the resolved year length during the call) so the shift is
measured in the same days the engine tiled with.

### The second bug the comparison exposed

Residual after the phase fix was still ~2 days. It is **the ayanamsa**:
`get_dasha_periods` was the one compute in the app that **took no `ayanamsa`
argument at all** and silently answered in True Chitra whatever the user had
selected. A nakshatra dasha's balance is read straight off the Moon's sidereal
longitude, so the ~1' between Lahiri and True Chitra is ~2 days over a 60-year
cycle. Threaded through compute → route (`query:ayanamsa`, snapshot updated) →
`api.js` → DhasaPage (which now re-reads the open table when the setting
changes, rather than leaving a stale one contradicting it) → `tools.py`.

The owner's JHora run was **Lahiri**, not True Chitra: under Lahiri our Moon is
0.21' from JHora's implied longitude, under True Chitra 1.14'. Worth knowing —
the app defaults to True Chitra on the basis that it matches JHora's default, and
that assumption does not hold for this install.

### Result

Under Lahiri, 6 of 8 maha starts match JHora **to the day** and the other two are
one day early — an ~8-hour residual from the two Lahiri implementations differing
by ~0.2'. Against 2,300 days before the fix.

Tests: `test_shashtihayani_matches_jhora` (JHora's eight dates, ±1 day) and
`test_dasha_periods_honour_the_ayanamsa`. **439 backend tests pass.**

Files: `astrology/compute_dashas.py`, `routes/astrology.py`, `tools.py`,
`tests/test_golden.py`, `tests/routes_snapshot.json`, `services/api.js`,
`pages/DhasaPage.js`.

---

## 53. Dashboard tiles grouped the way a reading actually goes (owner ask 2026-07-26)

> "Can we club / keep tiles together which should be close to each other as per
> how the experts read it."

### What was wrong

`config/features.js` already carried a `group` field on every feature — and
**nothing consumed it.** The doc-comment claimed it was "for the drawer's section
headings", but the drawer rendered a flat 38-item list and the dashboard rendered
one undifferentiated grid. The actual tile order was an accident of history: the
9 Essentials tiles, then the ~29 advanced ones in the order they happened to get
built. Ephemeris sat next to Bhava; Muhurta was nowhere near the Almanac.

### The grouping

Six sections, ordered as a reading proceeds — cast it, read it, time it, find a
moment to act, then partners and remedies. `FEATURE_GROUPS` in `features.js`; each
feature names one via `group`; labels from `nav.groups.<key>` / `<key>Hint`.

| Section | Tiles |
| --- | --- |
| **Start here** | Birth Chart · Ask · Today |
| **Read the chart** | Bhava · Nakshatra · Strength · Deep-Dive · Sensitive Points · Jaimini · KP · Nadi · Bhrigu · Life Report · Full Report |
| **Timing** | Dhasa · Timeline · Transits · Gochara-phala · Sade Sati · Varshaphal · Tithi Pravesha |
| **Calendar & muhurta** | Fortnight · Month · Almanac · Muhurta · Pancha Pakshi · Chakras · Vedic Clock · Now · Ephemeris |
| **Relationships** | Compatibility · Compare |
| **Remedies & practice** | Remedies · Prashna · Journal · AI History · Learn · Rectify |

Within a section the order is the order you'd reach for them, not alphabetical:
houses before grahas before the special systems; dashas before the transits that
run over them.

### Where it renders

- `groupedFeatures(list)` splits **any already-filtered list** into sections and
  **drops the empty ones** — the caller passes whatever it is rendering, so the
  grouping can never contradict the filter.
- **Dashboard** (`DashboardPage.js`): heading + one-line hint per section.
  Search results stay grouped, so a match appears where it lives when browsing
  rather than in a flat result list.
- **NavDrawer**: the same six sections in the same order, quieter styling. Two
  surfaces now teach one layout.
- **Essentials mode is grouped too** (owner's call). Calendar & Muhurta is empty
  there, so that heading simply isn't drawn.

### The bug the grouping exposed

`.features-grid` used `grid-template-columns: repeat(auto-**fit**, …)`, which
*collapses empty tracks and stretches the survivors*. Invisible while one grid
held 38 tiles; the moment tiles were sectioned, Essentials rendered "Life Report"
as a single full-width slab and Compatibility as a half-width one. Switched to
**`auto-fill`** (both the base rule and the 1024px one) so a tile is the same size
in every section. Trade-off accepted: whitespace to the right of short sections.

### Docs

New FAQ entry `dashboardLayout` (Getting started, en/hi/sa) explaining the six
sections — because a layout that encodes reading order is only useful if someone
says so. README gains a "How the Dashboard is laid out" section.

Tests: 4 new in `features.test.js` — every feature in a declared group,
`groupedFeatures` is order- and content-preserving, empty sections dropped.
**169 frontend tests pass** (the 3 `tokens.test.js` failures are pre-existing:
`styles/Landing.css` from `0085218` uses raw hex instead of tokens).

Verified in the browser at 1400px, 420px and in dark theme, Essentials and
Everything, dashboard and drawer.

Files: `config/features.js`, `config/features.test.js`, `config/help.js`,
`pages/DashboardPage.js`, `components/NavDrawer.js`, `styles/Dashboard.css`,
`styles/NavDrawer.css`, `i18n/locales/{en,hi,sa}.json`, `web/README.md`.

## 54. When the GPU is busy training, every AI reading failed — badly (owner report 2026-07-30)

> "I am using my own GPU for training and when our digest generation or any other
> AI reading is triggered it fails as it does not get the GPU."

### What was actually wrong

Two problems, and the second one hid the first.

**Failure was a return value, not an exception.** Every provider adapter reports
trouble by *returning* a string that starts with `"Error"` —
`llm/providers/ollama.py` returns `"Error from Ollama (gemma4): 500 - ..."`,
Gemini and the OpenAI-shaped ones do the same. Nothing in the backend ever
checked for it (there was not one `startswith("Error")` anywhere). So that string
was the answer:

* `digest.py` had a perfectly good `except Exception → fall back to highlights`
  that **could never fire**, because nothing raised. The error text was emailed
  as the day's narrative.
* every `*-analysis` route returned it as `ai_analysis` **and `_save_reading`
  persisted it into AI history as a reading** you could reopen forever.

**And it never failed fast.** When another process holds the VRAM, Ollama does
not refuse the request — it accepts the connection, lists its models perfectly,
and falls back to CPU or blocks. So the 300s client timeout was the thing that
eventually tripped, once per profile, serially, at 3am. Only the *streaming* path
had any retry (`MAX_STREAM_RETRIES`); the non-streaming `_complete` used by every
reading and every digest had none.

### What shipped

**1. `LLMUnavailable` (`llm/base.py`).** `classify_error_text` sorts a provider's
error string into `capacity` (OOM/VRAM/"requires more system memory" — the GPU is
taken) / `transient` (unreachable, 5xx, 429) / `config` (no API key) / `fatal`,
and `None` for text that is simply not an error. `_complete` raises instead of
returning; so does the streaming path, internally.

> **Trap:** it subclasses `HTTPException`. ~50 route handlers already end with
> `except HTTPException: raise` before their catch-all 500, so the right status
> (503 / 400 / 502) and message reach the client **without editing one handler**.
> A plain `Exception` subclass would have been swallowed and re-raised as
> `500 Internal Server Error` by every single one of them.

> **Trap:** `classify_error_text` requires the `"Error"` *prefix* the adapters
> emit. A reading that merely says "an error of judgement" must not become a 503;
> `classify_failure` is the prefix-less variant, used only on exception messages.

**2. The gate (`llm/gate.py`).** Per-host, for local providers only
(`LOCAL_PROVIDERS` = Ollama + OpenAI-compatible; a hosted API's capacity is not
ours to protect):

* a semaphore, `LOCAL_LLM_CONCURRENCY=1` by default — two readings sharing a
  contended GPU are slower than the same two run back to back;
* a circuit breaker: one capacity failure marks that host out-of-capacity for
  `LOCAL_LLM_COOLDOWN=300s`, so the other 19 profiles of a digest run fail in
  microseconds instead of each discovering the same exhausted GPU over 300s.

> **Trap (reentrancy):** with a semaphore of 1, a guarded method that calls
> another guarded method self-deadlocks. Hence the `_once` split —
> `_chat_once`/`_complete_chat` take the slot, `_chat_once_on`/
> `_complete_chat_once` are the ungated bodies. Don't collapse them.

> **Trap:** the failure→`LLMUnavailable` conversion happens *inside* the
> `gate.slot()` block, so the breaker sees a capacity failure however the
> provider chose to report it (returned string **or** raised exception).

**3. Fallback chain.** `ModelConfig.fallbacks` + `config_chain`. A retryable
failure walks it; a **config** failure does not — a wrong API key must surface,
not be papered over by quietly answering from a model the user didn't pick.
Built in `deps._resolve_cfg` and `digest._digest_cfg`, the two places that can
read the user's stored keys (the LLM layer has no DB), and only ever containing
providers that actually have a key. `OLLAMA_CPU_URL` is appended last for local
primaries — a CPU-only Ollama is slow but never competes for the GPU.

**4. Scheduled digests defer instead of degrading.** `digest.should_defer` →
`{"status":"deferred"}`, and `scheduler._defer` **gives the claim back** (restoring
the *previous* window value, not clearing the field) so a later tick retries.
Bounded by `DIGEST_AI_MAX_DEFERRALS=6` ≈ 1½ h at the 15-minute tick, after which
it sends with highlights only: late beats never. A manual "send test now" never
defers — someone is waiting.

> **Trap:** without the claim rollback the window counts as served and that
> digest is never sent at all. The claim is what makes the scheduler idempotent;
> deferring without releasing it silently drops the day.

**5. It says so.** `_ollama_status` reports `busy` + `retry_after` distinctly
from unavailable (reachable ≠ able to answer), `/health` passes it through, and
Settings › System shows an amber **Busy** pill with a countdown instead of a red
Down that sends the owner debugging a non-problem. Help/FAQ: `aiUnavailable`.

### Zero-code companion (do this too)

`OLLAMA_KEEP_ALIVE=30s` and `OLLAMA_MAX_LOADED_MODELS=1` in the Ollama systemd
drop-in. The default keep-alive is **5 minutes**, so one 3am digest pins several
GB of VRAM for five minutes after it finishes — enough to OOM a training step
that had nothing to do with it.

### Tests

`backend/tests/test_llm_availability.py` (48, DB-free, no network). Pins the
*class* of bug rather than the sites that showed it: parametrized over every
adapter, **no provider error string may be returned as an answer**. Plus the
classification table (including "prose that mentions errors is not an error"),
breaker trip/clear, serialisation, hosted-providers-are-not-gated, chain walking,
`config` never falling back, stream fallback before the first token, no retry
after a token has shipped, and the scheduler's claim-rollback document shape.

> **Trap:** `gate` is a process-wide singleton — the autouse fixture swaps in a
> fresh `LocalLLMGate`, or a tripped breaker leaks into the next test.

Files: `backend/llm/base.py`, `backend/llm/gate.py` (new),
`backend/llm/providers/ollama.py`, `backend/llm_service.py`, `backend/deps.py`,
`backend/digest.py`, `backend/scheduler.py`, `backend/config.py`,
`backend/routes/misc.py`, `backend/tests/test_llm_availability.py` (new),
`frontend/src/pages/SettingsPage.js`, `frontend/src/styles/Settings.css`,
`frontend/src/config/help.js`, `frontend/src/i18n/locales/{en,hi,sa}.json`,
`web/README.md`.

---

## 55. Four reports in one sitting: an audit log that showed nothing, digests that vanished after delivery, delivery timing you couldn't touch, and readings that only ever said nice things (owner report 2026-08-01)

> "I was looking at audit log as admin on my portal and it does not show anything
> since 18th july, even though now 6 users are there and some 39 conversations.
> secondly, should the digest [be] visible in the reading history as well for that
> profile[?] and third the delay in delivering any digest should be configurable
> from config file or settings page. and finally the digests are still monotonous,
> does not cover bad things or others."

### 55.1 The audit log was never an activity log

Not a bug. `admin.audit()` was only ever called from four places — `view_content`,
`suspend`, `unsuspend`, `delete_user` — so a console where nobody had moderated
anybody showed the day §44 shipped and nothing after. Signups, conversations and
digests never touched it. The tab was answering "who did what to whom", and the
question being asked was "what has been happening".

Both now exist, deliberately as two things:

* **Activity** (`/api/admin/activity`, `admin.activity_feed`) is **derived on
  read** from the collections that already hold the data — users, conversations,
  digests, journal, quiz, shares, profiles, plus the audit log itself. Nothing is
  written for it. That is the whole point: it answers for the six users and
  thirty-nine conversations that existed *before* any of this was built, which a
  new log could never have done. Metadata only (titles, kinds, counts) so it stays
  readable without `ADMIN_CONTENT_ACCESS`.
* **Audit** now carries a `category`: `moderation` (unchanged) and a new
  `security` — register, login, login_failed, login_blocked, login_suspended,
  google_signin, logout_all, password_changed, password_reset_requested/completed,
  email_changed, api_token_created/revoked, account_self_deleted,
  admin_console_opened. Filterable by category/action/actor/target/age, with a
  summary line and an empty state that *explains* a quiet log instead of leaving it
  looking broken.

> **Trap:** rows written before the split carry no `category` field at all.
> `category=moderation` matches `{$exists: false}` too, or every pre-split row
> would disappear from the filtered view — which is the exact bug this section is
> about, reintroduced one level down.

Logins arrive far faster than moderation actions, so `admin_audit` is now pruned
on write past `ADMIN_AUDIT_RETENTION_DAYS` (90). `at` is an ISO-8601 string, so
the range compare *is* a date compare; a TTL index would not work on it. The prune
is rate-limited to once an hour because it hangs off the write path.

`login_failed` deliberately does **not** distinguish "no such user" from "wrong
password" — the log must not become an account-existence oracle for whoever ends
up reading it.

### 55.2 The digest you were emailed existed nowhere in the app

An in-app digest was saved (`routes/astrology_ai.py`, `source="daily_digest"`).
The *scheduled* one was computed, mailed and dropped. So the one reading a user
actually reads every morning was the one they could never look back at.

`digest_history.py` — new `digest_readings` collection. Every delivered section,
for every profile the message covered, with its narrative, highlights, cautions,
changes and what it was delivered on.

**Why not `ai_conversations`.** Three profiles on a daily send is ~90 items a
month; in the shared pile they would evict every chat past `AI_HISTORY_MAX` within
weeks. Someone would lose their Ask-Astrologer threads because they subscribed to
a digest. Separate collection ⇒ separate retention (`DIGEST_HISTORY_MAX`, 120), and
nothing a digest does can push out anything a user wrote.

They still read as one list: ids are prefixed `dg_`, and
`GET/DELETE /api/ai/conversations/{id}` fall through to `digest_history` for a
prefixed id, serialising to the same one-turn shape. `useRestoreReading` reopens a
delivered digest on its page with **zero** client-side branching.
`GET /api/ai/conversations?digests=true` merges them in — opt-in, so every
existing caller (dashboard recent-readings, per-profile lists) keeps its exact list
and only the History page asks for the full picture.

Saving happens **after** delivery and can never raise: the message has already
gone out, and failing to file a copy must not turn a successful send into an error
the scheduler retries.

### 55.3 "The delay" was three knobs, none reachable at runtime

`DIGEST_SCHEDULER_INTERVAL_MINUTES` (env, restart), `DIGEST_AI_MAX_DEFERRALS`
(env, restart, and expressed as a *retry count* whose real meaning was 6 × 15 =
**90 minutes** of a digest not arriving), and a per-user `hour` with no minutes.

`runtime_config.py` — env is the default, Mongo is the override, re-read every
tick, editable from **Admin → Settings**. The patience knob is now
`digest_ai_max_delay_minutes`: what an operator sets is the thing they care about,
and the retry count is derived (`max_deferrals`, rounded **up** so a configured
delay is honoured in full). Its default is `DIGEST_AI_MAX_DEFERRALS × interval`,
so an existing deployment keeps exactly the behaviour it had without setting
anything.

The scheduler task now starts **unconditionally** and checks the enable switch
each pass — a runtime-editable switch is useless if the loop that reads it was
never spawned. An idle loop costs one sleeping coroutine.

Per-user minute precision (07:30 rather than 07:00) was offered and not taken;
it remains the obvious next step if "up to one interval late" ever grates.

### 55.4 The digests could not say a day was hard

Two causes, and the prompt was the smaller one.

**Data.** `get_daily_digest` produced structurally the same six lines every day —
panchanga, dasha, Jupiter-from-Moon, retrogrades, ingresses, favourable window.
Nothing in the payload was *capable* of reporting difficulty. `_next_good_window`
filtered to `nature == "good"` only; Rahu Kalam, Yamaganda and Gulika were computed
by `get_panchanga` and never asked for.

Now wired in:

* **`get_gochara_phala`** — it already returned per-graha `tone: good | caution |
  bad` with classical vedha cancellation, and had simply never been given to the
  digest. This is the honest bad news, and it moves day to day.
* **Ashtama Sani** (Saturn 8th from Moon) and **Ardhashtama Sani** (4th) — named,
  where before they were reported in the same neutral tone as any other transit.
  Sade-Sati's own houses (12/1/2) keep their existing line.
* **Vishti (Bhadra) karana**, and the classical trio of periods to keep clear.

**The anti-monotony mechanism is the `scope` tag, not the extra data.** Saturn's
verdict holds for two and a half years; report it every morning as news and every
morning reads identically — which is what "monotonous" actually meant. Each caution
is `{text, scope}`: `standing` (slow grahas — the season you are living in) or
`today` (Sun/Mars/Moon, karana — what is different about this morning). At most
four cautions, of which at most two may be `standing`, so the slow movers can never
crowd out the day-variable signal. The prompt is handed the two groups separately
and told, in as many words, not to announce the backdrop as fresh news.

**Prompt.** Rewritten from "warm, supportive, framed constructively" to honest:
say what is hard as well as what supports them, name the difficulty rather than
softening it to "be mindful", say plainly when nothing is flagged rather than
manufacturing a worry. Classical vocabulary is allowed — Ashtama Sani, vedha,
"gochara: Unfavourable" — but every term must be unpacked in the same sentence.
Guardrails tightened in step: no fated outcomes, nothing about death, illness or
catastrophe, and always something they can actually do.

> Owner's call on tone: *"Honest + practical with the touch of Classical verdicts
> verbatim."*

Rendered in the email (text + HTML) and on both digest pages as their own card
with a warning-tinted left edge — not more bullets under Highlights, because a
hard transit listed among neutral facts reads as another neutral fact.

### Also fixed on the way past

`deps._USER_SCOPED_COLLECTIONS` and `admin.USER_COLLECTIONS` were two
hand-maintained copies of the same map and **had already drifted**: the digest
collections were only ever added to the admin one, so a user who deleted their own
account left their digest recipients and per-profile signals behind. Now one map,
derived.

### Tests

`backend/tests/test_admin_activity.py` (23) and
`backend/tests/test_digest_history.py` (32), both DB-free. The two properties worth
pinning: **pre-split audit rows still appear under the moderation filter**, and
**today's caution always survives the cap** — the second is the entire anti-
monotony fix, and it would regress silently under any change to caution ranking.
Also the route-surface snapshot (3 new routes, 2 changed signatures) and Help/FAQ
`aiDigestHistory` + `digestCautions`.

> **Trap:** `aiDigestHistory` carries no `to:` link. `aiHistory` already resolves
> `/history`, and a second entry claiming the same path makes the match ambiguous —
> `helpAnchorForPath("/history")` returns null and the History page's "?" lands
> nowhere. `help.test.js` catches it.

---

## 56. Tara Bala, Chandra Bala and the Sarvatobhadra chakra in the digests (owner ask 2026-08-02)

> "hey can we used nakshtra and sarvotobhra for our digests. as well, thoughts"

### Why this was the real fix for monotony

§55 tagged each caution `today` or `standing` so a two-and-a-half-year Saturn
transit would stop being announced as fresh news every morning. That stopped the
*backdrop* dominating — but it could not conjure a foreground. Everything personal
a daily card knew still moved slowly: the dasha turns over in months,
Jupiter-from-Moon in a year, Sade-Sati in two and a half. The only day-variable
personal signal was Sun/Mars/Moon gochara.

Measured over fourteen consecutive days, the digest's own `today` cautions barely
moved (one or two, largely the same grahas). Over the same fortnight **Tara Bala
cycled through all nine taras** — Vadha, Mitra, Parama Mitra, Janma, Sampat,
Vipat… a different personal verdict every single day, counted from the reader's
own birth star. It was sitting in `get_nakshatra_profile` already, and the digest
had never asked for it.

### What shipped

* **Tara Bala** — `_tarabala()` / `TARABALA_MEANING` in `engine.py`. In the daily
  card it costs nothing: the day's nakshatra is already in the panchanga block and
  the janma star is now on `get_transits`' `natal.moon` (added there because every
  Moon-referenced count in the tradition starts from it, and callers were rebuilding
  a whole rasi chart to recover one integer). The classical name is **always**
  printed with its meaning — "Vipat" alone is decoration.
* **Tara Bala across a window** — `_tarabala_window()` dates every day of a
  fortnight or month and shortlists the well-starred and the ones to keep light.
  This is the fortnightly/monthly digests' answer to the same problem: those
  readings are built almost entirely from slow material, so consecutive windows
  read alike. A dated list of *this* person's good days is the only genuinely
  day-by-day thing they can offer, and it is inserted at the **front** of the
  support/caution lists so the rationing can't drop it for a transit verdict.
* **Chandra Bala** — the Moon's sign from the natal Moon, changing every ~2¼ days.
  `CHANDRABALA_GOOD/BAD` had been sitting in `engine.py` used by nothing but muhurta.
* **Sarvatobhadra** — `findings` were already toned supportive/stressful per anchor.
  Narrowed to the `janma_nakshatra` and `moon_sign` anchors (birth-weekday and
  tithi-group findings say far less and would eat the four available slots).
* **`supports`** — the structural gap this exposed. `cautions` had no counterpart,
  so a genuinely well-starred day had nowhere to be *stated*; the model had to infer
  good news or invent it. Same `{text, scope}` shape, same rationing, its own card
  above the cautions card and its own email section.

### Traps

> **A Sarvatobhadra occupation is not a daily event.** Ketu sits on a nakshatra
> cell for about six weeks and Saturn far longer. Tagged `today` — as they were in
> the first cut — they take a scarce daily slot every morning for a month and a
> half, recreating the exact monotony the scope tag exists to prevent. `_SBC_SLOW`
> applies the same speed split the gochara layer uses.

> **Two different things in one digest are called *vedha*.** Gochara vedha is a
> graha obstructing another's good result, counted in houses from the Moon. A
> Sarvatobhadra *saamne vedha* is a graha on the cell facing a sensitive point
> across the 9×9 chakra. Left alone the message says "vedha" twice about unrelated
> things and reads as though it repeated itself. `_sbc_entries` names the chakra
> explicitly, and the prompt is told they are not the same.

> **A Maasa Pravesha month opens on the solar ingress**, which can be three weeks
> before the reader opens the digest. `from_date` trims the recommendations to days
> that have not already gone — advice about last Tuesday is noise. Every day is
> still charted; only the shortlists are trimmed.

### The systems disagree, and the prompt has to let them

2026-08-04 on the owner's chart: Tara Bala **Parama Mitra** (best of the nine)
alongside Chandra Bala **8th from the natal Moon** (classically weak). That is
normal — Tara Bala, Chandra Bala, gochara and the chakra are four independent
measures answering slightly different questions. Handed both, a model will either
average them into "a mixed day" (the one reading guaranteed to be useless) or
silently pick one. The prompt now says so explicitly: name what is strong, name
what is not, let them stand together, and say which to act on.

### Cost

Daily digest 20ms → **24ms** (SBC is 2ms; Tara/Chandra Bala are lookups on numbers
already computed). Monthly 40ms → **61ms** for the dated window.

### Not done, deliberately

The **static** half of the nakshatra profile — deity, symbol, theme, naming
syllable. It never changes, so putting it in a daily digest would re-monotonise
precisely what this section de-monotonised: every morning opening with the same
characterisation. It belongs on `/nakshatra`, where it already is.

### Tests

21 added to `test_digest_history.py`. The one that matters:
`test_daily_digest_actually_differs_from_one_day_to_the_next` — ten consecutive
days must produce at least seven distinct taras. That is the acceptance test for
this whole section, and it would fail the moment the day-variable layer regressed.
Plus `test_tarabala_agrees_with_the_nakshatra_page`: two code paths compute this
now, and the digest must not tell someone something different from `/nakshatra`.

## 57. Three dates, three different wrong days (owner reports 2026-08-05/06)

> "in the date it shows 08/05/2006 but underneath it says As of Aug 4, 2026,
> 22:50, why is there a bug, I am in Cary, NC right now"
>
> "also gochara phala shows As of 2026-08-06"
>
> "Pancha Pakshi Sastra still shows Indian data, date and time"

Three reports, one evening, one root cause underneath: **nothing downstream knew
where the reader was standing.** Every layer guessed, and each guessed
differently — so on the same evening the Transits page said Aug 4, Gochara Phala
said Aug 6, and the true answer in Cary was Aug 5.

None of this is visible from India. IST is east of UTC and has never had DST, so
a UTC server is only ever 5.5h behind — never across midnight in the direction
that shows. Every one of these was found only after the owner moved to the US.

### 57.1 A day behind, in the browser

`new Date("2026-08-05")` is *defined* to mean UTC midnight. In EDT that Date is
Aug 4 at 20:00, so `toLocaleDateString` prints "Aug 4". The `22:50` beside it was
a raw string from the backend, unaffected — which is why the two disagreed in the
same pill.

Three pages parsed backend dates that way (`TransitPage`, `DhasaPage`,
`SarvatobhadraPage`); the other twelve already appended `T00:00:00` by hand.
Now one `parseLocalDate` in `utils/format.js`.

The Dhasa one had the teeth: a dasha boundary rendering a day early is the kind
of thing you act on without ever suspecting the display.

### 57.2 A day ahead, on the server

The transit computes dated "now" from `datetime.now()` — the pod's clock — while
**ignoring the `current_tz` the frontend had just sent**, and which they used two
lines later to build the `Place`. Six identical copies of that:
`compute_transits` ×2 (transits, gochara-phala), `compute_reference` ×4 (Kota,
Kaala, Tripataki, Sarvatobhadra).

### 57.3 A day ahead in the browser too

`toISOString()` yields the *UTC* date, already tomorrow after ~20:00 EDT. So the
Almanac opened on tomorrow, the dashboard panchanga read tomorrow, **a journal
entry written at 10pm was filed under tomorrow**, and the printed report claimed
it was generated tomorrow. The Almanac's day-stepper had two UTC errors that
cancelled on ordinary days and would have stopped cancelling across a DST change.

### 57.4 Pancha Pakshi: the wrong *place*, not just the wrong day

The whole timeline was built from a `Place` made of birth details, so sunrise,
day/night length, weekday, paksha, all ten activity periods and the running-window
marker were Shahgarh's. A reader in Cary was told to act between 13:42 and 14:08
— IST.

The system has two halves that belong to different places, and the code treated
them as one:

* the **birth bird** is a constant of the nativity → birth place (already right);
* the **timeline is a clock**, dividing sunrise→sunset *over your own head* → the
  current location. A window you cannot act in is not a timing.

Now split, defaulting to the birth place so nobody who still lives where they
were born sees any change. Verified: Shahgarh sunrise 05:46 / best 13:42–14:08
vs Cary sunrise 06:31 / best 14:43–15:10, same Owl either way.

### The layer that was missing

§40 already stored each user's current location as an **IANA zone** — the right
thing, unused by any of this. Two resolvers now read it:

* `deps.viewer_tz(user_id, explicit, fallback)` → the offset. Request value, then
  the stored zone (DST-correct *at this instant*, not frozen at save time), then
  the birth offset. Answers *what day is it for them*.
* `deps.viewer_place(user_id)` → the full place. Answers *what does the sky do
  over them*, which is what anything sunrise-based needs.

`timezones.now_at_offset` / `today_at_offset` are the one implementation
(`astrology.engine._now_at_tz` is an alias so the compute mixins can reach it),
matching the idiom `compute_digests` and `compute_muhurta` already had right.

`build_chart_context` publishes the reader's date as `ctx["today"]`, which is how
the prompt layer states it **with no timezone plumbing of its own** — before, it
told every model the server's date. `tools.dispatch` injects `current_tz` plus
`current_place/lat/lon` into every handler's kwargs: handlers that care name them,
the rest absorb them in `**_`.

### Not done, deliberately

Three `datetime.now()` calls anchoring coarse windows — a ±37-year Saturn sweep,
Bhrigu life-span markers, the life-timeline range. A day cannot show at that
scale, and widening the signatures buys nothing.

The **horas and choghadiya** have the same latent place bug as Pancha Pakshi
(they divide the same day). Not fixed here, but `dispatch` now carries the place,
so they have somewhere to plug in.

### Tests

21 added across `test_timezones.py` (which already existed for exactly this class
of bug — "born in India, living in the US") and a new `utils/format.test.js`.

The pattern worth reusing: **compare offsets −12 and +14**. Those are 26 hours
apart, so they can never share a calendar day — the assertion holds whatever
timezone CI runs in, which a fixed expected date would not. Any regression to a
server-clock "today" fails outright.

For §57.4 the tests assert both directions of the split: the bird must *not* move
with the viewer, and sunrise, the windows, the weekday and the default day all
must.

## 58. "Jupiter Cancer → Cancer" — the ingress that named the wrong sign (owner reports 2026-08-07)

> "for transit chart, it says Jupiter Cancer → Cancer under Key Upcoming
> Transits and same for Saturn showing same to same which is wrong, and also we
> should moving a month back and forth"

### 58.1 The card that said nothing

`get_transits` asked the engine for the next sign entry and read the sign off the
longitude it returned:

```python
entry_jd, entry_long = drik.next_planet_entry_date(pidx, transit_jd, ...)
to_rasi = int(entry_long // 30) % 12
```

`next_planet_entry_date` returns the longitude **at** the boundary, and its
Lagrange interpolation lands on either side of it. For Jupiter's Gemini→Cancer
entry it returned `89.9999999999771`. `int(89.99… // 30)` is 2 — Gemini. So the
card announced the sign the graha was *leaving* as the sign it was entering, and
read "Gemini → Gemini". On a sweep of 2026, 34 of 114 cards were degenerate this
way; whether one was depended on which side of the boundary the interpolation
happened to fall, which is why it looked intermittent.

The date beside it was right, which is what made the card so quietly useless: it
was a correct date attached to a non-event.

### 58.2 The worse half: a whole class of ingress it could not report

`next_planet_entry_date` always aims at the next sign **forward**. A graha
retrograding a degree inside a sign next re-enters the sign *behind* it — and
that helper cannot express such an event at all. On 2026-11-15 it named Jupiter's
Virgo entry, 2027-11-26, eleven months out, silently stepping over Jupiter's
return to Cancer on 2027-01-25. Not a rounding error: the wrong event.

So the fix is not to round the longitude better. `_next_sign_ingress` samples the
graha's sign once a day and bisects the first change to the hour — the same
method `_planet_sign_spans` has always used for the Sade Sati windows. The sign
is then read from a sample taken *after* the crossing, where it cannot be
ambiguous, and a backward step is simply whichever boundary comes first.

Cross-checked against an independent `_planet_sign_spans` scan at 82 sample dates
across three years: zero disagreements, on both the sign pair and the date.

A retrograde re-entry now says so, on the card (`℞ Retrograde re-entry`) and in
the prompt text ("re-enters (retrograde)"), because "Jupiter enters Cancer" reads
as progress when it is the opposite.

Cost: ~1100 `sidereal_longitude` calls worst case (Saturn holds a sign ~2.5
years), which is under a millisecond — the whole `get_transits` still returns in
the ~10ms it did before.

### 58.3 Moving a month

The ± steppers had minute / hour / day / year, so a reader following a Jupiter
transit had to press Day thirty times or overshoot by a year. Month sits between
them now. `setMonth` overflows — Jan 31 + 1 month is March 3 — so it clamps to
the last day of the intended month.

### Tests

`test_upcoming_ingress_names_the_sign_entered` pins all three: the case that used
to render "Gemini → Gemini", the ordinary forward ingress, and the retrograde
re-entry the old code skipped — sign pair, date, and the `retrograde_reentry`
flag, plus a standing assertion that `from_sign != to_sign`.

## 59. The token guard had been red since the landing page shipped

`styles/tokens.test.js` is the §37 guard that keeps a colour from being spelled
out anywhere but the token layer. It went red on 2026-07-23 with §49's landing
page and stayed that way — three failures nobody was looking at, which is the
failure mode a guard has when it is allowed to stay red: it stops being read at
all, and the next real regression lands silently beside the noise.

Three separate causes.

### 59.1 `--depth` was a false positive

`DhasaPage` sets `--depth`, `--lvl-accent` and `--avatar` in one style object on
each dasha tree row. Two of the three were in the test's runtime allowlist. The
fix is the third name.

### 59.2 The app has *two* token layers, and the test knew about one

`Landing.css` is scoped under `.landing` and deliberately ships its own palette —
that is the point of the file, and it is properly theme-reactive (light base,
`prefers-color-scheme`, and both explicit `data-theme` overrides). Its
declaration blocks are as legitimate a home for a literal as `App.css`'s
`:root`. So it now gets exactly the deal App.css gets: exempt from the
file-wide sweep, and held by its own test to *literals only above the first
rule*. Verified against a canary — an injected `#abcdef` in a rule fails it.

### 59.3 The night sections really were unreachable colour

The rest was genuine. The hero, the practitioner "depth" band and the final CTA
stay night in **both** themes, so their text cannot follow `--ink` — and it had
been written as literals, one set per section. Tokenizing them showed the same
role spelled nine ways: body copy on night was `#efe8d8` in the hero, `#e9e2d2`
in the depth band, `#f4ecdb` in the final CTA, `#f0e6cf` on the chips. Secondary
paragraphs, three more.

That is precisely the drift a token layer exists to prevent, so they collapse to
the four roles the page actually has — `--night-ink`, `-hi`, `-soft`, `-faint` —
at the cost of some colours moving up to 12/255 on a channel. Sub-perceptible,
and the drifted values were never adjacent on screen. Confirmed by diffing
`getComputedStyle` for 26 properties across both themes, before and against
after: every remaining delta is one of those, nothing resolved to a fallback.

Two hues *kept* distinct after that diff caught them: the bloom under the primary
button (`255,135,20`) and the radial wash behind the night sections
(`255,120,40`) are not `--hero-accent` (`255,159,61`), and folding them in moved
a channel by 39. At those alphas that difference is the mood of the hero, so
they are their own tokens and render byte-identical to before.

The three traffic-light dots on the mock reading card moved from inline
`style={{ background: "#ff6a5c" }}` to classes. Inline style is the one place
the stylesheet audit cannot see, which is the whole reason that second test
exists.

## 60. Transits from the arudhas — the join, not the data

> "should we also show Arudha lagnas etc on transit page? also may be provide to
> the ai as part of context wherever transit info is provided"

Both halves were already computed and already in the AI's context — `arudhas`
and `transits` as **separate blocks**. Which meant the model had AL's sign and
Saturn's sign and had to subtract them to notice Saturn was sitting on the
Arudha Lagna. It does that badly. This is the same shape as the §2.4 bindu join
and was fixed the same way: do the arithmetic in code, hand over the answer.

The Lagna is where you stand and the Moon is how it feels; the arudha is how it
**looks** — image, standing, the material face of a matter, and for the Upapada
the marriage. A graha can be doing one thing to the first two and another to the
third, which is the whole reason the frame is worth carrying.

### What is computed, and what deliberately is not

Every transiting graha now carries `house_from_al`, `house_from_ul` and
`house_from_padas` (all twelve). Arudhas are natal points — the transit date
must never move them, which is its own test.

**No good/bad verdict is attached, and that is a decision, not an omission.**
The classical gochara phala and vedha tables are counted *from the Moon*; there
is no equivalent table for the arudhas. So the position is stated, the classical
signification of the house is named where the tradition has one, and the verdict
is left to the reader and the model — the same line already held for the
Tripataki chakra and the uninterpreted special points.

Those significations now live in **one** table in `engine.py`.
`get_arudha_analysis` had them inline; the transit response and the digest would
have been a second and third copy, and the three would have drifted. A test
asserts the natal analysis and the transit payload quote the same object.

### Where it surfaces

* **Transit page**, Everything view only (the same gate the AV Support column
  uses — arudhas are specialist material and an Essentials reader sees none of
  it): `FROM AL` / `FROM UL` columns with a graha *on* an arudha marked, AL and
  UL labelled in their signs on the Gochara kundali behind a toggle, and all
  twelve padas as a 12×9 grid below.
* **The AI, everywhere transits reach it** — `get_transits`, `chart_context`,
  the transit prompt block, the daily digest. The prompt states which frame is
  which and that AL is *not* a second opinion on the Moon's verdict, because a
  model handed four house numbers per graha will otherwise average them.
* **A visible daily-digest line** when Saturn or Jupiter occupies a house from
  AL/UL the tradition reads — one line per graha, AL before UL, the same
  single-line budget the Moon-referenced lines take.

### The bug found on the way

The digest had been rendering **"1th"** and **"2th"** since it shipped.
Sade-Sati's houses are 12, 1 and 2, so two of its three phases printed a broken
ordinal, and the Jupiter-from-Moon line took any house at all. `_ordinal` was
right there in the same file, used by the Chandra Bala lines.

The test pins the *class*: every `\d+(st|nd|rd|th)` in every highlight must equal
what `_ordinal` would write. Worth noting the trap it walked into first — an
assertion looking for the substring `"2th"` passes `"12th"` and fails a correct
line.

## 61. PyJHora 4.8.7 → 5.0: three call sites, and two workarounds that changed status

Upstream shipped one squashed commit (`48e57d2`), tagged `V4.9.3` but declaring
`version = "5.0"` internally. Our fork carries **zero local edits to `src/`**, so
the merge itself was clean — everything below is about what the new engine did to
our call sites and our golden values.

Scope was established before touching anything: an AST scan of every `jhora`
symbol the backend touches — **174 symbols across 5,540 call sites** — checked for
missing names, changed required arguments, removed keyword arguments and arity
breaks. Exactly **two** broke. The rest of the work was numerical, not structural.

### The API breaks

* `ashtottari.get_ashtottari_dhasa_bhukthi` → `get_dhasa_bhukthi` (upstream made
  the name uniform across dasha modules).
* `vimsottari._vimsottari_bhukti` gained a required `place`. Two call sites:
  `compute_dashas.py` and `compute_rectification.py`.

### Two documented workarounds, two different verdicts

The tripwire tests in `test_special_points.py` exist to fire when upstream fixes
a bug we route around. Both fired. **They did not mean the same thing**, and the
difference was only visible by measuring rather than assuming:

```
point          ours    upstream 5.0
Bhava Lagna    0.52'      1.34'
Hora Lagna     1.05'      1.87'
Ghati Lagna    2.63'      3.45'
Pranapada     11.78'     10.52'
```

* **`_kaala_lagna` is KEPT.** Upstream fixed the gross timezone bug (13-16' →
  ~2'), but ours is still consistently ~0.8' closer to JHora. The tripwire was
  rewritten to assert the thing that now justifies the code — *ours stays at
  least as close as the engine's* — instead of asserting a bug that no longer
  exists.
* **`_pranapada_lagna` is RETIRED.** Upstream's rewrite measures better than the
  workaround did, so Pranapada now comes straight from `drik.pranapada_lagna`.

The residual on both sides is the ~2 s sunrise-algorithm difference against
JHora, irreducible here.

### Bhrigu Bindu: a stale constant, not a formula change

5.0 rewrote `bhrigu_bindhu_lagna` to read `sidereal_longitude(jd, const._RAHU)`
directly instead of going through `charts.divisional_chart`. But `const._RAHU` is
bound **once at import** to `swe.TRUE_NODE`; `set_planet_list(…nodes=False)`
computes the node id into a *local* `swe_rahu` for its `planet_list` dict and
never rebinds the module constant. So Bhrigu Bindu averaged a True-node Rahu
against a Mean-node Moon and landed 31' off JHora.

Fixed at the source — `const._RAHU = swe.MEAN_NODE` alongside the existing
`set_planet_list` call — rather than with another bespoke local recompute. That
matters beyond this one point: `drik.sidereal_longitude` derives **Ketu** as
`swe.calc_ut(jd, const._RAHU)`, so the same stale constant was feeding Ketu on
any path not going through `planet_list`.

### The dasha year length — and a wrong turn, corrected in §62

V4.9.0 rerouted every dasha start/end through `drik._get_dhasa_start_jd`, which
walks the Sun's actual transit instead of multiplying by a fixed year length, and
defaults to `DHASA_YEAR_DURATION.JHORA_DEFAULT` (= `TRUE_SIDEREAL_YEAR`).

**That default is correct. This section originally called it a misnomer and
pinned `MEAN_SIDEREAL_YEAR` instead — that was wrong**, and §62 undoes it. The
reasoning failed on provenance: `test_golden`'s Ketu maha of 1976-01-11 looked
like a JHora-verified value and was actually a stale pre-5.0 baseline of our own
output. JHora prints 1976-01-12 10:43:17. Left here rather than rewritten,
because the mistake is the instructive part.

### Verification

597 backend tests green, and `./dev.sh test engine` green — 6,495 of PyJHora's
own tests, the single failure being the conjunction-rounding baseline already
listed in `ENGINE_KNOWN_FAILURES`.

## 62. The Sookshma that was three days out — ayanamsa, year length, solar arc

Reported after the 5.0 deploy: JHora showed Rahu/Rahu/Jupiter/**Sun** running to
2026-09-12; we showed Moon, with Sun having ended 09-09. The owner suspected it
predated the upgrade. It did — 4.8.7 gives byte-identical output — and it took
three attempts to find, two of them wrong. All three are recorded because the
wrong turns are the reusable part.

### Wrong turn 1: the ayanamsa

Switching the profile to Lahiri reproduced 09-12 exactly, which looked conclusive.
It was coincidence. The owner's JHora runs **True Lahiri/Chitrapaksha (Spica
always at the middle of Chitra)** — which is our `TRUE_CITRA`, already the
default. Verified rather than assumed: our `TRUE_CITRA` maps to swe
`SIDM_TRUE_CITRA` and puts Spica at exactly 180.000000; `LAHIRI` puts it at
179.988. The two differ by 0.71' and the gap needed 0.94' of Moon — close enough
to fool a single data point.

### The real bug it uncovered anyway

Switching ayanamsa *appeared* to do nothing on the Dhasa page, because it did
nothing: `get_dashas`, `get_dasha_children` and `get_pancha_pakshi` took no
`ayanamsa` argument at all. `get_dasha_periods` had been fixed for exactly this
once, and its docstring then claimed it was "the one compute in the app that did"
— so the whole class got audited, not just the reported call. Seven other
chart-derived computes forward it correctly and were left alone. Now guarded
structurally (a new compute taking `dob`/`tob` must accept an `ayanamsa`) and
behaviourally (the value must change the answer, not merely be accepted).

Also swept up: `PanchaPakshiAnalysisRequest` had no `ayanamsa` field while the UI
was already sending one, so pydantic dropped it; and `AskAstrologerPage` passed
none to *either* of its calls, which would have left it rendering a True Chitra
chart beside a Lahiri timeline had only the dasha call been fixed.

### Wrong turn 2: the year length

With the ayanamsa cleared, the next suspect was §61's `MEAN_SIDEREAL_YEAR` pin.
The owner's JHora printout settled it — and settled it *against* the pin:

```
JHora     Ketu 1976-01-12 (10:43:17)
true sid       1976-01-12 (10:43:43)   ~26s, all nine boundaries
mean sid       1976-01-11 (18:40:56)   ~16h out, every one
```

**Lesson worth keeping: a golden value only proves agreement with JHora if
someone actually compared it to JHora.** Check provenance before treating one as
an oracle. Also fixed here: our own call into `vimsottari_immediate_children`
omitted `jd`/`place` — harmless pre-5.0, fatal from 5.0, and initially
mis-reported as an upstream bug.

### The actual cause: sub-periods must divide the parent's SOLAR ARC

Maha and Antardasha then matched to under a minute, but Pratyantardasha entered
8h05m late and Sookshma drifted to ~2.8 days. The decisive test needed no
reference to JHora: hand the routine JHora's *own exact* Pratyantardasha span and
check what share each child gets.

**A correction to what was first written here.** The initial diagnosis was that
the children "failed to tile the parent, overrunning its end by ~2.5 days". That
was an inference from the last child's *start* plus a nominal length, never
measured — and it is wrong. The children tile perfectly: they are contiguous and
the last one is clamped to the parent's end. Commit `fca44e8`'s message carries
the same error and cannot be amended now that it is pushed.

What is actually wrong is the *share*. `vimsottari_immediate_children` sizes each
child from the parent's elapsed **time** over a mean year rather than from the
parent's **arc**, and those differ whenever the Sun is off mean speed:

```
parent arc                  129.6000 deg   (0.36 dasha-years)
elapsed                     134.2143 days
/ const.sidereal_year       0.367446 "years"  -> 2.07% too many
```

So every child is handed 2.07% too much arc and the ninth absorbs -11.72%,
coming out 2.78 days (13.8%) short. The rule JHora uses:

* a period of N dasha-years is exactly **N x 360 deg of the Sun's sidereal
  travel** — their 0.36-year Pratyantardasha spans 129.59999 deg;
* children divide that **arc** in the 7:20:6:10:7:18:16:19:17 proportion;
* a boundary is the moment the Sun has covered the cumulative share.

The subtlety is that the Sun runs fastest near January perihelion, so **equal
arcs are not equal spans of time**. A flat pro-rata split was tested too and is
wrong by up to 17h. Dividing the parent's own arc closes on both ends by
construction — `compute_dashas._vimsottari_arc_children`.

Every level of the printout now agrees to under a second: Antardasha
2026-01-12 -> 2028-09-26, Pratyantardasha 2026-06-08 -> 2026-10-20, and all nine
Sookshmas. The reported node reads Sun 2026-09-05 -> 2026-09-12.

Scope: only Vimsottari exposes a drill-down. The other 17 systems are maha-only
(`dhasa_level_index=1`), so they cannot hit the tiling defect — if one ever gains
sub-periods, it needs this treatment.

### Guards

The full JHora chain is pinned, and so is the **arc-share invariant** — each
child must take `weight/120` of its parent's solar arc. That one needs no
external oracle: it fails at 11.72% on the old routine and passes under 1e-6 on
the new one. A contiguity check was tried first and is useless here — it passes
on the buggy output, because the endpoints were always clamped. It must also be
asserted at full JD precision, since a whole day is ~14% of a week-long Sookshma
and swamps the 2% signal. `/health` also
now reports `engine_version` and `default_ayanamsa`, so "which engine and which
ayanamsa is this pod on" is answerable from the portal.

605 backend tests green; engine suite green at 6,495.

## 63. `"rasi": 3, "house": 4` — the two numbers that told the model the wrong house (owner report 2026-09-09)

Asking about the Navamsa, the owner opened "what was sent" and found this in the
D9 payload:

```json
"Sun": { "rasi": 3, "house": 4, "degrees": 0.03, "sign_name": "Cancer" }
```

The Sun is in the **12th** house of that D9 (Navamsa lagna Leo, Sun in Cancer);
the Moon in Aries is in the **9th**, not the 1st. Both numbers in the payload
were wrong as houses because neither was ever meant to be one:

* `rasi` is the **0-based sign index** — Cancer is 3 here and 4 in every book
  the model has read;
* `house` is that index **+ 1** — the 1-based *sign cell* the Kundali component
  draws the planet in. It equals the bhava only for an Aries lagna.

They were introduced for the renderer (`# Convert from 0-based rasi to 1-based
house`, compute_charts.py) and then passed to the LLM untouched, in the seeded
context, in the tool results, and in the annual/transit payloads. Two plausible
numbers, no lagna in sight, and a key literally called `house`: the model read
the sign number as the bhava every time, and no prompt wording was going to beat
that — the fix has to be in the data.

Interestingly the rest of the codebase already had the convention right:
sphutas, sahams, KP bodies, transits and Muntha all compute
`((sign - lagna) % 12) + 1` and call it `house`. Only the chart builders — the
ones with a Kundali to feed — used the name for the sign.

### The fix

`astrology/chart_view.py` — one place that turns a renderer payload into an LLM
payload:

* `chart_positions(lagna, planets)` counts the real whole-sign house from *that
  chart's own* lagna (a varga's houses come off the varga's lagna, not the D1's),
  drops `rasi`/`house`, and returns a `house_system` line naming the rising sign
  so the frame is stated, not inferred;
* `strip_layout_all` for payloads that already carry their own counts — transits
  ship `house_from_lagna`/`_moon`/`_al`/`_ul`, and the sign number was simply
  competing with them.

Applied at every AI boundary: `chart_context` (natal, vargas, transits),
`tools.py` (natal, divisional, transits, Varshaphal, Tithi Pravesha, the pravesha
summary) and `get_horoscope_predictions`, which feeds the compatibility and
compare prompts. REST responses and the frontend chart components keep the
`rasi`/`house` they draw from — nothing there changed.

The prompts stopped printing the misleading numbers too: the natal block said
"Lagna … (House #5)" and "Moon … (Rasi #4)", and the varga one-liner listed bare
signs, leaving the model to count houses itself — which is the arithmetic it had
been getting wrong. Both now carry the counted house. The "what was sent" preview
in Ask (the pre-answer fallback, before the backend's real context arrives) does
the same count in JS so it can't disagree with the payload.

### The sweep (owner: "this is not just D9, it's every D-chart")

Correct, and it was never only the vargas either. Rather than grep, every tool
was dispatched for real and its JSON walked for sign-shaped numbers. That found
the D-charts already fixed (they all share one handler, D2 through D60), and two
things the first pass missed.

**A bare integer `sign` is the same disease under another name — and worse.** It
is 0-based in `special_lagnas`, `upagrahas`, `varnadas`, `sphutas`, `muntha` and
`lagna_sign`, but **1-based in the arudhas**, so there is no rule the model could
learn even if it tried. Every one of those rows already carries `sign_name`, and
most a correctly-counted `house` beside it, so the integer is pure downside.

**The chart of the moment was reading its own houses off the Kundali cells.**
`get_now_chart` returns `calculate_birth_chart`'s `planets` — the renderer's set
— and `_build_now_chart_prompt` printed `(house {info['house']})` from it. With
Scorpio rising it told the model Sun in the 5th when the Sun was in the 10th.
That reading never touches `tools.py`, which is why the tool audit could not see
it; the prompt builders are a second, independent AI boundary.

So the fix moved from per-handler to structural: `sanitize()` deep-cleans every
`tools.dispatch` result, which makes the safe shape the default for tools that
don't exist yet, and the chart-bearing prompt builders (now-chart, Prashna,
Varshaphal, Tithi Pravesha) each count through `chart_positions`.

What deliberately did **not** change: the renderer's own key. Renaming `house`
to `sign_num` at source would make leaks impossible rather than merely caught,
but it lands on 60 call sites across 18 frontend files — every chart page, the
PDF/print path, both Kundali components — with no frontend tests behind it. Not
worth it to fix a leak that is now closed at the boundary and guarded there.

### Guards

`tests/test_llm_chart_shapes.py` pins the owner's own D9 — Sun 12th, Moon 9th,
Saturn with the lagna — then generalises three ways:

* **every tool** (parametrized over `tools.TOOLS`, run for real, payload walked)
  rather than the handful I thought to check — this is the test that will catch
  tool #47;
* **every varga** D2–D60, each planet's house recomputed from that chart's own
  lagna;
* **the prompt surface**: the now-chart and Varshaphal readings are rendered and
  their printed house numbers re-derived from the ascendant they claim to count
  from. Both charts happen to have non-Aries lagnas, so the assertion is not
  vacuous — under the old code they read 5 where the answer is 10.

676 backend tests green.

## 64. Every Saham had been silently empty since the 5.0 upgrade (found while auditing §63)

`get_sahams` was returning this, and had been for as long as PyJHora 5.0 has
been in place:

```json
{"status": "success", "night_birth": false, "sahams": []}
```

Thirty-six sensitive points, none of them computed, reported as a success. The
Sensitive Points page's Sahams panel, the Varshaphal reading's saham lines and
the annual pravesha digests had all quietly lost the whole device — the prompt
even had `or "- (none computed)"` ready, so the readings just stopped mentioning
them and nothing looked broken.

### Cause: an upstream signature change, caught by a fallback and turned into a print

Up to PyJHora **V4.6.0**:

```python
def punya_saham(planet_positions, night_time_birth=False):
```

From **V4.9.3** (so, arriving with the 5.0 upgrade, §61):

```python
def punya_saham(jd_at_dob, place, dhasa_progression_correction=0.0):
```

The saham now casts its own chart and decides day/night itself. All four call
sites still passed the old pair, `(chart, night_flag)` — which the new signature
reads as `(jd, place)`, so `place` came out a bool and the calls died two ways:

```
punya_saham() missing 1 required positional argument: 'place'   # the fn(cht) retry
'bool' object has no attribute 'timezone'                        # place=night_flag
```

Both were caught per-saham, printed to stdout, and skipped. **The `except
TypeError: fn(cht)` fallback is what hid this** — it was written for "a few
sahams take positions only", and it turned a signature change into a debug line
in a log nobody reads. §61 upgraded the engine and re-checked three call sites;
this was a fourth, and it failed in a way that looked like nothing.

### The fix

One `_saham_points(jd, place, table, lagna_sign)` in engine.py, replacing four
copies of the loop, with **no signature fallback** — one contract, and a failure
is a failure. Each rung passes the instant its chart was actually cast for: the
natal JD, the solar-return JD (`next_solar_date(..., years=age+1)`, the same one
`varsha_pravesh` uses), the month-entry JD, the pravesha JD. The hand-rolled
sunrise/sunset comparisons went with it — the engine's own
`is_night_time_birth` decides, so the flag reported is the one the formulas
actually branched on.

### Verified against the formula, not against the old output

Punya by day is Moon − Sun + Lagna. For the owner's chart: 120.75 − 50.00 +
55.06 = 125.81 → **Leo 5.81°**, which is exactly what the engine now returns.

The annual chart is the sharper check, because it catches a wrong *instant* as
well as a wrong formula: the 2026 solar return falls at **01:30**, so Punya must
take the night branch (Sun − Moon + Lagna) → Cancer 19.22°, and the engine
returns Cancer 19.23°. Passing the birth's day/night instead — which is what the
old code was reaching for — puts it in Libra, a whole sign away.

### Guards

`tests/test_sahams.py` — there were **no saham tests at all**, which is how a
whole feature went dark unnoticed. Now: all 36 natal sahams present (the empty
list was the bug), Punya re-derived from the chart's own Moon/Sun/Lagna, every
house re-counted from the lagna, 8 on each annual rung, the night-branch check
above, and `inspect.signature(punya_saham)` pinned to `(jd_at_dob, place, …)` so
the next upstream bump fails here instead of emptying the panel again.

684 backend tests green.

## 65. `house` now means the bhava everywhere — the renderer's key is `sign_num` (owner ask, 2026-09-09)

§63 closed the leak at the AI boundary and said the airtight fix — renaming the
drawing coordinate at source — wasn't worth 60 call sites. The owner overruled
that, correctly: with the key renamed, a leak becomes *impossible* rather than
caught, and the rename immediately turned up two places the caught-at-the-boundary
approach could never have reached.

### The rule, now true everywhere

| key | meaning |
| --- | --- |
| `sign_num` | 1-based sign — the **cell** a Kundali component draws the graha in |
| `house` | the **bhava**, counted whole-sign from that chart's own lagna |

`rasi` (the 0-based twin of `sign_num`) is gone from every chart payload. Charts
that carry no single house — transits, read from the lagna *and* the Moon *and*
the arudhas at once — carry no `house` key at all, only the named counts.

### What the rename found that the boundary fix could not

**The Varshaphal and Tithi Pravesha pages were printing the sign number in a
column headed "House".** Not the AI — the actual UI, for anyone reading their
annual chart. With a Pisces annual lagna the page showed the Sun in the "2nd"
because the Sun is in Taurus, the 2nd *sign*. It reads 3rd now. There was even a
caption under the table explaining the number — "House shown as the sign number
counted from the annual Ascendant" — documenting the bug rather than fixing it.

That is the argument for renaming at source in one line: the boundary fix only
protects consumers you remembered to route through it.

### Scope

Backend producers: natal D1/D9/renderer set, every varga, Bhava Chalit, the
Sudarsana wheels (`lagna_house` → `lagna_sign_num`), transits, all three Tajaka
rungs, the KP horary chart. Every planet dict now also carries its real `house`,
which is what makes the two UI tables above correct for free.

Frontend: both Kundali components (they place by cell, so they read `sign_num`),
PlanetExplorer — which had been counting the house in JS off `p.rasi` and now
just reads `p.house` — plus the four pages that hand-built a `{house: …}` lagna
prop. The Ask "what was sent" preview lost its JS house-counting entirely; the
backend's numbers are now the right ones to show.

`chart_view` follows: `LAYOUT_KEYS` is `("rasi", "sign_num")` — `house` is
deliberately not in it any more — `sanitize` drops `sign_num` (a coordinate is
not a placement, so the model still never sees it), and `sign_index` refuses to
derive a sign from `house`, which is the original bug in mirror image.

### Guards

`tests/test_chart_keys.py` walks every chart-shaped payload we publish — natal,
D2/D9/D10/D60, Varshaphal, Tithi Pravesha, chart of the moment — and asserts
`sign_num` is the sign, `house` is the count from that chart's own lagna, and
`rasi` is gone. Transits get their own: no `house`, and `house_from_lagna` /
`house_from_moon` each re-derived. Bhava Chalit gets its own too, since it is the
one chart where the cell is deliberately *not* the graha's own sign.

### Verified in the browser, not only in tests

Birth chart (D1 grahas in the right cells against JHora's), Transits, Varshaphal,
Tithi Pravesha, Bhava Chalit (Moon drawn in the Cancer cell by cusp, matching the
House Cusps table), Chart of the Moment, and the Sahams panel from §64 — 36 rows
where there were none. No console errors on any page.

699 backend tests green, 181 frontend.

## 66. "Every chart says 1 in the first house" — a stale bundle, and a UI that guessed (owner report 2026-09-09)

The owner opened the app after §65 and saw the numeral **1** in the first house
of every chart, 2 in the second, and so on — house numbers where the rasi number
belongs. His lagna is Taurus, so the first house should read **2**. Crucially:
**F12 fixed it, and a new tab reproduced it.**

### It was not the new code — it was the old code, still running

The rename is a contract change between the frontend and the API, and an old
bundle against the current API is not a crash. It is this:

```js
const lagnaSign = lagna.house;          // old bundle: `house` WAS the sign cell
let n = lagnaSign + visualHouseNum - 1; // new API: a lagna's `house` is 1 (its bhava)
// → n === visualHouseNum, for every cell
```

`1 + v - 1 = v`. Every cell numbered with its own house number, exactly as
reported — and the grahas still land in the right *houses*, because the geometry
already fixes those, so the chart looks almost right. A stale client fails
**plausibly**, which is the same failure mode as §63 one layer out.

### Why a new tab kept the old bundle, and why F12 fixed it

nginx long-caches `/static/` (correct — the filenames are content-hashed) but
sent **no `Cache-Control` for `index.html`**, which is the one file that names
the current hashed bundles. With no explicit header the browser falls back to
heuristic freshness and may reuse it without revalidating — in a new tab, in a
new window, indefinitely. DevTools' "disable cache while open" bypasses exactly
that, which is why F12 "fixed" it and why the fix didn't survive closing it.

Three layers, because one is not enough here:

1. **nginx**: `no-store, no-cache, must-revalidate` on `= /index.html` and
   `= /sw.js`. The SPA rule. (`try_files … /index.html` is an internal redirect,
   so it re-enters location matching and picks this up.)
2. **The service worker**: navigations now `fetch(request, {cache: "reload"})`.
   This matters more than the nginx change for *already-affected* browsers:
   adding a header now cannot reach an index.html a browser is already holding,
   but the SW updates itself and then revalidates the shell on every navigation.
   Cache name bumped to `v2` so the old shell is dropped on activate.
3. **The UI stops guessing.** `getSignForVisualHouse` used to fall back to the
   visual house number when the lagna was missing — inventing precisely the
   wrong-but-plausible numbering this bug shows. New `config/chartPosition.js`
   reads `sign_num`, falls back to `rasi` (unambiguous, and present on
   pre-rename payloads) and otherwise returns **null**; the North Indian chart
   then renders "No chart data" rather than a mislabelled diamond. `house` is
   never a source for it — for a lagna it is always 1, which is the whole bug.

The South Indian chart needs no such guard and doesn't get one: its cells are
fixed to the signs, so without a lagna it loses the Lagna marker and the aspect
lines but stays correct.

### Guards

`config/chartPosition.test.js` — six cases, including the one that matters:
`signNumOf({house: 1, sign_name: "Taurus"})` must be **null**, never 1.

### For anyone still seeing it

A hard reload (Ctrl/Cmd+Shift+R) or clearing site data fixes an affected browser
immediately. After this deploy it cannot recur.

699 backend tests green, 187 frontend (6 new).

---

## §67 Digest narrative — the focused style, behind a runtime switch (SHIPPED 2026-09-09)

The owner's report was that the digest read "a little boring". It did, and one of
the reasons was that some mornings it carried no reading at all.

### The bug underneath it

`qwen3.8-64k` is a thinking model. Ollama's `/api/generate` splits a thinking
model's output into `thinking` and `response`, and `num_predict` caps the **sum**.
The daily prompt was 1,063 words of dense, partly contradictory instruction for a
170-word answer, so the model deliberated until the budget ran out and returned:

```
resp len: 0    think len: 13083    done_reason: length    eval_count: 4096
```

A 200 OK carrying nothing. `_call_ollama` returned that empty string as success,
`digest.py` turned it into `narrative = None` with `_ai_retryable = False`, so
`should_defer` didn't hold it and nothing was logged — the digest shipped as a bare
bullet list. Reproduced on roughly one run in two.

Fixed at source: **one-shot completions now send `think: False`**. These are
single-turn writing tasks; deliberation buys nothing and costs the whole budget.
Same prompt, same model: **7 minutes and nothing → 13 seconds and a full reading.**
`_rejects_think` retries without the key for models that have no thinking mode, and
`_empty_response_error` turns a still-empty 200 into a classified failure (`fatal`,
not transient — retrying deliberates identically, so the digest should degrade to
highlights now rather than 90 minutes late). Scoped to `_call_ollama`; the chat and
streaming paths are untouched.

### Why the prose was flat

Four causes, and the fix for each:

1. **Constraint overload.** 8 hard "do NOT"s plus a 9-phrase ban list. Forbidding
   "lean into" does not produce voice, it produces the next-most-generic verb, and
   every rule spent on what not to write is capacity not spent on having something
   to say. The ban list is gone; a demand for specificity replaces it.
2. **Cover-everything.** Naming six factors in 170 words buys one clause each — a
   list wearing prose. Both observed runs put supports in paragraph 1, cautions in
   paragraph 2 and timing in paragraph 3: the shape of the *data*, every morning.
   The focused prompt leads on ONE signal and gives it half the note.
3. **No material to be specific with.** The prompt got the engine's pre-cooked
   summary strings and nothing else. `transits.natal` held only lagna and Moon, so
   a reading knew "Rahu Mahadasha, Venus Bhukti" but not where Venus sat or what it
   ruled — and could therefore never name *which area of life* a day touched.
4. **No memory.** `_diff_signals` fires on four coarse signals, so `changes` is
   empty most mornings, while every past narrative sat unused in `digest_readings`.

### What shipped

- **Natal placements in the transit payload** (`compute_transits.py`): every graha's
  birth `house`, `sign_name`, nakshatra, retrograde flag and `owns_houses` (whole-sign
  lordship counted from the natal Lagna). One `rasi_chart` call that was already being
  made. Follows the position contract — plain `house` because a natal placement has
  exactly one reference, and `sanitize` strips `sign_num` on the way to the model, so
  **every AI transit answer gained the natal chart too**, not just the digest.
- **`_build_daily_digest_focused_prompt` / `_build_period_digest_focused_prompt`**
  (626 and 571 words, vs 1,063). Lead on one signal; the dasha lords rendered as
  placements (`_natal_line`: "Venus sits in your 10th house and rules your 11th and
  4th"); `_digest_angle` rotates one of four honest openings, keyed off the date so
  a re-read is identical but consecutive mornings differ.
- **Continuity**: `digest_history.last_narrative` feeds the last note back with
  "do not repeat this". `exclude_date` matches the window label rather than ordering,
  because a period digest's `date` is a "start → end" string that does not sort.
- **The runtime switch**: `digest_narrative_style` in `runtime_config.FIELDS` with a
  new `_one_of` coercer, `DIGEST_NARRATIVE_STYLE` as the deployed default (`focused`),
  and a select in Admin › Settings whose options come from the API (`narrative_styles`)
  so a third style needs no frontend change. Both prompts stay in the tree; reverting
  the whole deployment is one click. Style is resolved **once per send** so every
  profile in a combined message shares one voice, and the route resolves it from the
  same place so the page and the inbox never disagree.
- **Email**: the focused shape drops the supports/cautions/highlights bullets — the
  narrative is written *from* those, so printing them underneath said the day three
  times — and keeps a short `_glance_lines` "At a glance" built from structured fields
  (times, dates, ingresses), never by re-parsing the highlight strings. `_is_focused`
  falls back to the full lists when a narrative is missing, so a failed reading never
  produces an empty email.

### Traps found on the way

- **`{paksha} {tithi.name}` printed "Krishna Krishna Trayodashi"** — the tithi name
  already carries its paksha. Present in the classic prompt since it was written;
  fixed in both.
- **The classic period prompt asked the model to "name the actual dates" while being
  handed only the counts** ("1 well-starred"). It could not, so it either omitted the
  most actionable line in the briefing or invented one. `_fmt_period_days` joins
  `tarabala.best` (bare dates) to `tarabala.days` (which holds the tara) →
  "2026-09-10 (Parama Mitra)".
- **The digest recommended and forbade the same 90 minutes.** Choghadiya and the
  Rahu Kalam / Yamaganda / Gulika trio are independent eighths of the same daylight,
  so an Amrit window can sit inside Yamaganda. `action_window.conflicts` now names
  the collision; the glance prints "(overlaps Yamaganda)" and the prompt is told to
  recommend the hour only with that said. **Deliberately not resolved** — which
  division takes precedence is genuinely disputed, and picking a winner here would
  quietly override the Muhurta page's own answer. Left as an open question for the
  owner.
- **Word counts are advisory to a model.** The same prompt returned 234, 337 and 395
  words on three consecutive days. Replaced with a structural limit — "exactly three
  paragraphs, at most four sentences each" — which is countable while writing and
  actually binds: 153–218 words across four runs.
- **Markdown reached the email as literal asterisks.** The page renders the narrative
  through ReactMarkdown, the email escaped and wrapped it. `_inline_md` renders `**b**`
  and `*i*` *after* escaping, so nothing in a narrative can inject markup.

### Tests

728 backend (22 new, all DB- and LLM-free), 187 frontend. New coverage: the empty-200
detection and its classification, `think: False` on the one-shot path, the natal
placements pinned by golden value for chart 1 (Taurus lagna → Venus rules the 1st and
6th, nodes rule nothing) and asserted not to move with the transit date, the AI-visible
payload keeping `house`/`owns_houses` while losing `sign_num`, both email shapes, the
narrative-less fallback, the angle rotation's stability-per-date, the style knob's
rejection of a bad value, and the window-overlap detection.

FAQ: `digestWindowOverlap` (why an hour is recommended and warned about) and
`digestReadingShape` (why the reading and the email look different).

## 67. "The 9th house is ruled by Jupiter" — it isn't, and we never said who did (owner report 2026-09-09)

A Life Report chapter on Dharma & Purpose told the owner:

> The 9th house of fortune and dharma is ruled by Jupiter, which is placed in the
> 12th house in Aries. … Ketu in the 12th house, conjunct your 9th lord, Jupiter.

Every clause except the lordship is right. Jupiter *is* in the 12th in Aries,
Ketu *is* there with it. But the lagna is Taurus, so the 9th is **Capricorn** and
its lord is **Saturn** (sitting in the 3rd); Jupiter rules the **8th and 11th**.
Confirmed against `get_friendships`. The chapter then reasoned about dharma from
the wrong ruler — a wrong premise, dressed in correct detail.

### Why the model made it up

Because we made the true answer easy to miss and the false one easy to reach.
Jupiter is the *natural karaka* of dharma and the 9th; in the corpus every model
has read, "Jupiter" and "9th house" sit in the same sentence constantly. The real
lordships were in the context — as `- L9 in H3 (Saturn)`, in shorthand, at the
bottom of a block that opens with twenty yoga definitions. Correct data, beaten
by a strong prior. Same shape as §63: the fix is in the data, not in a sterner
instruction.

### The fix

`house_rulers` is now seeded **unconditionally** — it is fixed by the sign on
each house, so it costs one line and no compute call, and it must not be
switchable off. Rendered early, in prose, and closed with a correction built from
this chart:

```
House rulers in THIS chart — the sign standing on a house fixes its lord:
1st Taurus: Venus · … · 9th Capricorn: Saturn · 10th Aquarius: Saturn · 11th Pisces: Jupiter · 12th Aries: Mars
Take a house's lord from that list, never from a planet's natural karaka-ship.
Jupiter is the natural karaka of dharma and wisdom, but the 9th lord HERE is
Saturn (the 9th is Capricorn), and Jupiter rules the 8th and 11th.
```

That last sentence is generated per chart, so it contradicts the specific wrong
answer instead of warning in the abstract. The friendships block also stopped
speaking in shorthand: `- L9 in H3 (Saturn)` → `- 9th lord is Saturn, in the 3rd`.

**A bug caught while building it, worth recording:** the first version read
`lagna["sign_num"]` and produced an Aries table for every chart — because the
LLM-facing lagna has had `sign_num` stripped (§65). It now resolves the sign by
name via `sign_index`. Pinned by a test, since an Aries table is wrong in a way
that looks plausible for exactly one lagna in twelve.

### The other half of the report was right

The owner also questioned "Saturn will move into your 12th house, conjunct your
natal Jupiter and Ketu". That one stands: Saturn is in Pisces (11th) and enters
Aries — the 12th — on **2027-06-03**, where natal Jupiter (Aries 22.86°) and Ketu
(Aries 17.54°) sit, so it does transit over both. "Conjunct" for a transiting
graha crossing a natal point is ordinary usage; only the phrasing invites reading
it as two natal planets.

### Guards

`tests/test_house_rulers.py` — the seeded rulers must equal `get_friendships`'
independently computed lordships, they survive every section being switched off,
the rendered prompt names Saturn as the 9th lord and carries the karaka
correction, and `_house_rulers` follows the lagna rather than defaulting to Aries.

704 backend tests green.

---

## 68. What's next — a survey of the whole repo, and the seven things worth building (owner ask 2026-09-09)

> *"please take a look at this project and suggest what can be improved or new feature added.
> Also tell me if anything else left from past"*

Everything below is **proposed, not built**. Unchecked items carry 🔴 per the legend at the top.

### 68.0 First: what was actually left over from the past

**Nothing structural.** Every checkbox in this file and in `improvements-2026-07.md` is ticked —
0 unchecked of either. Five 🔴 spot-markers had survived in §26, and all five were stale: §26.0
solved the Tithi Ashtottari anchor on 2026-07-13 and says so in its own opening line
("§26.1 / §26.5 / §26.6 / §26.6b below are SUPERSEDED"), while §26.8's heading already read
*"Superseded questions (now answered)"*. In particular `antardhasa_option` — the last one marked
**OPEN** — was answered by §26.0 step 4 (**option 3**, the next lord after the parent, verified
against both JHora charts). The markers were flipped to ✅ in this pass so the legend means what it
says again: **the only 🔴 left in the file are the §68 items below.**

Three small threads are genuinely still loose. None blocks anything:

| thread | where | state |
|---|---|---|
| Shared primitives not adopted everywhere | §2 | **1 of 51** pages imports `<Button>`; **186** `style={{…}}` literals remain under `pages/`. Filed as "incremental" on 2026-06-28 and never swept. Cosmetic debt, no user-visible defect. |
| i18n leftovers | §5 | Kendra-Trikona raja yoga labels, panchanga limb values and Ashtakoot koota names stay English **by design** (owner decision 2026-07-19). Still undecided: the upstream `म्रृगशीर्षा` typo in `list_values_hi.txt` (unreported to PyJHora), and whether new-page UI strings stay English-only. |
| Gemini **native** tool-calling | line ~785 | The converters are unit-tested against the verified v1beta REST shape, but the **live round-trip has still never been run** — §50 verified Gemini *availability* in-browser, which is a different thing. One real key and one tool-using question closes it. |

### 68.1 (P0) ✅ The claim checker — stop shipping the §63/§64/§65/§67 bug class

- [x] **Validate the model's factual claims against the computed chart before the reading is shown.**
      SHIPPED 2026-09-10 — see **§69** for what was built, the runtime switch, the admin report and
      the fourteen false-positive shapes that only a live model produced.

Four of the last five sections in this file are the same failure wearing different clothes:

| § | what the model said | what was true |
|---|---|---|
| 63 | read `"rasi": 3, "house": 4` as a house | it was a drawing cell |
| 64 | reasoned over Sahams | every Saham had been empty since 5.0 |
| 65 | — | `house` and `sign_num` meant different things per payload |
| 67 | "the 9th house is ruled by Jupiter" | the 9th is Capricorn; Saturn rules it |

Every one was **caught by the owner, in a finished reading, after shipping**, and every fix was a
better *prompt*. That is a losing trade: the prompt now carries a per-chart correction naming
Saturn, which helps this chart and no other class of error.

The mechanical version: between generation and display, extract the checkable assertions —
`<planet> is in the Nth house`, `<planet> is in <sign>`, `the Nth lord is <planet>`, `<planet> is
retrograde / combust / exalted / debilitated`, `<planet> is in <nakshatra>` — and test each against
the already-computed chart. A contradiction gets struck or regenerated, and **logged with a rate the
admin console can show**. The extraction can be a regex pass over a small closed vocabulary (28
grahas/lagnas × 12 houses × 12 signs is a tiny space) before it ever needs an LLM.

`tests/test_house_rulers.py` is the prototype of the other half — but it guards **one fact for one
chart**. Generalize it to a **golden-prompt suite**: for ~6 fixed charts spanning all twelve lagnas,
assert the *rendered* prompt carries the right lordships and placements. §67's own build log records
a bug that produced an Aries table for every chart — wrong-looking-plausible for exactly one lagna in
twelve, and structurally invisible to a single-chart test.

### 68.2 (P1) ✅ CI — 747 tests that only run when somebody types `./dev.sh test` — SHIPPED 2026-10-06 (§80)

- [x] **Add `.github/workflows/` — there is no `.github/` directory in the repo at all.** → `web-ci.yml` (§80)

`pytest tests/ --collect-only` reports **747** backend tests today (§67 counted 704). Plus 15
frontend suites, `prettier --check`, the `routes_snapshot.json` guard, and `styles/tokens.test.js`.
All of it fires only on demand, on one machine. The workflow is an afternoon and is permanently
cheap; `./dev.sh test engine` (PyJHora's own ~8,000) can be a separate, slower, manual job.

### 68.3 (P1) ✅ The frontend has never rendered a page in a test — SHIPPED 2026-10-06 (§80)

- [x] **Add `@testing-library/react` + a mount-every-page smoke harness.** → done without the dependency: React 18 `createRoot` + `act` (§80)

All 15 frontend test files test **pure config/util modules** — `format`, `returnTo`, `features`,
`theme`, `tokens`, `localizeName`. `@testing-library` is not even a devDependency, so no component
has ever been mounted. That is precisely the blind spot §66 fell into ("every chart says 1 in the
first house" — a stale bundle plus a renderer *guessing* which key held the position) and §65's
`sign_num` rename lived in.

Two pieces:
- one shared harness that mounts each of the **51** pages against a stubbed API and asserts it
  neither throws nor renders an error banner — cheap, and it catches import-time and null-payload
  breakage across the whole surface;
- a chart-renderer test that asserts a known chart's planets land in the **right cells** of both
  chart styles. That one test is the guard §65/§66 wanted.

### 68.4 (P1) ✅ 406 KB gzipped before the first chart draws — **see §74**

- [x] **Route-level `React.lazy` + a lazy MapPicker.** SHIPPED 2026-09-10 — 487 KB → 166 KB gzipped
      on the initial load, and it turned up a service worker whose navigation handler had never run
      (offline could not open the app at all). See **§74**.

Measured on the current build: `main.*.js` is **1,672,219 bytes raw / 415,961 gzipped**, and
[`App.js`](frontend/src/App.js) statically imports **all 51 pages** — there is not one `React.lazy`
in the app. Confirmed riding along in that main chunk: `leaflet` + `react-leaflet` (used by exactly
one dialog, `components/MapPicker.js`), `micromark`/`react-markdown` (32 pages, none of them the
dashboard), `i18next`, and every page a signed-in user will never open. For a mobile-first PWA on
Indian mobile data that is the single most expensive thing the app does before it shows anything.

Credit where due: `jspdf` and `html2canvas` are **already** dynamically imported
(`utils/exportChart.js`, `utils/exportConversation.js`) — that is the 400 KB chunk, correctly
deferred. This is the same trick, applied to routes.

### 68.5 (P1) ✅ Event alerts — the hole in the notification layer

- [x] **A per-user forward calendar of chart events, delivered on the crossing.**
      SHIPPED 2026-09-10 — see **§70**, which also fixes lunar eclipses never having worked.

`scheduler.py` sends **digests and nothing else**. Nothing in the app ever tells you:

- your **Mahadasha/Bhukti changes** on <date>;
- **Saturn enters your 12th** on 2027-06-03 (§67 computed exactly this, in passing, to answer a
  question — and then threw it away);
- **Sade Sati** phase two begins;
- **Mercury stations retrograde in your 10th**;
- a **transit hits a natal sensitive point** or crosses an arudha (§60 already joins those).

Every one of those computes exists — `get_life_timeline`, `get_transits`, `get_dashas`, Sade Sati,
the ingress scanner. What is missing is the thin part: precompute the next N months of thresholds
per profile, store them, and fire the existing email/push path when one is crossed. It reuses the
digest delivery, the notification prefs UI, the scheduler claim logic and the viewer-timezone layer
(§57) wholesale. **Highest value per unit of work on this list.**

### 68.6 (P2) ✅ Muhurta that knows whose muhurta it is — **see §71**

- [x] **Score muhurta windows against the querent's chart, not only the Panchanga.**

`get_muhurta` already scans a date range and returns ranked `best_windows` — so the *reverse search*
exists. But its own docstring says it plainly: **"Location-driven (not birth-chart bound)"**. It
scores nakshatra/vaara/tithi/yoga plus Abhijit and the benefic horas, and stops there. Two people in
the same city get the identical answer.

The personal half is already written and running elsewhere: **Tara Bala and Chandra Bala** from the
janma nakshatra went into the digests in §56. Feed the same window through those, plus the running
dasha lord's disposition and lagna shuddhi from the natal chart, and a generic almanac becomes a
personal one. Both halves exist; this is the join.

*(Noted while reading it: the no-coordinates fallback is hard-coded to Chennai — `lat, lon =
13.0827, 80.2707`. Harmless given the location layer always supplies a place now, but it should
probably fail loudly rather than silently answer for someone else's city.)*

### 68.7 (P2) ✅ Close the loop on predictions — **see §72**

- [x] **"Did this land?" on saved readings, linked to the journal.**

The app has unified AI history (§17), a journal (`journal.py`) and a life timeline — and **no thread
connecting a reading to what actually happened**. Add an outcome control on a saved reading, let it
attach a journal entry, and feed confirmed outcomes back into later prompts ("in the previous
Jupiter/Saturn period the user reported …").

Two payoffs, and the second is the real one: it is a feature nobody else ships, **and** it is the
only genuine evaluation signal this project would have for all the prompt work in §51–§67 and §68.1.

### 68.8 (P3) 🟡 Smaller things found in the same pass — **four of five done, see §73**

- [x] **The RAG corpus is 21 lines.** SHIPPED 2026-09-10 — 315 passages, 246 of them real cited
      verses of the 1885 Brihat Jataka, plus an importer. See **§73**.
- [x] **Accessibility.** SHIPPED 2026-09-10 — `<main>` on 41 pages, a skip link, the chart read
      aloud, drawer/tab keyboard behaviour, and a lint guard. See **§73**.
- [x] **`react-icons` is a dependency imported by zero files** (all 75 icon consumers use
      `lucide-react`). Dropped 2026-09-10.
- [ ] **`react-scripts` 5.0.1 is unmaintained.** A Vite migration would also make §68.4 nearly free
      — though §68.4 is now done on CRA (§74), so that is no longer a reason to take it on.
      Optional, and a bigger bite than it looks. **Deliberately left open** — asked and answered
      2026-09-10: it touches the build, the service worker, `REACT_APP_*` → `import.meta.env`, 21
      test suites and the PWA setup, and §68.3 means no component test would catch the regression.
- [x] **Offline is shell-only.** SHIPPED 2026-09-10 — the responses are cached now, not just the
      shell. See **§73**.

### 68.9 Recommendation

If two: **§68.5 event alerts** for what a user actually feels, and **§68.1 the claim checker** for
what keeps biting. §68.2 CI is the cheapest thing on the list and should probably just happen.

> **§68.1 is done — see §69; §68.5 — see §70; §68.6 — see §71; §68.7 — see §72; §68.8 — see §73;
> §68.4 — see §74.** §68.2 (CI) and §68.3 (the frontend has never rendered a page in a test) are
> still open, and so is the Vite migration inside §68.8 — though §74 shipped the code splitting that
> was its main draw.

---

## 69. The claim checker — every reading is checked against its own chart (§68.1) — ✅ SHIPPED 2026-09-10

> *"lets work on 68.1"* — plus, mid-build: *"I should be able to disable or enable this
> capability through .env or admin console"* and *"create a report for admin to verify and fix it
> later through fixing the code or prompt"*.

§63, §64, §65 and §67 were one bug wearing four coats: the model asserted something the chart
contradicts, **the owner caught it in a finished reading**, and the fix was a better prompt. §67's
prompt now names Saturn as the 9th lord — which helps that chart and no other. This is the
mechanical version.

### What it does

Between generation and display, `claim_check.py` extracts the checkable assertions from the finished
text — `<planet> in the Nth house`, `<planet> in <sign>`, `the Nth lord is <planet>`, `the Nth house
is <sign>`, `<planet> in <nakshatra>`, exalted/debilitated, retrograde/combust — and tests each
against the context **the model was given**. So a contradiction is genuinely internal: it denied
something it had been told, in the same prompt.

Facts need no new compute. `planetary_positions` carries house/sign/nakshatra, `house_rulers` is
seeded unconditionally (§67), dignity is derived from the sign via `EXALTATION_SIGN`, and
combust/retrograde come from `conditions.flagged`.

On a contradiction, in the default mode: **re-ask once**, naming the wrong sentence and the right
fact, and keep the retry **only if it comes back with strictly fewer** contradictions — a model
having a bad day can answer worse the second time, and trading a known set of errors for a larger
unknown one is not an improvement. Whatever survives is **annotated** under the reading, prose
untouched. The very first live question regenerated and came back correct; the reader never saw the
slip.

### The switch (owner ask)

`CLAIM_CHECK_MODE` in `.env` sets the default; the admin console overrides it at runtime through the
existing `runtime_config` document, exactly like `digest_narrative_style`.

| mode | what happens |
|---|---|
| `verify` (default) | check → regenerate once → annotate what survives |
| `annotate` | check → annotate. No second call, so no extra tokens or latency |
| `log` | check → record for the admin report; the reader sees nothing |
| `off` | no checking at all |

`tests/test_claim_reports.py` pins that `runtime_config.CLAIM_CHECK_MODES` and `claim_check.MODES`
agree — two lists that must agree is the §52 failure, and a dead option in a dropdown is how it
shows up.

### The report (owner ask)

Two collections, for two different questions:

- **`claim_check_stats`** — one counter document per UTC day, written for *every* checked reading
  including the clean ones. A contradiction count with no denominator says nothing.
- **`claim_checks`** — the work queue: one row per reading that still contradicted after the retry,
  carrying a triage state (`open` → `fixed` / `false_positive` / `wont_fix`) and a **verdict** naming
  what was at fault: `prompt`, `code`, `model` or `checker`.

The verdict is the point. A run of `code` verdicts means a payload is lying to the model again —
which is what §63/§64/§65 each turned out to be. A run of `checker` verdicts means these rules need
tuning, not the app. Console: Admin → **Claim checks** (summary, kind/model breakdown, queue with an
inline triage form). Evidence quotes one person's chart, so they are redacted to bare claim kinds
without `ADMIN_CONTENT_ACCESS`, and reading them is audit-logged; the rate and the triage work
either way.

**Two rates, deliberately.** `flagged_rate` counts the **first** answer — how often the model
contradicts its own chart, the number prompt work has to move. `unresolved_rate` counts what reached
a reader. Counting only survivors would have reported a flawless 0% for a model that gets it wrong
every time and is rescued every time — which is exactly what the first live run did.

### Where it runs

`/ask` (both modes), `/ask/stream`, `/predict`, single Life Report chapters and the background Life
Report job. **Streaming cannot regenerate** — the reader has already watched the first answer arrive
word by word — so `guard()` with no `regenerate` callable degrades `verify` to `annotate`, and the
correction is streamed as the answer's last tokens, which is also what gets persisted. Reopening the
thread from history still shows it. The tool loop is annotated, never regenerated: its answer is
assembled from a conversation, not from one prompt, so there is nothing single to re-ask.

The retry's tokens are deliberately **not** added to `usage` — that number is shown to the reader as
the cost of their answer, and they did not ask for the model to be wrong the first time. It is
counted in the admin report instead, where the cost of the checker is the thing being measured.

### A false alarm is worse than a miss

A contradiction costs a regeneration and puts a warning under someone's reading, so every rule
refuses to guess. Sentences that change the frame of reference — a varga, a transit, an annual
chart, "from the Moon", a hypothetical, a generic textbook statement — are skipped outright rather
than checked against D1 facts they were never about.

### The traps — all found by running it against a live model, none by reasoning

The rules were tuned over ~20 real readings from `gemma4:12b` on the owner's chart. Every one of
these produced a **false** contradiction first:

| what the model wrote | what the naive rule made of it |
|---|---|
| `the 1st Lord (Venus) and 2nd Lord (Mercury) are both placed in the 1st house` | "Venus is in the 2nd house" |
| `Jupiter (11th Lord) and Ketu are in the 12th house` | "the 11th lord is Ketu" — the consumed lord word was still in the next gap |
| `Mercury (2nd & 5th lord)` / `Jupiter is the 8th and 11th lord` | a placement in the 2nd / the 8th — the lord word sat behind a *list* of ordinals |
| `Saturn is the 9th (fortune) and 10th (career) lord` | a placement in the 9th — a gloss sat between the ordinals and the lord word |
| `Venus is the Lagna Lord (1st)` | "the 1st lord is Lagna" — the Lagna is not a graha and rules nothing |
| `are in Kendra houses (1st, 10th, 11th)` | Venus in the 10th *and* the 11th — later list items bound to a subject the first had refused |
| `As the 4th lord … in the 1st, the Sun …` | "the 1st lord is Sun" — a later house stole the pending slot |
| `your 6th lord in the 1st` | "Rahu is in the 1st" — the unnamed lord is the subject, not the planet before it |
| `the Rahu Mahadasha and the Debilitated 7th Lord` | "the 7th lord is Rahu" — the dignity word between them hid the distance |
| `the Taurus Lagna, the Leo Moon` | "the Lagna is in Leo" — the sign bound backwards instead of forwards |
| `Your Lagna Lord (Venus), the 9th/10th Lord (Saturn)` | "the 9th lord is Venus" — the bridge stepped over a *closing* bracket |
| `The 1st lord is Mars, and the 1st house is Aries` | "Mars is in the 1st" — a comma-plus-conjunction starts a new clause |
| `Jupiter gives good results in the 5th house` | "Jupiter is in the 5th" — a textbook aside, not a claim |
| `in the first half of 2027` | a placement in the 1st |

The general lessons, worth more than the list:

- **A relation binds to the nearest anchor, not to the sentence's subject.** "Jupiter, lord of the
  8th and 11th, aspects the 4th house" must not make Jupiter the 4th lord.
- **A subject inside parentheses is an aside.** No placement claim may cross a `)`. This costs a few
  true claims and removes a whole family of false ones.
- **The gap gets two tests, not one**: no blocker anywhere in it (a negation, an aspect, a
  comparison, a verb like *gives*/*indicates*), and the last three words must all be pure connector.
  Free prose may sit further back ("Saturn, the karaka of longevity, is in the 3rd"); a live verb
  immediately before the number may not.
- **Nakshatra spellings are a family, not a list.** Enumerating variants kept missing one
  (`Satabhisha`, `Dhanishtha`, `Poorva`); making each letter tolerant — optional aspiration, doubled
  vowels — covers the family. A name we cannot parse is a claim we do not check: a *silent* hole.
- **`conditions` is toggleable, so `flags is None` must not mean "no flags"** — or every combust
  claim is contradicted for free the moment someone switches a section off. Retrogression is checked
  only for the five tara-grahas: Rahu and Ketu are Mean nodes and thus deliberately unflagged, and
  checking a Rahu claim against that manufactures a contradiction out of a convention.

### Tests (954 backend, up from 768)

- `tests/test_claim_check.py` — the truth table against an independent compute; a precision corpus
  where every line is true-or-neutral for CHART1 and **none** may be flagged, including all fourteen
  live sentences above; recall for every claim kind; the four historical slips verbatim; and the
  guard's four modes, including *a worse retry is discarded* and *a failed retry still annotates*.
- `tests/test_golden_prompts.py` — **the golden-prompt suite §68.1 asked for**. One date, twelve
  birth times, one per ascending sign. For each: the ruler table matches `get_friendships`, the
  rendered prompt states every lordship in English, every planet's house is the whole-sign count
  from *that* chart's lagna, a reading built from the true facts passes (~30 claims each, ~360 across
  the sweep), and **a reading written for the next lagna is caught**. That last one is the
  Aries-table bug generalized: wrong-looking-plausible for exactly one lagna in twelve, and
  structurally invisible to a single-chart test.
- `tests/test_claim_reports.py` — the env default, the bad-value fallback, `off` reachable from the
  env, the two-list agreement, and that recording never raises without a database (it runs on the
  path about to return a real answer).

### Verified in the browser, not only in tests

Real Ollama calls on the owner's chart. The first question regenerated and returned correct. With
the mode switched to `annotate` from the console, a fact-dense question produced 4 contradictions out
of 39 checkable claims, the correction block rendered under the answer, and it was still there on
reopening the thread from history. The admin console showed the rate, the kind breakdown and the
queue; a triage to `fixed` / `prompt` moved "still open" from 1 to 0. After the rule fixes above,
**six consecutive live readings came back with zero false positives** while the checker still tested
845 claims across 20 readings.

### Not done, deliberately

- **The annotation is English-only.** It is app chrome generated in the backend and embedded in the
  answer text, like the digests' rule-based highlights. Localizing it means either rendering it in
  the frontend (and losing it from the saved text) or translating in the prompt layer; neither is
  worth doing before someone asks.
- **Digests, chakra readings and the other `analyze_*` paths are not checked.** Their payloads are
  not natal chart contexts, so `build_facts` has nothing to work with. Adding them means giving each
  its own fact table, which is a separate piece of work.
- **No LLM is used to extract claims.** The vocabulary is 9 grahas × 12 houses × 12 signs and a
  regex pass is enough. Using a model to check a model would double the cost and inherit the failure.

---

## 70. Event alerts — the forward calendar, and being told when it arrives (§68.5) — ✅ SHIPPED 2026-09-10

> *"lets work on 68.5 (P1)"* — with the surface chosen as **a tab on Life Timeline**.

`scheduler.py` sent digests and nothing else, so the app never told you your dasha changes next
month, that Saturn leaves your 8th on a named date, or that Mercury stations retrograde in your
10th. Every one of those was already computable — §67 worked out a Saturn phase boundary *in
passing*, to answer a question, and threw the date away.

### The compute: `AstrologyCompute.get_upcoming_events`

One sorted list, composed from layers that already existed:

| layer | source | becomes |
|---|---|---|
| Mahadasha / Antardasha starts | `get_life_timeline` bands | "Rahu–Jupiter Antardasha (Bhukti) begins" |
| Sade Sati / Ashtama / Kantaka | `get_life_timeline` saturn_phases | "Ashtama Shani (8th from Moon) ends" |
| Jupiter / Saturn / Mars ingresses, retrograde stations | `_transit_events_in_window` (exact, by bisection) | "Saturn enters your 12th house" |
| The nodal axis | the timeline's Rahu ingresses (the scanner excludes the nodes) | "Rahu enters Capricorn, your 9th — Ketu moves to Cancer" |
| Eclipses | `get_life_timeline` eclipses | "Lunar eclipse on your Moon's nakshatra" |

**The join is the feature.** "Saturn enters Aries" is an almanac; "Saturn enters your 12th" is a
reading. Every moving-planet event carries `house_from_lagna`, `house_from_moon` **and**
`house_from_al` — the third reference §60 added.

Fast planets are deliberately excluded from ingress alerts: the Sun changes sign every 30 days and
Mercury faster still, so alerting on those is a monthly almanac, not news about your chart. Mars
(~45 days) is the quickest one kept. Stations are kept for all five.

`from_date` is the **reader's** today, passed in by the caller — a calendar that opens on yesterday
is a bug for a third of the globe (§57).

### Storage and delivery (`events.py`)

Events are stored per `(user_id, profile_id, key)`, where `key` is stable across recomputations
(`ingress:Saturn:Aries:2027-06-03`). That one fact is what the whole module is built around: the
calendar can be refreshed as often as we like and nobody is ever told twice. The upsert deliberately
omits `notified_at` from its `$set`.

**Claiming is per event, not per window.** The digest cadences claim a *window* (today's date, this
paksha) because they send one thing per window. An alert belongs to a specific crossing, so the claim
is a conditional update on that event's own `notified_at` — idempotent across ticks and across
workers by construction, with no new claim field on `user_settings`. It also means a profile added
mid-week gets its alerts without waiting for a window to roll over.

Events are **claimed before the send, not after**. A claimed event that then fails to mail is one
alert someone misses; an unclaimed event that mails twice is an alert someone receives every fifteen
minutes until the tick interval changes.

A recompute prunes un-alerted events it no longer produces (an ingress date refined by a day) but
**keeps the alerted ones** — we told someone about them, and the record should say so.

### Preferences and surfaces

- Settings › Notifications: **Event alerts** switch, which kinds (checkboxes served from the backend
  registry), how far ahead (0–30 days, default 3), and the earliest local hour to deliver.
  The hour only bounds *when it is polite to send*; the schedule is the sky.
- Life Timeline gains a tab bar: **Timeline | What's coming**. Same page because they are the same
  data asked two ways — the chart says what is *running*, the list says what *changes*.
  Deep-linkable at `/timeline?tab=upcoming`, which is what the alert email links to.
- `GET /api/notifications/events` (refreshes a stale calendar on read, so someone who never enables
  alerts still sees a current list) and `POST /api/notifications/events/send` (the "send test now"
  of this feature — it claims and sends *real* events, so what arrives is exactly what the scheduler
  would have sent).
- AI tool **`get_upcoming_events`**, in `ALWAYS_TOOLS`. `get_life_timeline` says what is running
  now; this says what changes and when, which is the question people actually ask.

### The bug found on the way: lunar eclipses had never worked

`get_eclipses` returned `-4713-11-24` — Julian day zero — for every lunar eclipse. The engine fills
the phases an eclipse *lacks* with a JD-zero sentinel rather than `None`, and a **penumbral** lunar
eclipse has no partial phase, so `par_begin or pen_begin` took the sentinel (a non-empty tuple is
truthy). The Life Timeline then dropped those rows for having four dash-separated parts instead of
three — silently, with no error anywhere. **Lunar eclipses have been missing from the timeline for
as long as it has existed.** Fixed by treating a year ≤ 1 as "this phase does not occur"; verified
against the real ephemeris (2027-02-20 penumbral, 2028-12-31 total, and four more).

This is the §64 shape again: a fallback that turns a failure into an empty result nobody notices.

### Traps worth keeping

- **`notified_at` is the one field a refresh must not touch.** Everything else about an event may be
  recomputed freely; that field is the difference between a calendar and a spam cannon.
- **Two lists that must agree**: `EVENT_KINDS` (in `engine.py`) feeds the compute's per-kind counts,
  the notification preference whitelist and the UI's filter chips. The prefs endpoint *serves* the
  list rather than the frontend hard-coding it, and a test pins that they are the same object.
- **A per-user collection must be registered for cascade delete.** `chart_events` is; writing the
  test for it found that **`claim_checks` (§69) and `life_report_jobs` never were** — a deleted
  account left its Life Reports behind. `tests/test_admin.py` now walks every module's `COLLECTION`
  constant instead of trusting a hand-kept list, so the next one fails loudly.
- **A hard-coded hex in a stylesheet fails the theme guard** (§37) — including one used only as a
  `var(--token, #fallback)` fallback. Use the real token.
- Digest-only controls (pravesha basis, the AI narrative) are hidden for a user who has enabled
  alerts but no digest; the profile picker is shared, because it decides which charts are *watched*
  as well as which are read.

### Tests (972 backend, up from 954)

`tests/test_events.py`: the calendar computes and is sorted inside its window; keys are unique and
**stable across runs** (the property the whole no-double-alert design rests on); every kind is one
`EVENT_KINDS` knows; every mover carries all three house counts; fast planets are absent; **both**
kinds of eclipse are present (the regression above); a dasha change is named at the right level
(Antardasha, never "Antara"); the horizon is clamped; the due-window arithmetic turns a lead time
into the right date range and drops an unknown kind; alerts off means nothing sent.

### Verified in the browser

Real profile, real Ollama-free path. The calendar returned 31 events over 24 months; the tab renders
them with filter chips that actually filter (Saturn phase → 1 row, the §67 event); "send now"
delivered 2 alerts by email and returned `sent: 0` on the second call; releasing one event and
running `scheduler._run_event_alerts` sent exactly 1, then 0, then 0 with alerts switched off.

### Not done, deliberately

- **Degree-exact sensitive-point hits.** §68.5 mentions a transit crossing a natal sensitive point.
  Ingresses and stations are sign-level events, and a Saham or upagraha is a *degree*, so catching
  those needs a longitude scan rather than the daily sign scan reused here. The arudha half of that
  bullet **is** done — every event carries `house_from_al`.
- **No per-event AI reading.** An alert is a fact and a date; the interpretation lives in the app,
  one click away. Generating a narrative per crossing would put the digest's LLM cost on a path that
  currently has none.

---

## 71. Muhurta that knows whose muhurta it is (§68.6) — ✅ SHIPPED 2026-09-10

> *"lets work on 68.6"*

`get_muhurta` scanned a date range, scored each day from its Panchanga — nakshatra, vaara, tithi,
yoga — and offered the Abhijit muhurta plus the benefic horas that miss Rahu Kalam, Yamaganda and
Gulika. Its own docstring said what was wrong with it: **"Location-driven (not birth-chart bound)"**.
Two people in the same city got the identical answer, which is what a printed panchang is for.

The tradition does not stop at the almanac. Before an electional day is accepted it is put through
the native's own chart, and **every piece of that was already computing somewhere in this repo** —
Tara Bala and Chandra Bala went into the digests in §56, `get_gochara_phala` reads a graha from the
natal Moon, `get_dashas` knows which lord is running. This section is the join, not new astrology.

### The four personal checks

| check | what it counts | where it lands |
|---|---|---|
| **Tara Bala** | the day's star from the janma star, mod 9 | per day, ±2 |
| **Chandra Bala** | the transiting Moon's sign from the natal Moon | per day, ±2 |
| **Running Vimsottari lords' gochara** | the Mahadasha and Bhukti lords' houses from that Moon, with vedha | per day, ±1 **between them** |
| **Lagna shuddhi** | the sign *rising during the window*, from the janma rasi **and** the janma lagna | **per window** |

Lagna shuddhi is the one that had to be per-window: the rising sign turns over roughly every two
hours, which is the entire reason a muhurta is a clock time and not a date. The 8th from either
reference is the classical bar (`avoid`); 6th/12th are `caution`; a kendra/trikona from both is
`strong`.

The personal score is added to the Panchanga score **before the day is rated and before its windows
are built**, so a day the almanac liked and this chart does not stops offering times, and a day the
almanac rated `avoid` can now offer them. `panchanga_score` is kept alongside `score` so the two
halves stay separable — the UI, the prompt and the tests all read both.

**The dasha lords count as one voice, capped at ±1.** A graha's house from the natal Moon barely
moves inside a fortnight, so this contribution is near-constant across the very days being compared:
it shifts the whole window rather than saying which day to pick. Scored at ±1 per lord it dropped the
owner's chart (Rahu–Rahu, Rahu unfavourable in the 7th from his Moon) to `avoid` on nine days of
fifteen — technically defensible, useless for the one thing the page is for — and in a Rahu–Rahu
period it scored the same graha twice for being itself. Capped, the same fortnight reads
5 avoid / 4 average / 3 good / 3 excellent. **Tara Bala and Chandra Bala are what vary day to day, so
they stay the discriminators**; this is the §56 backdrop-vs-today discipline applied to a scan.

**Ranking asks the fit first — but only when there is a chart to ask.** Without one the almanac's
long-standing order is untouched (Abhijit outranks a hora, because the almanac has nothing better to
separate two equally-rated windows). With one it does, so `fit_score` is asked before the Abhijit
preference; otherwise a midday Abhijit the native's lagna merely tolerates keeps out-ranking the hora
their chart actually wants, which is the almanac answering over the person all over again.

### Shown, not silently dropped

A window barred by lagna shuddhi is still listed, flagged, and sorted below everything clear. Same
philosophy as the kaala-vela flag already on this page: the reader can see *why* their obvious midday
Abhijit slot is not the recommendation. (For a native with an Aries Moon, September's midday lagna is
Scorpio — the 8th — for weeks on end. That is the tradition's answer, and hiding it would look like a
missing feature.)

### Surfaces

- **Compute** — `astrology/compute_muhurta.py`: `_muhurta_natal`, `_muhurta_dasha_on`,
  `_muhurta_personal_day`, `_muhurta_lagna_shuddhi`, and `get_muhurta` gains
  `birth_dob/tob/lat/lon/tz` + `ayanamsa`. No birth data → byte-identical behaviour to before, with
  `personalized: false` saying so.
- **REST** — `POST /api/astrology/muhurta` keeps its query params and takes the chart as an
  **optional body**; `MuhurtaAnalysisRequest` gains `birth_details`, `profile_id`, `person_name`,
  `ayanamsa` (so a muhurta reading now files under its profile in history like every other reading).
- **AI tool** — `get_muhurta` in `tools.py` always personalises (it has the birth details in hand)
  and returns flattened, capped day rows; the catalogue description names the four checks so the
  model knows they are there to be used.
- **Prompt** — `_build_muhurta_prompt` grew a personal header, per-window lagna lines, per-day Tara/
  Chandra/dasha lines, an authority clause, and a 4th ask ("why this window is theirs"). The
  non-personal branch says out loud that the answer is the public almanac's, so a model can't claim
  a personalisation that didn't happen.
- **UI** — `MuhurtaPage`: a "Score against *name*'s chart" switch (**on by default**), a basis line
  naming the birth star/Moon/lagna, Tara + Chandra chips on every day card, a lagna-shuddhi badge on
  every window. Reuses the sub-tools' `.muh-badge` palette — the same verdict vocabulary in both
  places should not get a second set of colours.
- **Search / Help / i18n** — muhurta keywords gain the romanisation variants (`tara bala`/`tarabala`,
  `chandra bala`/`chandrabala`, `lagna shuddhi`/`suddhi`); two new FAQ entries
  (`personalMuhurta`, `whatIsLagnaShuddhi`); `muhurta.personalize*`, `muhurta.basis`,
  `muhurta.shuddhi.*`, `muhurta.chandraChip.*` and the two hint strings in `en.json`.
- **Docs** — `web/README.md`: the feature blurb, §15, and — newly — the **three muhurta endpoints,
  which had never been in the API reference at all**, with the optional-body contract spelled out.
  A stale count fixed while there: `tools.py` is 48 tools, not the 43 the module map claimed.
  Nothing to change in `web/mcp/README.md` (its catalogue is fetched from `/api/v1/tools` at startup,
  so the personalised muhurta reaches MCP clients with no edit here) or in
  `docs/AI_TOOL_CALLING_DESIGN.md` (a design snapshot of the original eleven tools, not a live
  registry).

### The Chennai fallback, removed

Noted in §68.6 and fixed here: `get_muhurta` and `get_muhurta_subtools` used to fall back to
`lat, lon = 13.0827, 80.2707` when no coordinates arrived. Rahu Kalam, the horas and the rising sign
are all local, so that was not a worse answer — it was a confident answer for someone else's city.
Both now return `status: failed` with a message naming what is missing.

### Traps hit on the way

- **`drik.Place` unpacks but does not subscript.** `place_obj[3]` raises `'Place' object is not
  subscriptable`, and because the personal layer is wrapped best-effort it failed *silently* — the
  scan returned `personalized: true` with `personal: null` on every day. Read it the way drik does:
  `_, lat, lon, tz = place`.
- **`get_dashas` restores `DEFAULT_AYANAMSA` in its own `finally`.** Calling it inside `get_muhurta`
  resets the mode, so the ayanamsa has to be re-asserted after it and before the day loop.
- **Dasha boundaries are day-granular and inclusive at both ends**, so a changeover day matches two
  periods. `_muhurta_dasha_on` keeps the **last** match — on the morning a bhukti turns over, the
  incoming lord is the one the day is about.
- **The route snapshot pins query params, not optional bodies.** Adding `ayanamsa` failed
  `test_routes_inventory.py` (correctly, and it was updated by hand — regenerating the file reflows
  all 1,100 lines); adding the `birth_details` body did *not* register, because FastAPI emits an
  `anyOf` rather than a `$ref` for an optional model. Hence the endpoint test below.

### Verified in the browser

Owner's chart, real Ollama (`qwen3.8-64k`). The page names the basis ("Scored for Owner — birth star
Magha, natal Moon in Leo, lagna Taurus"), the day grid carries a Tara chip and a Moon chip per day
(the Moon chip says *supportive / weak / neutral*, not a bare house number — "☾ 12" on a chip is
cryptic, and the count lives in the hover), and every window carries its lagna verdict. Switching
"Score against Owner's chart" off drops the basis line, the chips and the badges, and the caption
changes to "Almanac only — the same answer for everyone at this place."

The generated rationale named all four checks and **every claim in it checked out against the
payload**: Ayushman yoga, Swati nakshatra, Sadhaka tara, Chandra Bala in the 3rd from the natal Moon,
Rahu Mahadasha unfavourable in the 7th from it, Scorpio rising = the 7th from a Taurus lagna.

### Tests — `tests/test_muhurta_personal.py` (13)

The acceptance property first: **two charts, same city, same fortnight, different taras, different
day ratings, different top windows.** Then the class of thing rather than instances — every day of a
personalised scan carries all four checks, every window a verdict in `_MUHURTA_LAGNA_SCORE` with
`fit_score` equal to its day score plus that verdict's weight, and the verdict *rules* are asserted
as rules (an `avoid` always has an 8 in one of the two counts, and never otherwise) instead of a
table of dates that would need rewriting every time the range moves.

Plus: the almanac path is unchanged and says `personalized: false`; the personal layer actually moves
at least one rating (a layer that never changes a verdict is decoration); `panchanga_score` still
equals the old score underneath; a barred window never outranks a clear one; scans are deterministic
across calls (the ayanamsa is set and restored); **the muhurta page's Tara Bala agrees with the day
sub-tools' Tara Bala for the same native on the same day** — two surfaces, one answer; missing
coordinates fail on both muhurta entry points; a broken profile degrades to the almanac rather than
failing the location question; and the endpoint really binds the optional body.

1,016 backend tests green (985 at first commit, plus §71.1's four and work landing in parallel),
212 frontend.

### 71.1 The guard that could not see this feature — ✅ fixed same day

Found while sweeping the docs, and it is the §64-class bug in miniature.

`tests/test_ayanamsa_reaches_computes.py` exists to catch exactly one thing: a compute that reads a
birth moment but cannot be told which ayanamsa to use, and so silently answers in the default. Its
structural half finds those computes by walking the package's AST for a function taking **`dob` and
`tob`**. The muhurta pair names that pair **`birth_dob`/`birth_tob`** — because `dob` sitting next to
`date` reads as the same thing — so both sat outside the guard entirely. `get_muhurta_subtools` was
computing a janma star, a day star and a Panchaka lagna, all sidereal, in whatever ayanamsa happened
to be set, and the whole muhurta page ignored the reader's setting.

The guard now knows both namings (`_BIRTH_MOMENT_NAMES`), and **a new test asserts the guard's own
search still finds `get_dashas`, `get_muhurta` and `get_muhurta_subtools`** — a search that silently
stops matching turns every assertion after it into a pass.

**The differential had to change too.** The existing behavioural tests use TRUE_CITRA vs LAHIRI,
which is right for a dasha (~1' of ayanamsa ≈ 3 days of a Ketu balance — loud) and wrong here: these
answers are bucketed into 13°20' nakshatras, so 1' moves a star name only when a longitude happens to
sit within 1' of a boundary. The first version of the test walked a month and still failed — not
because the fix was broken, but because ~29 samples at ~1/800 odds each is a coin-flip test. **FAGAN**
is ~0.9° away, which puts CHART1's natal Moon on the far side of the Ashlesha/Magha boundary, so the
janma star itself changes and every tara counted from it moves with it. Verified the guard bites:
removing the parameter again fails three tests, not zero.

Wired the rest of the way while there — `MuhurtaSubtoolsRequest.ayanamsa`, both routes forwarding it,
`api.js` sending it on all three muhurta calls, and `MuhurtaPage` reading `settings.ayanamsa` (it read
none at all). The saved reading now records the ayanamsa it was written under, so reopening one
recomputes in the same zodiac. Live proof on the owner's chart: True Chitra → birth star Magha, tara
Vipat, the day rates `avoid`; Fagan → Ashlesha, Kshema, `excellent`.

Two smaller things fixed in passing: the sub-tools panel printed **"1th position"** (`{{n}}th` in the
locale file → now i18next ordinal plurals, so 1st/2nd/3rd/11th all read correctly), and
`get_muhurta_subtools` built a natal `drik.Place` it never used — the Moon's longitude is a function
of the instant alone, and only the birth *timezone* fixes which instant that was.

### Not done, deliberately

- **No "muhurta lagna" chart.** A full electional chart cast for the chosen instant — benefics in
  kendras, the 8th empty, the Moon unafflicted — is the next layer of the tradition and a much larger
  compute. The four checks here are the ones the sources agree on and that this repo already had.
- **Chandra Bala and the dasha gochara are read at the day's noon**, not per window. The Moon holds a
  sign for ~2¼ days, so a per-window figure would repeat itself; where it *does* cross inside a day
  the payload says `chandrabala.changes_sign_today` rather than pretending noon holds from sunrise to
  sunrise.
- **Tara names are not localised.** They are not in the generated name tables (which cover rasis,
  nakshatras and grahas), and the existing sub-tools panel prints them raw too — adding a fourth
  table for nine names belongs with the i18n data layer, not here.

---

## 72. Did this land? — the loop from a prediction back to a life (§68.7) — ✅ SHIPPED 2026-09-10

> *"can we work on 68.7"*

Three things already existed and none of them touched: the unified AI history (§17) knew every
reading ever generated, the astro-journal (§5.9) knew what had actually happened, and the prompts
knew the chart. **Nothing joined a prediction to its outcome** — so the app could produce a thousand
readings and never learn, and neither could its owner.

That is the whole feature. The widget is small; what it buys is that this project finally has an
evaluation signal at all — for §51–§67, for §68.1's claim checker, for every prompt decision made on
taste since. It is also the one thing on the §68 list that no other jyotish app ships.

### The four answers

| verdict | counts as | why |
|---|---|---|
| **It happened** | a hit | |
| **Partly** | half a hit | promoting a partial to a full one is the flattering direction; half is the one that can't be accused of it |
| **Too early to tell** | **nothing** | not a result — see below |
| **It didn't** | a miss | |

**"Too early to tell" is a first-class answer, and it is excluded from everything.** It is the honest
state of most predictions most of the time; offering only hit/miss forces a judgement the reader
cannot yet make, and they will either guess or skip the control entirely. So it is recordable, it is
kept out of the hit rate, and it is **withheld from the model** — a prediction whose window has not
closed says nothing about whether the reading was any good, and showing it to the AI as feedback
would be showing it noise.

### An outcome is not stored on the reading

`outcomes.py` owns its own collection, and each row carries a **snapshot** of what it judged: source,
title, an excerpt of the text, the date it was written.

That is not tidiness. `AI_HISTORY_MAX` prunes readings continuously (default 100), so a verdict
stored inside the conversation document would evaporate on the user's 101st reading — taking the only
evaluation signal this project has with it, silently, exactly when the user had generated enough
readings for the track record to mean something.

The corollary, and the rule worth remembering: **deleting a reading by hand deletes its verdict;
automatic pruning does not.** A verdict outliving the thing it judged would be a surprise when the
user asked for the reading to go, and is the entire point when the retention cap did it for them.
`reading_outcomes` is registered in `admin.USER_COLLECTIONS`, so a cascade delete still takes it —
it is the only place that can, now that it no longer hangs off the conversation.

### Fed back as testimony, not as data

Settled outcomes reach the model two ways: in the pass-all context block, and through a new
`get_reading_outcomes` tool in smart-lookup mode. Both are labelled the same way —

```
HOW EARLIER READINGS TURNED OUT (this person's own report — feedback, NOT chart data):
- "Ask Astrologer: Career in 2025" (written 2025-01-04) — the user confirmed this happened
  around 2025-06-01, during Mars/Sun. They wrote: "Moved to Pune for a new role in June."
Use this: a signification this chart has already delivered on is worth leaning into, and one the
user says did NOT happen must not be repeated in the same words. Never cite it as proof that you
are accurate, and never claim an outcome the user has not reported.
```

The label matters for the same reason §71's authority clause did: a line sitting among the ephemeris
lines gets read as computed fact. And the last sentence is there because a model handed a list of its
own past hits will otherwise start advertising them — which is precisely the failure mode §68.1
exists to catch. The empty case says so too: `get_reading_outcomes` with nothing recorded returns
*"Do not claim a track record"* rather than an empty list, because "success with nothing in it" is
the shape both a dead feature and an invented track record take.

Each row also carries **which Vimsottari period was running when it landed** (`_dasha_snapshot` at
the outcome date, the same helper the journal uses) — that is what turns the feedback from a score
into something a reading can reason from.

### The journal half, in the same request

The control's "also add this to my journal" writes the astro-journal entry and links it to the
verdict in **one call**. Two calls would mean an entry with no verdict, or a verdict pointing at an
entry that was never written, whenever a request failed between them.

### A bug found on the way: the journal never reached the non-streaming Ask

`bd["_journal"]` was injected only in `/api/astrology/ask/stream`. The plain `/api/astrology/ask`
never set it, so `get_journal_entries` had been quietly returning `{"count": 0, "entries": []}` on
that path since §5.9 shipped — a tool that succeeds with nothing in it, again. Both paths now call
one `deps.attach_user_feedback`, which is also what stops this feature from arriving half-wired.

### Surfaces

- **Store** — `backend/outcomes.py`: `record` (upsert — one verdict per reading), `clear`,
  `by_reading_id` (one query for the whole history list), `list_for_user`, `summarize`, `for_ai`.
- **REST** — `PUT`/`DELETE /api/ai/conversations/{id}/outcome`, `GET /api/ai/outcomes`. Works on a
  delivered digest as well as a conversation: both already serialize to one shape, so
  `_reading_for_outcome` needs no special case.
- **AI tool** — `get_reading_outcomes` in `ALWAYS_TOOLS`, category "Your data".
- **Prompt** — the track-record block in `_render_context_block`, capped at 8 rows.
- **UI** — `components/OutcomeControl.js` (verdict chips + note + date + the journal half),
  `config/outcomes.js` (the vocabulary, importable without the API client so the tests can sweep it),
  `styles/Outcome.css`. On **/history** with a track-record card, and — because `RecentReadings` is
  one shared component — on **every tool page's own reading list** from a single edit.
- **Admin** — `reading_outcomes` in `USER_COLLECTIONS` + a new `outcome` activity kind.
- **Help / search / i18n** — FAQ `aiDidThisLand` + `aiTrackRecord`; history keywords gain
  *did this land / track record / hit rate / came true / verdict*; `outcome.*` in `en.json`.
- **Tests** — `backend/tests/test_reading_outcomes.py` (21) sweeps the verdict vocabulary rather than
  spot-checking it, and pins the two rules that would corrupt the signal without failing: unsettled
  verdicts stay out of the rate, and partial hits stay at half. `frontend/src/config/outcomes.test.js`
  holds the frontend vocabulary to the same list. 1010 backend + 212 frontend green.

### Making it visible: the Ask page's "your record" line

Asked after the fact — *"does the tool show on UI under context section under ask ai"* — and the
honest answer was **no**. `get_reading_outcomes` is in `ALWAYS_TOOLS`, and the Ask page's Context
sections picker is built from `CONTEXT_SECTIONS`, which mirrors the *chart's* sections. So the AI
could read your journal and your verdicts and there was nothing anywhere in that panel saying so —
the same hole `get_journal_entries` had had since §5.9.

The precedent was already sitting next to it: the classical-citations line, which exists because the
RAG corpus is not a section of the chart either but the reader still has to know the capability is
there. So there is now a second line under it, fed by `GET /api/ai/personal-context` (counts only,
per profile), and it distinguishes what the two halves actually do — because they differ:

| | Full context | Smart lookup |
|---|---|---|
| **Recorded outcomes** | sent with the chart (the `track_record` block) | sent with the chart **and** callable |
| **Journal entries** | **not read** — Full context sends no tools | fetched on demand |

Saying "the AI knows your journal" in Full context would simply be false, so the copy doesn't.

With nothing recorded the line becomes the how-to: *"You have none yet: add one from the Journal
page, or judge a reading from AI History."* That is the discoverability answer — it sits exactly
where someone wonders what the model can see.

The tool itself has always appeared on **/ai-tools** under **Your data**, since that page is
rendered straight from `/api/ai/tools`; catalog-driven, nothing to wire.

### Deliberately not done: the digests

The daily/fortnightly/monthly digests do **not** get the track record, and that
was asked and answered rather than overlooked — *"no keep it separate"*.

Two reasons. The digest prompts are the most heavily tuned in the app (§56's
backdrop-vs-today discipline, §68.5's event alerts, the last-narrative feedback
that stops consecutive sends reading alike); dropping eight rows of unrelated
history into that budget is exactly the kind of well-meant addition that makes a
digest generic. And a digest is a **push** — it arrives unasked, about today.
"How your last reading turned out" is a thing to reason about when someone sits
down to ask a question, which is the Ask surface, where it is wired.

If this is ever revisited, the join to make is narrower than "add the block":
a digest could mention an outcome only when the period that delivered it is the
one running now.

### Traps hit on the way

- **`{{count}}` in an i18n string is not a variable.** i18next treats `count` as the plural selector
  and looks for `trackRate_one` / `trackRate_other`, so the interpolation silently renders nothing.
  Renamed to `{{n}}`.
- **A component that imports `services/api` cannot be imported by a Jest test** — axios ships ESM and
  the CRA transform doesn't cover it. That is why the verdict list lives in `config/outcomes.js`;
  it is also the better home, since three separate things render it.
- **`.history-item__main` had no `flex: 1`**, so the editor rendered as a half-width panel floating
  in the middle of the row. Fixed there rather than worked around in the new stylesheet.

### Two silent failures found by trying to use it

Both are the same shape — a bare `except` or a missing call turning a broken path into a *plausible
empty answer* — and neither had a failing test, a log line or a user-visible error.

**1. `profile_id` had never worked on the public API or the MCP server.** `deps._resolve_birth_details`
does `ObjectId(req.profile_id)` inside `try: … except Exception: raise HTTPException("Invalid
profile_id")`, and **`ObjectId` was never imported into `deps.py`** in the §4 split. So every call
raised `NameError`, was caught, and came back as a 400 blaming the caller's id. The entire reason
`profile_id` exists — don't paste your birth data into an MCP client — has been dead since §4
shipped, for every tool, not just the new ones. One import; pinned by
`test_api_v1.py::test_profile_id_resolution_can_actually_build_an_objectid`, which asserts the *name
resolves*, since a bare `except` around a name lookup can only be caught from outside.

**2. The "Your data" tools answered empty over `/api/v1`.** `tools.dispatch` is synchronous, so
`get_journal_entries` / `get_reading_outcomes` are served from rows the *route* pre-hangs on
`birth_details`. `routes/v1.py` never did it, so both returned `{"count": 0}` to the public API and
every MCP client — a 200, indistinguishable from "you have nothing recorded". Now calls the same
`attach_user_feedback`, and `test_reading_outcomes.py` greps every route module that runs a tool for
that call, so the *next* path to forget fails instead of shipping.

The convention itself is now written down in
[docs/AI_TOOL_CALLING_DESIGN.md §4.1c](docs/AI_TOOL_CALLING_DESIGN.md) — it existed only as two
inline comments, which is why it was possible to add a second tool to the same trap.

---

## 73. The small things that were not small (§68.8) — ✅ SHIPPED 2026-09-10

> *"now lets work on 68.8 (P3)"* — plus, on scope: ship a real public-domain text rather than only
> an importer, and leave `react-scripts` alone.

Five bullets at the bottom of a P3 list. Four are done; the fifth (Vite) was declined on purpose and
is recorded above as still open.

### 73.1 The corpus that could not cite anything

`rag.py` has always been careful: *"this module invents nothing"*, and the bundled seed used the
honest reference **"General principle"** rather than a made-up verse number. The trouble was that
honesty was all it had. **21 lines**, 15 of them actual passages. A feature whose entire purpose is
to quote a source had almost nothing to quote, so every reading argued from the model's priors —
which is the failure §68.1 exists to catch.

Now: **315 passages**, of which **246 are real verses of the Brihat Jataka** with real chapter and
verse numbers, from **N. Chidambaram Iyer's 1885 English translation** (Foster Press, Madras) —
scanned by Google, out of copyright, and on Archive.org as `brihatjatakavar00iyergoog`. The seed
grew from 15 to **69**, aimed at what the Brihat Jataka does not cover well: dashas, vargas,
Ashtakavarga, Jaimini, KP, muhurta, Sade Sati phases.

**The corpus file is generated, never hand-edited.** `rag_corpus/import_text.py` holds one *profile*
per edition, because 19th-century OCR mangles precisely the parts a parser leans on. In this book the
word CHAPTER is printed as `CHAPTER IV*`, `r CHAPTER IH.`, `CHPTER X.`, `CHAl^TBR XVII.` and
`OEfAPTER VI.`; the running head arrives as `isRlHAT JATAKA`, `BBIIIAT JATAKA`, `UUVAT JAT&KA`. So
headings are matched by **edit distance** to the word, numerals through an OCR confusion map
(`H` is a run-together `II`, hence `IH` = 3; `Xlir` = 13; `XXL` = 21; `XXVIir` = 28), and the running
head is excised even when the scan runs it into the middle of a sentence.

Two rules decide what ships, and both are the same rule: **a wrong citation is worse than a missing
one.**

- **Headings are authoritative.** The first attempt inferred chapter numbers from position and
  resynchronised on a verse restart — and *drifted*, filing chapter 7's verses under chapter 8. That
  is a confident lie with a verse number attached. Now a verse is filed under the chapter its printed
  heading says. Five of the 28 headings did not survive the scan at all; where the arithmetic between
  two surviving headings is ambiguous, those verses are **dropped**. **57 stanzas** go that way and
  the run says so.
- **An OCR quality gate.** Every candidate is scored by the fraction of its words a dictionary (or a
  bundled Jyotish glossary) recognises; below `--min-quality` (0.85) it is dropped — **50 stanzas**.
  A garbled line quoted as scripture under a real verse number is the same failure in a different
  coat.

The mapping is checked three ways, and all three agree: against the term index the book prints in its
front matter (every definitional term — Apoklima, Chaturasra, Dyuna — lands in chapter 1, exactly as
the index says); against the subjects (ch. 7 is longevity, ch. 9 Ashtakavarga, ch. 27 the drekkanas);
and against **the contents list the book prints in its own final chapter** — *"7. On Ayurdaya",
"9. On Ashtakavargas"* — which is now a test. Chapter 28 is that contents list, so it is excluded
rather than shipped as doctrine.

`rag.py` also had to grow up for a corpus this size: embedding went from one HTTP round trip per
passage to batches of 16 through Ollama's newer `/api/embed` (falling back to the old endpoint when
it isn't there), and scoring from a Python loop to one matrix-vector product. **315 passages embed in
1.5 s**, cached to a gitignored `.index.json`.

Verified live against Ollama, not just in tests:

```
Q: the drekkana of Aries
  [0.7989] Brihat Jataka — Ch. 27 v. 3: The 3rd Drekkana of Aries is a man of a wicked nature…
  [0.7708] Brihat Jataka — Ch. 27 v. 1: The 1st Drekkana of sign Aries is a man with a white cloth…
```

### 73.2 Offline: the shell was there, the app was not

`sw.js` cached the app shell, so opening offline gave a working frame around nothing — every number
in this app is computed server-side.

The obvious fix does not work: **the Cache API cannot store a POST**, and the core payloads (birth
chart, vargas, dashas, yogas) are POSTs carrying the birth details in the body. A service worker
keying on the URL cannot even tell two profiles' charts apart. So the cache is app-level —
`services/offlineCache.js`, IndexedDB, keyed on a stable hash of *user + method + path + params +
body*. When a request fails with **no response at all** (the network, not the server saying no), the
saved copy is returned and a strip appears across the top saying when it was saved.

What is cached is decided by a **predicate, not a list of paths**: any deterministic computation
under `/api/astrology/` plus the user's charts and preferences; never anything matching
`-analysis`, `/ask`, `/predict`, `/life-report/`, `/rectify` or `/stream`. A list of eighty endpoints
would rot the first time a feature shipped; a rule covers the endpoint added next year. AI readings
are excluded on purpose — they are not deterministic, and they already live in the unified history
(§17).

Privacy: entries are namespaced by the `prefs_owner` stamp (§ the same one SettingsContext trusts)
and dropped wholesale on logout *and* when a different account signs in on the same browser. A
household browser must not keep the last person's chart readable.

### 73.3 Accessibility: the chart announced as "image"

The audit line was "16 of 51 pages contain any `aria-` attribute". The real finding was worse: both
chart components carried `role="img"` with an aria-label of **just the title**, and `role="img"`
*hides everything inside it* from assistive technology. The single most important thing in the app
announced itself as "Rasi Chart, image" and stopped.

- **The chart is read aloud now.** `config/chartDescription.js` builds the long text alternative a
  complex diagram is entitled to — ascendant, then each sign (South) or house-with-sign (North) and
  what is sitting in it, in reading order. Both styles use it, so they say the same thing in the same
  words. It is a plain function, so it is tested without mounting React (which §68.3 still cannot do).
- **`<main>` on 41 pages** by codemod, plus a **skip link** in `PageHeader` — the drawer is ~40
  entries and a keyboard user walked all of it on every page.
- **The drawer was a keyboard trap.** It is only translated off-screen when closed, so all ~40 links
  stayed in the tab order. It is now `inert` when closed (set on the DOM node — React 18 does not
  pass the prop through), closes on Escape, returns focus to the hamburger, and marks the current
  page with `aria-current`.
- **Tab bars** are one tab stop with arrow/Home/End between them, as a tablist should be.
- **19 `<div onClick>` controls** could not be reached from a keyboard at all — a saved reading, a
  dasha node, a profile card. Where the content allows a real `<button>` it is one; where it does not
  (a `<button>` may not contain a `<div>`), `utils/a11y.js`'s `clickable()` supplies the whole
  contract in one spread. Modal backdrops went the other way: they duplicate a close button that
  already exists, so they are `aria-hidden` rather than made into a second control.
- **The notification switches** are the `<label><input/><span/></label>` pattern, so the label
  carries no text; each input names itself with `aria-label` instead.
- **A guard, not a one-off sweep**: the `jsx-a11y` rules CRA ships but leaves off are now on in
  `package.json`, and `./dev.sh test web` runs the frontend suites, `prettier --check` and `eslint`
  together. It reports **0 problems**.

### Traps hit on the way

- **A resync heuristic that "recovers" structure can invent it.** The verse-restart rule looked like
  a clean way to find the five lost chapter headings; it found nine, and silently renumbered a third
  of the book. Dropping what cannot be placed is the only version of this that is honest.
- **`role="img"` prunes the subtree.** Adding `tabIndex` to something inside it produces the
  focusable-but-invisible-to-AT bug. The North chart's click-a-planet stays pointer-only for that
  reason; the keyboard path is the PlanetExplorer chip strip that was already there, which is why it
  is acceptable.
- **A codemod that balances still needs reading.** The `<main>` insertion put the closing tag in the
  *last* matching shape in the file, which in `AdminPage.js` belonged to a component 500 lines below.
  JSX must balance, so the build caught it — but the check that "found" nothing wrong was a local
  shape check, not a structural one.
- **`prettier --check` had been failing on 19 untouched files**, so the new `./dev.sh test web`
  target failed on arrival. Formatting them fixed it and broke `styles/tokens.test.js`, whose
  boundary sentinel was a literal selector string that Prettier legitimately split across lines. The
  guard now matches a pattern.
- **`react-icons` really was dead weight** — zero importers, removed with `npm uninstall`… on the
  host, which is the one way you must not do it. Host npm (11.x/12.x) prunes nested lockfile
  entries that `node:18-alpine`'s npm 10.8.2 still requires — it dropped
  `tailwindcss/node_modules/yaml` — so the install worked locally and the **NAS web image died at
  `RUN npm ci`** with *"Missing: yaml@2.9.0 from lock file"*. This is written down in
  `README.md`, has now happened twice, and a paragraph in a README is not a guard. So
  `check_web_lockfile()` runs `npm ci --dry-run` under the tag read out of `Dockerfile.nas`
  itself — from `./dev.sh test web` **and** as a pre-flight in `build_web_image`, where it costs
  two seconds instead of the whole build. It was verified by feeding it the actual broken
  lockfile from this branch and watching it reproduce the deploy's error verbatim.

### 73.4 Follow-up: making the citations reachable, and the card that ate the page

Asked after the fact — *"how do I use this capability in the UI"* — and the honest answer was
that you largely could not. `search_classical_texts` is an `ALWAYS_TOOLS` entry, so it has no
Seed/Tool/Off chip (there is nothing to *seed* — it is a search, not a fact about your chart), and
nothing else on the Ask page said the corpus existed. The capability was on, and invisible.

- **A status line in the Ask page's Context-sections card**, mode-aware, because the real trap is
  quieter than "is it indexed": tools only run in **Smart lookup**, so in Full context no answer can
  ever cite anything. It says which of those you are in.
- **A prompt nudge**, in the tool-mode context block only, and only when the index is already
  built. The second half of it matters more than the first: telling a model to cite the classics
  over a deliberately small corpus is an invitation to invent a chapter and verse when the search
  comes back empty — the exact failure §69 catches and the exact thing the importer refuses to do.
  So the permission to cite ships with *never invent a quotation, a chapter or a verse number*, and
  with the explicit expectation that most answers carry none.
- **The index is warmed at startup** in a daemon thread (`rag.warm()`), so nobody's first question
  waits on 315 embeddings and the prompt is never one request behind. `rag.is_indexed()` is the
  non-building check the prompt path uses; `available()` still builds for callers that can afford
  it. Verified in the log: `[rag] classical-text corpus indexed: 315 passages`.
- **The Context-sections card collapses.** 18 rows measured **572px**, inside a panel that is
  itself a disclosure, which pushed the vargas and the Ask button off the screen. Collapsed by
  default with a summary in its place (*"2 sent up front · 16 on demand"*), and when open the list
  caps at 264px and scrolls. Deliberately **not** a multi-column grid: the panel is a 315–370px
  column at every viewport measured (480/900/1280/1920), so those columns would never once have
  appeared.

Three bugs found by opening a browser, none of which the build or 232 tests caught — which is
§68.3 restated as a fact rather than a worry:

- **`Cannot access 'sections' before initialization`.** The summary was declared above the state it
  reads. A temporal-dead-zone error compiles perfectly and blanks the page at runtime.
- **`hidden` did not hide.** The UA rule is `[hidden] { display: none }` at specificity (0,1,0), so
  `.ask-section-list { display: flex }` beat it: the "collapsed" list rendered in full while the
  attribute was correctly set and a DOM assertion on it passed. Only the screenshot showed it.
  Fixed globally in `App.css` — `[hidden] { display: none !important }` — rather than per component.
- **Playwright text selectors lie.** `click("text=Smart lookup")` hit the *hint paragraph* that
  explains Smart lookup, so the mode never changed and the verification quietly checked nothing.
  The same trap the skill already records for tabs.

### Tests

`backend/tests/test_rag_corpus.py` (13) holds the corpus to well-formed, unique, furniture-free
references and cross-checks the chapters against the book's own contents list, then runs the importer
over a synthetic mangled scan to pin each rule — headings authoritative, notes never imported, an
unplaceable chapter dropped rather than guessed. `frontend/src/config/chartDescription.test.js` (4)
and `src/utils/a11y.test.js` (5) hold the text alternative and the keyboard contract;
`src/services/offlineCache.test.js` (9) pins the two rules that could do damage quietly — an AI
reading must never be replayed as if it were today's, and the key must separate two profiles and two
users. **1029 backend + 232 frontend green.**

---

## 74. 406 KB before the first chart draws (§68.4) — ✅ SHIPPED 2026-09-10

> *"lets work on it"* — §68.4, the last of the three P1s that were still open.

Measured on `main` before touching anything (the 415,961 in §68.4 was an older build):

| | raw | gzipped |
|---|---|---|
| `main.js` | 1,769,986 | **443,262** |
| `main.css` | 234,935 | **43,811** |
| **initial download** | | **487,073** |

After: **`main.js` 514,232 / 159,554** and **`main.css` 27,952 / 6,798** — **166 KB gzipped, a 66%
cut**, split across 65 JS and 54 CSS chunks that arrive when the page that needs them does.

### 74.1 The routes

[`App.js`](frontend/src/App.js) statically imported all 51 pages; there was not one `React.lazy` in
the app. Each is now `page(() => import("./pages/X"), "X")` behind a single `<Suspense>` — one helper
because pages export by name and only 30 of the 51 also have a default export. `RootRoute` got the
same treatment for `LandingPage`: marketing copy that only a signed-out visitor should pay for.

Two things came free with it, and they are most of the win:

- **`react-markdown` + `micromark`.** `components/Markdown.js` is their only importer and 29 pages
  use it — so once those pages are lazy, webpack puts the parser in a shared async chunk by itself.
  The dashboard, which uses no markdown at all, stops paying for it.
- **The CSS.** Every page's stylesheet rode in `main.css` for the same reason. 235 KB raw → 28 KB.

`leaflet` + `react-leaflet` needed a hand: the map was collapsed behind a "Pick on map" toggle but
imported at module scope, so the Leaflet half moved to [`MapCanvas.js`](frontend/src/components/MapCanvas.js)
and is fetched on the press. ~45 KB gzipped for one dialog on the profile form.

`jspdf`/`html2canvas` were **already** dynamic (§68.4 credited this correctly) — the 406 KB raw chunk
in the build listing is them, and it stays deferred.

### 74.2 The locales, which were not in the plan

`i18n/index.js` bundled all three languages: `hi.json` and `sa.json` are **164 KB of JSON** every
visitor downloaded to read a UI in one language. English stays in the bundle; the other two are
fetched by `ensureLanguage()` when selected, and `index.js` awaits it before the first render so a
Hindi user never sees a flash of English. Verified in the browser: switching to हिन्दी pulls exactly
one new chunk (`src_i18n_locales_hi_json.chunk.js`), and after a reload the paint at 600 ms is
already Devanagari. Nothing about the **data** layer moves —
[`docs/I18N_DATA_LAYER_DESIGN.md`](docs/I18N_DATA_LAYER_DESIGN.md) still describes who owns which
strings; this is only when they arrive.

### 74.3 What splitting costs, and what was refused

A page you have never opened is not in the cache, so it cannot be shown offline — `sw.js` caches
static assets stale-while-revalidate, which means the chunks you actually fetched and no others.

**Precaching all 51 chunks at install was refused**: it hands the entire download back to every
visitor on every deploy, which is the thing this change exists to stop. Instead `warmCoreRoutes()`
fetches four chunks (dashboard, birth chart, daily digest, ask) at `requestIdleCallback` after the
first paint, and the rest are cached as they are opened. That is the honest trade, and the Help/FAQ
answer for "Does the app work without a signal?" already describes exactly this behaviour — *"a page
you have never opened cannot be shown offline"* — so it needed no edit. It is more true now than
when it was written (see below).

The other new failure mode is a **stale tab after a deploy**: a chunk whose hashed name no longer
exists. [`RouteErrorBoundary`](frontend/src/components/RouteErrorBoundary.js) catches both, reloads
**once** for a chunk error while online (with a 30-second cooldown so a page broken for any other
reason cannot loop), and otherwise says which of the two happened. Before this, a failed chunk was a
white screen.

### 74.4 The service worker's navigation handler had never run

Found while testing the offline path, and it is the most valuable thing in this section.

`sw.js` answered navigations network-first with a cached-shell fallback:

```js
fetch(request, { cache: "reload" }).catch(() => fetch(request)).catch(() => caches.match("./index.html"))
```

**`fetch(request, { … })` where `request.mode === "navigate"` is a synchronous `TypeError`.** It
threw before `event.respondWith` was ever called, so the browser fell through to a normal navigation
and the whole branch was dead code. Two consequences, both live in production until now:

- **Offline, the app could not be opened or reloaded at all** — ERR_FAILED, with its shell sitting in
  the cache. Only in-session SPA navigation ever worked, which is why §73's offline work looked fine:
  it was tested from an already-open tab.
- **The §66 stale-bundle guard was never in force.** The `cache: "reload"` that the comment calls
  "load-bearing" — there to stop a tab pinning itself to a previous build's JavaScript — never ran.

Fixed by re-fetching **by URL** (`fetch(request.url, { cache: "reload", credentials: "same-origin" })`),
which is a legal construction. That exposed a second one immediately: the shell can be cached as the
*result of a redirect* (a static server that sends `/index.html` → `/`), and **a redirected response
cannot answer a navigation** — the request fails as though nothing were cached. So the fallback now
prefers `"./"`, and re-wraps a redirected response as a plain 200. `CACHE` is bumped to
`jyotir-ai-v3`.

Verified by killing the static server under a live production build: reloading a page that had been
visited now renders from cache (it did not before), and navigating to one that had not shows the
boundary's offline copy rather than a dead tab.

### 74.5 The guard

`src/bundleSplit.test.js` (8 tests) is source-level on purpose, so it runs in the normal suite: no
static `./pages/` import in `App.js`, every rendered page declared through the lazy helper, the
Suspense and error boundaries present, and `leaflet` / `react-markdown` / `remark-gfm` / `jspdf` /
`html2canvas` / the non-English locales each confined to the one place allowed to import them. A
gzip budget on `main.js` (200 KB) runs too when a build happens to be on disk — it caught the stale
pre-change build the first time it ran, which is the right kind of noisy.

The bundle grew to 406 KB one honest static import at a time and nothing in the repo noticed; the
test is there so the next one fails loudly.

**240 frontend tests green** (232 + 8). Backend untouched.

---

## §75 Nakshatra gochara — the transit star, its devata, and what it does to *you* (SHIPPED 2026-09-21)

### 75.1 Where this came from

The owner brought in a post of the kind that circulates constantly:

> "Shani Retrograde in Revati really triggered more war in western countries as I said in July …
> Nakshatra Devata of Revati is Pushan, the one who guides the departed soul on its journey. So no
> way this war will end up soon rather this war will gradually escalate into something much bigger
> in coming years"

The question was whether we could produce that *kind* of result — not the mundane/geopolitical
claim, which we are not building, but the move it makes: **a transiting graha read through the
nakshatra it stands in, and that star's devata, for a person's chart**.

Every ingredient was already in the repo and none of them were joined up:

- `get_transits` already computed each transiting graha's nakshatra and pada, and threw the
  symbolism away. The model saw the bare string "Revati".
- `reference_data.py` already held deity / symbol / theme / gana / yoni / lord for all 27 stars —
  and `nakshatra_profile()` was only ever called for the **Moon's birth star**.
- `_tarabala()` already existed, used only for the Moon's 27-day day-quality strip.
- Nothing anywhere knew **when** a graha entered a star or when it leaves. The ephemeris detects
  *sign* changes only (`prev_sign` in `get_ephemeris`).

So the feature is mostly a join plus one new scanner.

### 75.2 The scope decision, and the line this draws

The owner picked, explicitly: dated windows (not a snapshot), all four personal hooks, the
symbolism as **colour with the rules as spine**, and a column plus panel on the existing Transits
page rather than a new page.

That third choice is the one that shapes the code. **The classical texts supply no "graha X
transiting star Y" result table.** A 9 × 27 grid of results would be deterministic and testable and
would also be an invention presented as tradition — the same call made in §2.7, where Tripataki
got a drawing and no verdict because the engine had none. So:

- The **verdict** is computed from tarabala + the graha's own nature. Nothing else moves it.
- The **deity, symbol and theme** ride in their own `symbolism` block, reach the model under the
  key `symbolism_not_a_rule`, and are printed in the UI under a heading that says *Imagery (not a
  rule)* with a sentence explaining that no prediction on the page derives from them.
- Two tests assert the verdict is a pure function of the two allowed inputs — including one phrased
  the way a reader would notice it breaking: two grahas alike in tara-tone and nature must never
  disagree.

Dasha overlap and natal-star resonance are recorded as **`emphasis`**, deliberately *not* as score.
Classically they say a transit is *live* for this native, not that it is kind — so they say that
and nothing more.

### 75.3 The scanner

`_planet_sign_spans` already did daily-sample-then-bisect for 30° signs. It is now the 30° case of
a generalised **`_planet_arc_spans(pl_idx, jd_start, jd_end, tz, arc_deg)`**, with
`_nakshatra_spans` as the 360/27 case. Sade Sati rides on the sign wrapper, so a test asserts the
generic and specific paths still return identical output for Saturn over 900 days.

Two traps are pinned in the docstring:

- **Daily sampling is only sound while the graha cannot cross the whole arc between two samples.**
  At 30° that excludes only the Moon. At 13°20' it *still* excludes only the Moon — Mercury, the
  fastest of the rest, peaks near 2.2°/day and needs six days to cross a star. The Moon covers one
  a day, so it is excluded outright (`_NAK_WINDOW_PLANETS`), and the payload carries a `no_window`
  block saying why rather than leaving a caller to guess.
- **We do not use `drik.next_planet_entry_date`.** The reasons are already recorded at
  `_next_sign_ingress` (it lands ambiguously *on* the boundary, and cannot express a retrograde
  step backwards at all) and `_transit_events_in_window` (it searches forward until it finds the
  event, which for Saturn means stepping months — 2.8 s locally, gateway timeouts).

Scan cost is bounded per graha by `_NAK_SCAN_SPAN` — fast movers get a short leash because only the
slow ones need years. Whole call: **0.11 s** at the default 1100-day horizon, 0.24 s at the 3660-day
maximum. The horizon is clamped to [90, 3660]; 0 and `None` both mean "unspecified" and take the
default, which is the `or` idiom the route passes through (pinned, because the first version of the
test assumed clamping).

### 75.4 The two bugs the browser caught that the tests could not

Both were found by driving the real page, and both are the "plausible wrong number" class:

1. **The new table column's header was in the wrong place.** The `<th>` went in at the end of the
   header row and the `<td>` in the middle, so `FROM LAGNA` sat over the tara chips and `TARA` over
   the from-Moon numbers. Every value was correct and every value was under the wrong name — the
   §63/§65 failure exactly. Nothing in the suite looks at column order; the screenshot did.
2. **The card disagreed with the table above it about the Moon.** The transit table honours the
   page's minute stepper; this endpoint computed at local noon. At 22:56 the table said the Moon was
   in Shravana and the new card said Uttara Ashadha — 0.5°/hr is enough to cross a star boundary.
   `current_time` now threads through compute → route → model → service → page, and a test asserts
   every graha's star agrees with `get_transits` at the same instant.

A third thing looked like a bug and was not: the UI showed Saturn leaving Revati on **Oct 9** while
curl said **Oct 10**. Saturn crosses at 2026-10-10 00:45 IST = 2026-10-09 19:30 UTC — the same
instant in the headless browser's UTC and in the owner's zone. That is the viewer-timezone rule
working, not a drift.

### 75.5 The AI reading, and what a live run changed

First live run (qwen3.8, owner's chart) was dated, personal and correctly spotted that natal Rahu
sits in Swati — and then said Saturn's next star, Uttara Bhadrapada, brings "the intense,
transformative fire of the **Naga deities**". Ahir Budhnya is Uttara Bhadrapada's deity; the Nagas
are Ashlesha's. The model had the current star's imagery and nothing for the upcoming ones, so it
supplied a deity from memory and got it wrong.

Fixed with **data, not a prohibition**: every entry in `upcoming` now carries its own `deity` and
`theme`, the prompt prints them, and one line forbids naming any imagery not given above. The
re-run named Ashta Vasus for Dhanishta, the coiled serpent for Ashlesha and Savitar for Hasta — all
correct, all from the block. Both halves are pinned by tests.

The prompt also declares the computed block **AUTHORITATIVE**, for the §2.7 reason: a chakra
reading once contradicted its own input when the numbers were merely offered to it.

### 75.6 Claim checking — deliberately unchanged, and why

`claim_check.py` already extracts and verifies nakshatra claims, but against
`planetary_positions` — the **natal** chart. A transit-frame claim checked against natal facts
would manufacture contradictions, which is why `_SKIP` already exempts any sentence containing
transit / transiting / gochara / ingress.

This reading is generated through `_complete` without a `check` dict, exactly like every other
panel reading (chakras, gochara-phala, Varshaphal), so **nothing new is checked and nothing new is
mis-flagged**. The prompt instructs the model to write "transiting" so that any text that later
reaches the Ask path lands in the `_SKIP` frame guard.

Giving the checker a genuine *transit* frame — a second fact table, so "Saturn is transiting
Revati" could be verified rather than skipped — is real work and belongs in its own section, not
smuggled in here. Flagged, not done.

### 75.7 What shipped

| Surface | |
|---|---|
| Engine registry | n/a — not a dasha or varga; no `SUPPORTED_*` entry exists for a transit view |
| Compute | `get_nakshatra_gochara` + `_planet_arc_spans` / `_nakshatra_spans` in `compute_transits.py` |
| REST | `POST /api/astrology/nakshatra-gochara` |
| AI tool | `get_nakshatra_gochara` — handler, `_Tool`, `_DISPLAY` (Timing), `SECTION_TOOL` |
| Prompt | `_build_nakshatra_gochara_prompt` + `analyze_nakshatra_gochara` + `POST …/nakshatra-gochara-analysis` |
| Prompt/context | n/a — not seeded into every reading; it is a section tool, reachable on demand |
| UI | `components/NakshatraGochara.js`, a TARA column on the Transits table, styles in `Nakshatra.css` |
| Dashboard search | `FEATURE_ALIASES.transit` keywords + a `FEATURE_SUBITEMS` entry |
| Essentials/Everything | n/a — deliberately ungated: tarabala is *more* legible to a newcomer than the Ashtakavarga column beside it, not less |
| Help/FAQ | `featNakshatraGochara` → `/transit` |
| i18n | `nakGochara.*` (22 keys) + the help pair in `en.json`; hi/sa fall back |
| Tests | `tests/test_nakshatra_gochara.py` — 48 tests |
| Reading history | `nakshatra_gochara` in `conversations.SOURCE_META` → `/transit` |

`routes_snapshot.json` regenerated for the two new routes (**regenerate it with `indent=1`** — the
default `indent=2` rewrites all 2,275 lines and destroys the reviewable diff that is the whole point
of the snapshot).

**1081 backend tests green**, up from 1030: 48 in the new file, plus 3 that appeared without being
written — `test_no_tool_ships_a_sign_index_to_the_model` and two `test_handler_globals_resolve`
cases picked the new tool and both new routes straight off the registries they parametrize over.
That is the "test the class, not the instance" machinery doing its job. **240 frontend tests green**,
lint clean, and the page driven end-to-end in a browser against the owner's chart with a real
Ollama reading generated.

### 75.8 What it answers

The post that started this claimed Saturn retrograde in Revati and left every date implied. For the
owner's chart the app now states: Saturn entered Revati **2026-05-17**, leaves **2026-10-10**,
turns back into Uttara Bhadrapada, re-enters Revati **2027-02-08**, reaches Ashwini **2027-06-03** —
and that Revati counted from the owner's Magha birth star is **Parama Mitra**, the best of the nine.
Dated, falsifiable, and about one person.

## §76 The newcomer's first minute — from sign-up to a personal answer (owner ask 2026-09-26) — ✅ SHIPPED 2026-10-06 (§81)

> *"for a newcomer who is not an astrology expert but just wants to come and learn about his own
> future. Can we build something which is easy for him to setup and use the tool. I know many site
> provide walkthrough."*

Everything below is **proposed, not built**. Written down for future implementation; nothing here is
decided beyond the principle in 76.1.

### 76.0 What a first-time visitor sees today

Landing → Register → `ProfileSelectionPage` form → Dashboard. That's four screens before anything
personal appears, and then a grid of tiles named in Sanskrit.

- **Already good (verified 2026-09-26, don't rebuild):** timezone and coordinates are auto-filled
  from the place search, with the manual fields tucked under an "advanced" `<details>`. New accounts
  already start in **Essentials** (`resolveUiMode()`; only pre-split accounts are grandfathered into
  Everything, `SettingsContext.js` ~L300). "Unknown birth time" is already an option in the
  time-accuracy select. `config/help.js` already maps every page route to its "what does this page
  do?" entry.
- **The gap:** the form still asks for profile name, full name, notify email and current location
  in the same breath as birth details. After saving, nothing explains *what the person is looking
  at* or *what to do first*. Help exists but only if you go looking. No part of the app is ever
  addressed to someone who has never heard the word "dasha".

### 76.1 The principle: a first answer, not a product tour

A "step 1 of 8: this is the sidebar" walkthrough teaches the tool. A newcomer doesn't want the tool.
They want to know *what their chart says about them*. So the target is **one meaningful, personal
answer within ~60 seconds of arriving**, with the teaching following from there. Every item below is
judged against that.

### 76.2 (P0) ✅ (built — §81) Three-question onboarding flow

- [x] ✅ One question per screen: *When were you born?* → *What time?* (with a prominent "I'm not
      sure") → *Where?* (the existing place search/map picker). Timezone stays invisible.
- [x] ✅ "I'm not sure" goes straight into Unknown Birth Time mode with a friendly line ("we'll focus
      on what doesn't depend on the exact minute"), not a validation error.
- [x] ✅ Current location comes from the browser (the viewer-location rule: never the server clock or birth place
      stays in force). Profile name defaults to the person's name. Notify email and similar fields
      are deferred to Settings or the §76.4 checklist.
- [x] ✅ Shown only for an account with **zero profiles**. The existing form remains for adding a
      second profile, importing, and for experienced users.

### 76.3 (P0) ✅ (built — §81) "Your chart in plain words" — the payoff screen

- [x] ✅ Three cards: **Rising sign**, **Moon sign**, **Birth star**. Each gets one plain-language
      sentence, with the Sanskrit term shown small and explained beside it, never alone.
- [x] ✅ **"The chapter you're in now"**: the running Mahadasha/Antardasha as a life chapter with
      start and end dates. This is the most future-shaped, easy-to-grasp thing Jyotish offers.
      Level names follow JHora (L2 Antardasha, L3 Pratyantardasha).
- [x] ✅ **Three starter questions** that open Ask with the question filled in (e.g. "What does
      this year hold for my career?", "What are my natural strengths?", "When is a good time for
      big decisions?"). The Ask SSE/detached-job path already handles slow answers.
- [x] ✅ Card sentences come from **computed data + reference tables**, not an LLM call, so the
      screen is instant and costs nothing. The AI enters only when the person asks.
- [x] ✅ Reachable later (e.g. a "Start here" tile in Essentials), not a one-shot screen.

### 76.4 (P1) ✅ (built — §81) A "first week" checklist instead of a tour

- [x] ✅ A dismissable dashboard card: ☐ See your chart explained ☐ Ask your first question
      ☐ Turn on the daily digest ☐ Learn what a dasha is (the 2-minute Learn quiz). It hides itself
      when everything is done. Progress is stored as a synced preference, not only localStorage.

### 76.5 (P1) ✅ (built — §81) Short in-context hints from content that already exists

- [x] ✅ The first visit to any page shows **one** dismissable line ("What am I looking at?") sourced
      from the existing `help.js` route→entry mapping, so there's no new copy per page. It's
      remembered per page, and it can be switched off globally in Settings.
- [x] ✅ Glossary tooltips on jargon (Lagna, Dasha, Nakshatra, Gochara, Yoga…). A single definitions
      table keyed like the i18n data layer (read `docs/I18N_DATA_LAYER_DESIGN.md` first) so the
      definitions translate too.
- [x] ✅ *Not needed — nothing required element highlighting, so no driver.js (§81.3).* Only if element highlighting is really needed: **driver.js** (small), not react-joyride.
      It must be lazy-loaded, and `bundleSplit.test.js` must stay green (§74).

### 76.6 (P1) ✅ (built — §81) Careful framing for alarming results

- [x] ✅ Mangal Dosha, Sade Sati, Kaal Sarp and similar stay **off the first-run screen**. Where they
      do appear to a newcomer they carry context ("common: roughly 1 in 3 charts…") and remedies are
      offered calmly, not urgently.
- [x] ✅ A short, honest statement near the payoff screen that astrology is interpretive and readings
      are guidance, consistent with the claim-checker/citation stance (§69).

### 76.7 (P2) ✅ (owner said yes 2026-10-06; built — §81) Try before signing up

- [x] ✅ Let the landing page take birth details and show the §76.3 payoff screen **without an
      account**, and offer sign-up to save it and ask questions. This is likely the biggest single
      reduction in drop-off.
- Costs and guard-rails if we do it: anonymous compute needs rate limiting, nothing gets persisted
  server-side until sign-up (hand the details over at registration), and **AI stays behind login**
  because LLM calls cost money.

### 76.8 How we'd know it worked

- [x] ✅ Funnel events: landing → details entered → payoff seen → first Ask question → returned on
      day 7. The headline metric is **time-to-first-personal-answer**. Surface it on the admin
      Overview (§44) as counts, not per-user content.

### 76.9 Open questions for the owner — ✅ answered 2026-10-06 (see §81)

1. **Try before sign-up (76.7):** are we open to anonymous chart computation, or does an account stay
   required?
2. **Who is "the newcomer"?** Indian users who know "rashi" but not "dasha", or global users who know
   nothing? This sets the tone and the terms ("Moon sign" vs "Rashi").
3. **Scope of the first slice:** proposed as 76.2 + 76.3. Everything after that is follow-on work.
4. Did "easy to set up" also mean **self-hosting** (someone installing and running this themselves)?
   If so, that's a separate section (Docker one-liner, `.env` defaults, first-admin bootstrap).

When this is built, run the standing wire-a-feature pass (the `wire-a-feature` skill): Help/FAQ,
search, i18n, tests, docs.

---

## §77 Slow local answers — never lost, never invisible (owner report 2026-09-26) — ✅ SHIPPED 2026-09-26

**The report.** On the NAS (jyotirai.win behind a Cloudflare Tunnel, `qwen3.8-64k` on the
LAN GPU box) the first Ask question worked and the follow-up failed with *"network error"*;
on the iPhone a killed Safari tab lost the answer; and once that was fixed, a question left
mid-answer looked lost — it isn't saved until it's answered, so History didn't have it either.

**What was actually wrong** (from the Ollama journal, lined up against the backend's UTC logs):

1. **Cloudflare cuts a silent stream.** The tool loop's rounds were not streamed, so the SSE
   connection carried no bytes for ~2 min; the tunnel dropped it at a fixed 2m4s, the
   generator was cancelled, and Ollama logged a 500 (`srv stop: cancel task`) mid-generation.
   The 44 JSON AI endpoints had the same exposure (Cloudflare answers 524 past ~100 s).
2. **Our own 300 s httpx timeout covered the whole generation** on every non-streamed Ollama
   call — tool rounds, the tool loop's *forced final answer*, and `_call_ollama` (all the
   one-shot readings). Answers were cut at exactly 5m0s. The "model unavailable" path then
   showed round 2's preamble as if it were the answer.
3. **Tool rounds never sent `think: false`**, unlike every other Ollama call — qwen3 spent
   thousands of tokens deliberating per round.

**What shipped** (three commits):

- `ask_jobs.py` — Ask/transit chat generations run as detached jobs; the SSE response only
  follows one, with a `: ping` heartbeat every 15 s and `id:` sequence numbers.
  `GET /api/astrology/ask/jobs/{id}?after=N` re-attaches (replays exactly what was missed),
  `DELETE` is the Stop button (closing the stream no longer stops the model).
- `detached_http.py` — ASGI middleware for the 44 JSON AI endpoints: `X-Detach: 1` → run in the
  background, answer `202 {detached_job}`; `GET /api/ai/jobs/{id}` long-polls (≤25 s) and returns
  the handler's own response verbatim. The client (an axios interceptor in `services/api.js`)
  does this for every AI call transparently; pending job ids live in `ai_pending_jobs` so an
  identical request after a tab kill collects the same job instead of re-asking the model.
- `_ollama_collect()` (`llm/providers/ollama.py`) — **every** Ollama call streams and assembles;
  the timeout now bounds only a silence between chunks. `think: false` everywhere.
- `ai_activity.py` — the server-side record of each job (title, page, profile, status, and the
  id of what it saved). `GET /api/ai/activity`, `POST /api/ai/activity/{id}/seen`. The saved
  item is tied to its job by a **context variable** set inside the job's task and read by the
  four persistence points in `conversations.py` — none of the 44 handlers changed.
  A result a reader watched arrive (live SSE follower / poll in flight, or delivered by one) is
  marked seen, so nobody is told about an answer already on screen.
- UI: an **activity pill** in every page header (`components/AiActivity.js`, one shared poll in
  `hooks/useAiActivity.js`: 5 s while running, 60 s idle, instant on a `jyotir:ai-activity`
  nudge); History's **"In progress"** card; a ticking clock + "still working" hint and a
  "reconnecting" state on Ask; the Ask page resumes from the server, not just localStorage.
  Help/FAQ `aiLongWait`.

**Traps.**
- Both job registries and the activity list are **in-process** — the backend must stay at one
  uvicorn worker. A restart loses running jobs (finished answers are already in History).
- A new AI endpoint must match `DETACHABLE` (backend) **and** `DETACHABLE_AI` (api.js);
  `tests/test_detached_http.py` scans every handler's source for `llm_service.<x>(` and fails.
- Never add a non-streamed Ollama call; use `_ollama_collect`. Test fakes need `stream()`.
- **Known gap, not from this work:** `/predictions` and `/learn` don't restore a saved reading
  (`?reading=`), so opening a prediction/quiz item — from History or the pill — lands on an
  empty form. Possibly also a nakshatra-gochara reading on `/transit`. Fix in their pages.

**Tests.** `test_ask_jobs.py`, `test_detached_http.py`, `test_ai_activity.py` (incl. the real
`conversations.save_reading` inside a detached job), `hooks/useAiActivity.test.js`; provider fakes
in `test_llm_providers.py` stream. Verified in the browser against a local model: pill while
running on another page, "In progress" in History, "ready" → opens the saved answer.

### §77.1 "Your answer is ready" push

`ai_ready_push.py` registers an `ai_activity.on_finish` listener: when a job finishes (or fails)
with **nobody watching**, it waits a 20 s grace, and if the result still hasn't been seen, sends a
browser push that opens the saved answer (`<route>?reading=<id>&profile=<id>` — both existing
deep links). Only for users with the digest's `push` channel on; new pref `ai_ready` (default on,
Settings → Notifications, shown only while push is on). A stopped job sends nothing.
Tests: `test_ai_ready_push.py` (watched / seen during grace / push off / pref off / cancelled all
stay silent; the link and title per kind).

## §78 Birth details held back from hosted AI (owner ask 2026-09-28) — ✅ SHIPPED 2026-09-28

**Ask:** obfuscate private information sent to external models. Owner picked from a menu:
drop what the model doesn't use (yes, per-user configurable; a local model is sent everything),
name swapping (no — keep it simple), free-text PII scrubbing (no), rounding degrees (no — reversing
a chart to a birth moment is too much effort to be the threat), local-only "private mode" (no —
just disclose), provider retention (disclose the Gemini free-tier training note), admin counts (yes).

**What reaches a hosted model now (default):** the computed chart, the profile name, the user's
own text and tool results — but the birth **date** (replaced by the age), **time** and **place +
coordinates** are withheld. Settings → AI → "What hosted AI models may see" has three
checkboxes (synced prefs `ai_share_birth_date|time|place`, default off, pushed immediately).

**How:** `llm/privacy.py` redacts at the four send points in `llm_service.py`
(`_complete_once`, `stream_answer`'s generator, `_chat_once_on`, `_complete_chat_once`) — not in
the prompt builders, so a new reading can't forget it. The policy rides on `ModelConfig.privacy`
(set in `deps._resolve_cfg` from prefs + the request body's own birth details, and in
`digest._digest_cfg`), copied onto fallbacks — a busy local GPU falling back to Gemini is redacted.
No policy = everything withheld (fails closed). "Self-hosted" is judged by the endpoint's host
(loopback/private/CGNAT/single-label/.local/.internal, plus `SELF_HOSTED_LLM_HOSTS` env for e.g.
a Tailscale MagicDNS name), so Ollama pointed at a cloud host counts as hosted.
Passes: labelled "Date/Time/Place of Birth:" lines; birth objects (dicts with dob/tob) in JSON tool
results — a muhurta's own location is left alone; the request's date/place as bare text.
**A bare birth time is deliberately not replaced** — "10:45" is equally a muhurta window.

**Admin:** Overview → "AI requests by provider · 30 days" (`ai_outbound.py`, daily counts only,
no user field; in test_admin's NOT_PER_USER allowlist). **Help:** Privacy → `privAiProviders`;
`aiWhatItSees` corrected. Tests: `tests/test_privacy.py` (redactor + every send point, hosted vs
local, captured at the adapters / HTTP client).

---

## §79 Consolidation — ~40 pages into a dozen hubs, and the docs into one place (owner ask 2026-10-05) — ✅ SHIPPED 2026-10-05/06

**Ask:** "we have lot of information in all different places, some should be together." A review
(2026-10-05) found two kinds of scatter: pages that are one idea split by build order (four return
charts, two reports, two record lists, three "sky now" pages), and the **same data shown on two
pages** (Shadbala, Argala, Karakas, Sade Sati, Nadi, the chart of the moment). The docs have the same
shape: six files about one location-search feature, a 2,300-line README, an 8,300-line todo whose
open work is three items, and `web/docs/` gitignored so none of it is even committed.

### 79.1 The hub mechanism (P1) — how pages become one place without breaking a link — ✅

A **hub** is a set of existing routes that share one entry in the drawer/dashboard and a section
strip under the page header. Every page keeps its own URL, so AI readings, digests, notifications,
bookmarks and `?tab=` deep-links that point at `/gochara` or `/varshaphal` keep working — nothing
redirects. Pages keep their own in-page `?tab=` bars; the hub strip is route links (`<nav>` +
`aria-current`), not a second tablist, so the two never fight over `?tab=`.

- `config/features.js` stays the ONE registry: a feature gets `hub: "<hubKey>"`; `HUBS` holds only
  the hub's own icon/gradient/group; members are derived from `FEATURES` in order (first = leader).
- Drawer + dashboard render **entries** (hubs collapsed + standalone features). Search still finds
  individual pages, so typing "gochara" lands on Gochara-phala, not on a hub you then have to search.
- Essentials: a hub shows if any member is `simple`; its tile/drawer link opens the first simple
  member; the strip hides advanced members unless you're on one (deep-links never dead-end).
- `PageHeader` renders the strip from the path — zero per-page edits.

### 79.2 The hubs (P1) — ✅

| Hub | Members (leader first) | Section |
|---|---|---|
| My Chart | Birth Chart · Houses (Bhava) · Birth Star · Strength · Deep-Dive · Sensitive Points | start |
| Your Periods | Today · Fortnight · Month · Varshaphal (solar year) · Tithi Pravesha (lunar return) | start |
| Other Systems | Jaimini · KP · Nadi Karakas · Bhrigu/Nadi Markers · Chakras | chart |
| Reports | Life Report (read) · Full Report (print/PDF) | chart |
| Dasha & Timeline | Dasha · Life Timeline | timing |
| Transits | Transits · Gochara-phala · Sade Sati · Ephemeris | timing |
| Sky & Panchanga | Almanac · Vedic Clock · Pancha Pakshi · Chart of the Moment | calendar |
| Relationships | Compatibility · Compare | relationships |
| My Notebook | AI History · Astro-Journal | practice |

Standalone: Dashboard, Ask, Muhurta, Remedies, Prashna, Learn, Rectify, Settings.
Chakras moves out of "calendar" (it never was one). Drawer goes from ~40 rows to ~17.

### 79.3 Duplicated content — one home each — ✅ SHIPPED 2026-10-06
- **Chart Deep-Dive** stops repeating four things and links to their one home with a "Looking for
  something that used to be here?" card: Shadbala → Strength › Composition; chara karakas → Jaimini;
  special lagnas & upagrahas → Sensitive Points › Special (same `get_chart_details` data); graha
  drishti → Birth Chart › Aspects. The Chart-factors card is now just Arudha padas (their only plain
  list). Two fewer API calls on the page (`getShadbala`, `getAspects`).
- **Strength › Composition** gains the numeric Shadbala table that lived on Deep-Dive, so nothing was
  lost. **Its caption states the units**: components are virupas (shashtiamsas), total/required are rupas
  — the old Deep-Dive table mixed the two with no label (255.5 next to 9.05).
- **Argala — a real bug, found by the dedupe.** Two computations: `get_argala` (Sensitive Points) and
  `get_jaimini` (Jaimini page, the `get_jaimini` AI tool, the Jaimini AI reading). The engine's
  `house.get_argala` rows are indexed by HOUSE from the Lagna; `get_jaimini` indexed them by SIGN
  (`lagna_sign + h - 1`), offsetting twice, so for every non-Aries Lagna the AI and the page reported
  another house's argala as the 1st's and 7th's. Owner chart (Taurus): Jaimini said Moon *obstructs*
  the 1st; the Moon is in Leo, the 4th — it *causes* argala. Fixed in `compute_kp.py` (`argala_all[h-1]`);
  `tests/test_argala_agreement.py` pins the two computations to agree on both reference charts (both
  non-Aries — the case the bug hid in). The Jaimini page's 2-row table → a link to the 12-house table;
  the Jaimini AI reading still gets (now correct) 1st/7th rows.
- **Sade Sati**: the Timeline's Saturn band stays (an overview is the timeline's job); its "what's
  running" panel links to `/sade-sati` for the cycles in full.
- **Chart of the Moment ↔ Prashna**: Now gets an "Ask a question of this moment (Prashna)" button.
- Karakas: Nadi Karakas are a different set (Nadi significators), not a duplicate — left alone.
- `/predictions` → **Topic Reading** in the Reports hub (owner call 2026-10-06) — see §79.7.
- Help: `featAdvanced` rewritten (says where the four things went), `featStrength` mentions the table.
  Tests: backend 1152 pass (+3), frontend 360 pass. Browser-verified every new link lands
  (`/strength?tab=composition` 7-row table, `/sensitive-points?tab=argala`, `/sade-sati`, `/prashna`).

### 79.4 Docs (P1) — ✅ (one item left to the owner)
- `web/README.md` 2,333 → 66 lines: what it is, quick start, the hub table, and a docs index. The rest
  moved **verbatim** (one regrouping, no rewrites except where stale) into:
  - `docs/FEATURES.md` — overview, cross-cutting features (AI, view modes, dashboard, settings, help,
    digests, location, API/MCP), then the feature reference **regrouped under hub headings**, with a
    one-line entry for each page that had none (Nakshatra, Strength, Gochara-phala, Sade Sati, Jaimini,
    KP, Nadi, Timeline, Now, Compare, Journal, Learn, the fortnight/month digests, Tithi Pravesha).
  - `docs/SETUP.md` (install, `.env`, AI models, deployment, troubleshooting — absorbs QUICKSTART),
    `docs/ARCHITECTURE.md` (structure, dev notes, testing + the feature registry), `docs/API.md`.
  - Dropped: the "Frontend Pages" list (listed 17 of ~50 routes; the hub table replaces it) and
    "Future Enhancements" (multi-language, SVG charts, sharing… all long shipped).
  - Stale counts fixed: "14 other dasha systems" → 18 (`SUPPORTED_DASHAS` has 18 besides Vimsottari).
- `docs/LOCATION_SEARCH.md` replaces the six location notes + `QUICKSTART.md` (moved to
  `docs/archive/`, still ignored). They described a local city CSV and a Google Maps scraper; the code
  is Nominatim + timezonefinder, so this was written fresh from `compute_geo.py`/`routes/misc.py`.
- `web/.gitignore` allow-lists every new doc — `docs/*` is ignored wholesale, so an un-listed doc
  silently never reaches git. **Add new docs to that list.**
- **Not done, on purpose:** splitting shipped sections out of this file — 24 code comments cite
  `todo.md §N`. An "Open work" index at the top instead.
- `wire-a-feature` skill row 12 now points at `docs/FEATURES.md` (under the right hub); row 7 mentions `hub`.
- Repo-root `cmd.txt`, `test_log.txt`, `features_per_book.txt` — **owner: keep** (2026-10-06).

### 79.5 Help / FAQ (P1) — ✅
- `dashboardLayout` rewritten for sections + hubs (en, hi, sa).
- New `whereIsPage` ("I can't find a page I used to open — where did it go?"): every hub and its
  members, the strip, search, and that old links still work (en + hi; sa falls back).
- The "What each page does" tour is reordered into hub order with `// ── Hub ──` markers, so it reads
  the way the drawer does. Every page keeps its own entry — `help.test.js` still requires one per page.
- `aiHistory` says where History now lives (My Notebook).
- `help.test.js` search coverage: "my notebook", "your periods", "where did".

### 79.6 What shipped, the traps, the tests
- **Files:** `config/features.js` (`HUBS`, `hub` on 32 features, `hubMembers`/`hubForPath`/
  `visibleHubMembers`/`navEntries`), `components/HubNav.js` + `styles/HubNav.css`, `PageHeader.js`
  (mounts the strip), `NavDrawer.js` + `DashboardPage.js` (render entries), locales (`nav.hubs.*`,
  `dashboard.hubs.*`, en/hi/sa; `nav.dhasa` "Dhasa Periods" → "Dasha Periods" to match its tile).
- **Trap — two `?tab=` bars.** A hub as a tabbed page that embeds member pages would have clashed with
  members' own `?tab=` (Birth Chart, Compatibility, Chakras…) and doubled their headers. Route-link strip
  instead: zero member-page edits, no URL changes.
- **Trap — search.** Collapsing tiles must not collapse search: browsing renders hubs, a query renders
  pages (`searchFeatures` unchanged), else "gochara" would find only "Transits".
- **Trap — Essentials deep-link.** `/varshaphal` opened in Essentials shows "Today · Varshaphal" — the
  current page is always in its strip even when advanced.
- **Tests:** `features.test.js` → "hubs" (9): every `hub` resolves and has ≥2 members, members share
  the hub's group, labels exist, each hub listed once and no member alone, **every visible page is
  reachable from the drawer or a strip** (the class test), leader choice per mode, deep-link member kept,
  drawer ≤ 20 entries. Frontend 348 → 360 tests, all pass.
- **Verified in the browser** (Playwright, owner chart): Essentials dashboard 9 tiles (unchanged count, now 7 of
  them hubs), Everything 15 (was 38); drawer 16 rows (was 39); `/varshaphal` strip = Today · This Fortnight ·
  This Month · Varshaphal · Tithi Pravesha with Varshaphal current; clicking This Month lands on
  `/monthly-digest`; search "gochara" → Transits + Gochara-phala; at 390 px the strip scrolls
  sideways and the page doesn't (scrollWidth 390).

### 79.7 `/predictions` → Topic Reading, in Reports — ✅ SHIPPED 2026-10-06 (owner call)
- **What it was:** the app's original form — hand-typed birth details + LocationSearch, ignoring the
  selected profile; a copy of the Birth Chart positions and of the Transits table; no `PageHeader`
  (so no drawer, help or hub strip); and it ignored `?reading=`, so every "Prediction" in AI History
  reopened onto an empty form. Routed, linked from nowhere.
- **What it is:** `PredictionsPage.js` rewritten as **Topic Reading** — the selected profile, the shared
  header (Reports strip: Life Report · Full Report · Topic Reading), topics as the shared tab bar
  (`?tab=general|career|relationships|health`, deep-linkable), the AI panel, RecentReadings, and
  History restore *under the topic it was written for*. Route unchanged (`/predictions`), so saved
  readings still land. Backend untouched except the History label ("Prediction" → "Topic reading").
- **Trap — restoring into a tab.** Setting `?tab=` inside the restore callback races the hook's own
  `?reading=` removal (last `setSearchParams` wins). Applied one render later, as KPPage does, with a
  ref so the topic switch it causes doesn't clear the text it is restoring.
- **Two lists in two languages:** the page's `TOPICS` must be a subset of `_build_prediction_prompt`'s
  topics (an unknown one silently becomes "general"). `tests/test_topic_reading_topics.py` parses the
  JS list and checks each topic gets its own focus line.
- Wired: `features.js` (`hub: "reports"`, aliases), `help.js` `featPredictions` + en text, en/hi strings
  (sa's stale form strings removed → fall back), Reports hub description, `whereIsPage`, README, FEATURES.md.
- **Claim checker — three false alarms found by live career readings** (each would put "statements do
  not match your chart" on a *correct* reading; all pinned verbatim in `test_claim_check.py`):
  1. "**Ghati Lagna (Gemini)** – 10th from Ghati … Capricorn" read as "Lagna is in Gemini/Capricorn".
     Special lagnas (Ghati/Hora/Bhava/Indu/Sree/Varnada/Pranapada/…) are now a frame-of-reference
     skip like Arudha/Karakamsa. Career readings are *told* to use the Ghati Lagna, so every one hit it.
  2. "The 3rd house (where 10th lord resides) and the 1st house Mercury/Venus" made Mercury the 10th
     lord: a pending lord word is dropped once its bracket has closed (unbalanced `)` in the gap).
  3. "Mercury/Venus … these are the primary lords of the 1st and 2nd" made Venus the 2nd lord: a plural
     back-reference (these/those/they/them/respectively) is not bound to the last planet. "both"/"each"
     deliberately left out — "Mercury, which rules both the 8th and 11th" must still be judged (test).
  Live re-run after the fixes: clean. Backend 1149 → 1166 tests across §79.3/79.7, frontend 360.

---

## §80 Every page mounted in a test, and CI (§68.2 + §68.3) — ✅ SHIPPED 2026-10-06

### 80.1 The page harness — `frontend/src/pages/pages.smoke.test.js`
- Discovers every `*Page.js` (50 files, 51 components) and mounts each with React 18 `createRoot` +
  `act` in a `MemoryRouter` at its real route — **no new dependency** (`@testing-library` would have
  meant an `npm install` and a lockfile the repo doesn't track).
- Two modes, both real: API **down** (no response) and **rejected** (400 + `detail`, what the routes send
  on `status != success`). Asserts: no render error, no request loop, non-empty render. Plus: every hub
  member renders its hub strip with itself `aria-current` (the §79 class test, through real pages).
- A "200 with `{}`" mode was tried first and **dropped**: it crashed Deep-Dive, Chakras, Timeline and the
  admin overview, but the routes never send that shape, so those were the stub's crashes, not bugs.
- **Traps, each one cost a hang or a false failure:**
  1. Context stubs returning a fresh object per call → AdminPage's `[user]` effect re-ran forever and the
     whole suite hung at 140% CPU with no output (jest's per-test timeout can't interrupt it). Stubs are
     built once. `timeout` on `npx` doesn't kill node either — use `timeout -s KILL node node_modules/.bin/…`.
  2. CRA's `resetMocks: true` wipes every `jest.fn` implementation before each test → stubs returned
     `undefined` from the second page on ("reading 'then'"). Stubs are plain functions.
  3. `react-markdown` is ESM-only and CRA's Jest doesn't transform `node_modules` → the `Markdown`
     wrapper is stubbed. jsdom lacks `IntersectionObserver` (Landing) → stubbed.
  4. A request-loop guard (200 calls per mount) turns a refetch loop into a failure naming the method.
- Mutation-checked: a `boom.crash` injected into EphemerisPage fails all three of its cases.

### 80.2 Chart cell placement — `frontend/src/components/chartPlacement.test.js`
- Taurus-Lagna chart whose every planet carries a deliberately WRONG `house`; asserts each lands in the
  right North house (counted from the Lagna's sign) and South sign cell, sign labels per house, and the
  Lagna marker only in the 1st. `NorthIndianChart` `<g>` gets `data-house`/`data-sign`, South cells
  `data-sign`. Mutation-checked: making `signNumOf` read `house` fails all three.

### 80.3 CI — `.github/workflows/web-ci.yml`
- On push to main / PRs touching `web/**`, `src/jhora/**` or the workflow: **backend** (Python 3.11,
  `pip install -r requirements.txt`, `pytest tests` — no Mongo service, the suite never opens one) and
  **frontend** (Node 22, `npm install` — no lockfile is tracked —, `prettier --check`, `eslint
  --max-warnings=0`, tests). PyJHora's engine suite is a manual `workflow_dispatch` input.
- To make the format gate pass, three files were reformatted (`HelpPage.js`, `help.test.js`,
  `claimCorrection.test.js`) — formatting only.
- 🔴 **Not yet run on GitHub** — it runs on the next push; nothing has been pushed from here.

Frontend 360 → 502 tests (139 page mounts + 3 chart placement), backend 1166, lint + format clean.

---

## §81 The newcomer's first minute, built (§76) — ✅ SHIPPED 2026-10-06

**Owner answers to §76.9 (2026-10-06):** anonymous preview **yes**; the newcomer is **global, knows
nothing** (plain name first, Sanskrit beside it — "Moon sign · Rashi"); scope **everything in §76**;
"easy to set up" meant **end users only**, not self-hosting.

### 81.1 The first look — backend
- `AstrologyCompute.get_first_look` (`compute_reference.py`): Rising sign, Moon sign + birth star (with
  1-based `nakshatra_index`), and the running Vimsottari chapter (maha, antar, next antar, next maha)
  — **structured data only**, so the sentences are frontend i18n (I18N doc layer A). Built on
  `calculate_birth_chart` + `get_dashas`, the calls the Birth Chart and Dasha pages make — pinned by
  `test_first_look.py::test_agrees_with_the_birth_chart_and_dasha_pages`.
- **Honest about an unknown time:** Rising withheld; the Moon is computed at 00:00 and 23:59 of the
  birth date and `sign_certain`/`star_certain` go false if it moved (the owner's own date crosses
  Cancer→Leo and Ashlesha→Magha); dasha `approximate`. Rising `near_edge` within 2° of a sign edge.
- Routes (`routes/onboarding.py`): `POST /api/astrology/first-look` (signed in), `POST /api/public/first-look`
  (no account — strict validation, nothing stored, `ratelimit.public_check`: per caller from
  CF-Connecting-IP/X-Forwarded-For **plus a global hourly cap**, because the forwarded header can be
  forged), `POST /api/public/funnel` (anonymous beacons only — a client can't claim a milestone),
  `POST /api/onboarding/welcome-done`. Env: `PUBLIC_RATE_LIMIT_PER_MIN|PER_DAY|GLOBAL_PER_HOUR`.

### 81.2 Pages
- **/welcome** (`WelcomePage`): date → time (with "I'm not sure" → noon + `time_accuracy: unknown`) →
  place (existing search + map). Profile named after the account. Where `resumeProfile` and Register send
  an account with **zero** profiles; the full picker shows a "New here?" link when empty.
  `loadProfiles()` now returns **null on failure** — `[]` would have sent anyone on a network blip into
  the newcomer flow.
- **/start** (`StartPage`, feature `start`, tier simple, first tile): the four cards (`FirstLook`) +
  three starter questions that open Ask prefilled (`state.prefillQuestion`). No model call.
- **Trap — the dasha lord hangs off the star.** First draft said "Rahu period · approximate" for an
  unknown time; but if the star is uncertain the *lord* is (Ashlesha→Mercury, Magha→Ketu), not just the
  dates. The chapter is withheld then — `components/firstLook.test.js` pins it.
- **Landing preview** (`PreviewForm` in a new `#try` section): same cards, no account. "Save it" puts the
  details in **sessionStorage** (`config/previewHandoff.js` — this tab only, never a shared machine) and
  the welcome flow opens on a confirm step with them filled in. AI stays behind login.

### 81.3 Guidance
- **First-week checklist** (`ChecklistCard` on the dashboard; rules `config/checklist.js`, hook
  `hooks/useChecklist.js`): see chart explained / first question / daily digest / Learn quiz — each
  ticked **where it happens** (Start, Ask send, Settings digest on, Learn graded). Synced pref
  `onboardingChecklist`; newcomers only (account < 14 days), so existing users never see it.
  `mark` reads the latest value via a ref — a once-only effect with a stale list would erase another
  device's ticks.
- **Page hints** (`PageHint`, mounted by `PageHeader`): first visit shows the opening of that page's own
  Help answer (no new copy); dismiss is per page, synced (`hintsSeen`). `pageHints` = auto (newcomers
  only) / on (also restores dismissed) / off — Settings → General. Opening = first sentence, or two when
  the first is under 60 chars ("The best first stop." alone said nothing).
- **Glossary translates:** `lookupGlossary(term, t)` reads `glossaryTerms.<Term>` from the locale,
  English constant as fallback; tooltips and the Help glossary both use it; hi has the core ten.
- driver.js **not** added — nothing needed element highlighting.

### 81.4 Framing alarming results (§76.6)
- `scripts/dosha_prevalence.py` samples 5,000 birth moments (1940–2015, 14 cities, seed 76) through the
  app's own `get_doshas`; `dosha_prevalence.json` feeds `prevalence_percent` on every dosha, shown on a
  present one as "found in about N of every 100 charts, by the rules this app uses", plus a calm intro
  line on the dosha card. Sampling is checked against pure probability (Ganda Moola 22.0% vs 6/27 =
  22.2%; Ghata 9.1% ≈ 1/12; Guru Chandala 15.8% ≈ 2/12). `test_dosha_prevalence.py` fails if a dosha has
  no figure. Sade Sati intro now says everyone passes through it (~¼ of a lifetime).
- 🔴 **Owner call — Pitru Dosha fires for 88.8% of charts.** It is PyJHora's `pitru_dosha`: an OR of
  five broad conditions (one is "Sun/Moon/Rahu/Ketu associated with Mars or Saturn", aspects included),
  sourced in its docstring to a Times of India article. The prevalence line now tells the reader; whether
  to keep, narrow, or hide this dosha is a decision, not a fix.
- Mangal Dosha on the Compatibility tab has no prevalence line yet (that view uses its own cancellation
  logic, so the Birth Chart figure would not be the same rule).

### 81.5 Funnel (§76.8)
- `funnel.py`: daily counts (`funnel_daily`, no user field) + once-per-account milestones on the user doc
  (`onboarding.signup|welcome_done|payoff_seen|first_ask|returned_day7`). Hooks: register (both paths),
  first-look, Ask (both routes), `/api/user/profile` (returned after 7 days). Admin Overview → "Newcomer
  funnel · 30 days" with medians sign-up→Start page and sign-up→first question.

**Tests:** backend 1166 → 1194 (`test_first_look.py`, `test_first_look_tables.py` — frontend star table
== reference_data by position, `test_dosha_prevalence.py`); frontend 502 → 525 (`config/onboarding.test.js`,
`components/firstLook.test.js`, Start/Welcome in the page harness — whose API stub now covers **any**
`*Service` export, after `onboardingService` was missed). Browser-verified: anonymous preview → Save it →
register → /welcome confirm step → /start (Taurus/Leo/Magha) → starter question prefilled in Ask →
dashboard checklist 1/4 with "Start here" first; unknown-time path shows all four caveats; a dismissed
hint stays dismissed across reload.

---

## §82 Open follow-ups — collected 2026-10-06 — ✅ WORKED THROUGH in §83–§84; what remains is in §85

Gathered at the end of §79–§81 so nothing lives only in a chat or a commit message. The "Open work"
index at the top of this file mirrors this list. Owner calls are marked; everything else can be picked
up directly. Each item names where the detail lives.

### 82.1 Owner decisions 🔴
- [x] ✅ **Pitru Dosha fires for 88.8% of charts** (§81.4). **Decided 2026-10-06: narrow** — Sun-centred
      rule, now 31.5%. Shipped in §83.1. PyJHora's `dosha.pitru_dosha` is an OR of five
      broad conditions sourced to a Times of India article. Options: keep (the prevalence line already
      tells the reader), narrow to a classical subset, or hide it. Re-run `scripts/dosha_prevalence.py`
      after any change.
- [x] ✅ **New-page UI strings are English-only** (I18N doc §6.6). **Decided 2026-10-06: translate, Hindi
      first**; sa UI keys keep falling back to en. §79–§81 added English-first screens
      (Start here, Welcome, landing preview, checklist, page hints, Topic Reading, hub names' descriptions in
      sa). Steady state, or translate? If translate: hi first (sa falls back to hi only for engine text —
      UI keys fall back to **en**).
- [ ] ⏸ **(owner 2026-10-06: ignore for now)** **The `म्रृगशीर्षा` typo** in `src/jhora/lang/list_values_hi.txt` (I18N doc §4.5/§6.4): patch upstream
      file in this repo, or override in `frontend/scripts/name-locales.manual.json`.
- [ ] ⏸ **(owner 2026-10-06: not now)** **Vite migration** (§68 tail): declined 2026-09-10 partly because no component test would catch a
      build regression. §80's page harness now does — the blocker is gone; still optional.

- [x] ✅ **Done 2026-10-06 (§84) — owner: fix it; now 31.0%.** **Compatibility's Mangal rule flags 88.9% of charts** (§83.3). `_mangal_dosha` counts
      Mars in houses 1/2/4/7/8/12 from the Lagna, the Moon *and* Venus, so ≈1−(½)³ of charts qualify; 50.8%
      have it with no cancellation listed. The tab now shows both figures. Keep as is, or narrow (e.g. from the
      Lagna only, or count only uncancelled cases as Manglik)? Re-run `scripts/dosha_prevalence.py` after.

### 82.2 Check first 🟡
- [x] ✅ **Done 2026-10-06:** `web-ci` ran on push of 798fb4f and passed (checked via the public Actions API;
      `gh` isn't installed here). **CI's first run** (§80.3) — `.github/workflows/web-ci.yml` has never run on GitHub. After the next
      push: backend job (does `pip install -r requirements.txt` resolve on ubuntu/py3.11 with the ephemeris
      from git?), frontend job (`npm install` without a lockfile — pin if it flakes).

### 82.3 Translation work (P2)
- [x] ✅ **Done 2026-10-06 (§83.2).** **Hindi for the §81 screens**: `firstLook.*` (incl. the 12+12 sign sentences, 9 chapter lines; the 27
      star rows are pinned to `reference_data.py` by `test_first_look_tables.py`, so translate those as a
      separate `hi` table, not by editing `en`), `welcome.*`, `checklist.*`, `pageHint.*`, `preview.*`,
      `predictions.*` (Topic Reading). Blocked on the 82.1 decision.
- [x] ✅ **Done 2026-10-06 (§83.5) — 33/33.** **Glossary**: only 10 core terms have Hindi (`glossaryTerms.*` in hi.json); ~25 remain English.
- [x] ✅ **Done 2026-10-06 (§83.6) — owner: translate.** **Landing page copy is hard-coded English** (`LandingPage.js`), unlike the rest of the app — move to
      i18n if the landing page should follow the language picker.
- [ ] **(new 2026-10-06) Hindi Help answers** — ~190 of ~200 `help.a.*` have no Hindi, and page hints quote
      them, so most page hints stay English for a Hindi reader (§83.2). The largest remaining Hindi block;
      the rest of the app is also only partly translated (hi has 1,230 of 2,898 UI keys, counted 2026-10-06).
- [ ] **(new 2026-10-06) Compatibility verdict + cancellation reasons are English f-strings** in
      `compute_match._mangal_dosha` / `get_compatibility` (§83.3) — same class as the raja-yoga labels below.
- [ ] **Still English by design** (I18N doc §5/§6.5): Kendra-Trikona raja-yoga labels (our own f-strings),
      panchanga limb values, Ashtakoot koota names.

### 82.4 Product gaps noticed while building (P2)
- [x] ✅ **Done 2026-10-06 (§83.3) — 88.9% / 50.8%.** **Mangal Dosha on Compatibility has no prevalence line** (§81.4) — that tab uses its own cancellation
      logic, so the Birth Chart figure isn't the same rule; measure it with that function before showing a
      number.
- [x] ✅ **Done 2026-10-06 (§83.4): + wealth, education, travel.** **Topic Reading's topics** are four (general/career/relationships/health) because that is what
      `_build_prediction_prompt` knows. More (finance, education, travel) need prompt entries first —
      `test_topic_reading_topics.py` fails if the page offers a topic the prompt doesn't know.

- [ ] **(new 2026-10-06) Upstream report:** PyJHora `dosha.pitru_dosha` condition #2 says "Ketu in the 4th"
      but tests planet id 7 (Rahu) (§83.1). We no longer use the predicate; worth filing upstream.

### 82.5 Hardening (P3)
- [ ] **Anonymous rate limit is in-process** (`ratelimit.public_check`): resets on restart, not shared across
      workers. Fine for the single uvicorn worker; move to Redis if scaled out.
- [ ] **Per-caller key comes from forwarded headers** (uvicorn runs without `--proxy-headers`): a client
      reaching the origin directly could forge CF-Connecting-IP. The global hourly cap is the floor; if the
      origin is ever exposed, trust only Cloudflare's ranges.
- [ ] **Funnel beacons can be inflated** by anyone posting `landing_view` (rate-limited, counts only — no
      data risk). If the counts start to matter, sample or dedupe by session.
- [x] ✅ **Done 2026-10-06 (§83.7).** **Page harness tests failure modes only** (§80.1). A "realistic payload" mode (recorded fixtures per
      endpoint) would catch a page that crashes on a real-but-unusual response — the empty-`{}` mode was
      dropped because the routes never send that shape.

---

## §83 Working through §82 (2026-10-06)

Owner decisions taken 2026-10-06 (§82.1): narrow Pitru Dosha; translate the §79–§81 screens, Hindi
first; leave the `म्रृगशीर्षा` typo for now; no Vite migration for now. CI's first run (§82.2) was already
green on 798fb4f.

### 83.1 Pitru Dosha — our own, narrower rule — ✅ SHIPPED 2026-10-06
- **What.** `get_doshas` no longer calls `dosha.pitru_dosha`. `_pitru_reasons` in
  `astrology/compute_strength.py` keeps only the Sun-and-9th core: **the Sun or Rahu in the 9th house,
  or the Sun in one sign with Rahu or Ketu**. The Moon conditions (mother, not father), Ketu-in-4th and
  the Venus/Mercury cluster are dropped. The description states the rule and names what fired
  ("In this chart: the Sun shares a sign with Rahu."), in English and Hindi (sa → hi).
- **Measured, not asserted** (same sampler as `scripts/dosha_prevalence.py`, seed 76, n=5000):
  upstream rule 88.8%; without its condition #3 ("Sun/Moon/Rahu/Ketu associated with Mars or Saturn",
  67.9% on its own) still 59.1%. That's why the first proposal ("drop #3") went back to the owner;
  the Sun-centred rule measured 31.6% in the scratch run and **31.5%** through `get_doshas` itself, which
  is the figure in `dosha_prevalence.json` and the one users see.
- **Traps.**
  - PyJHora's Hindi (and other language) Pitru text explains *its* five conditions, so in non-English
    it would contradict our verdict. Pitru therefore never takes `get_dosha_details` text; ours is en+hi.
  - Upstream bug, routed around rather than patched: condition #2's docstring says "Ketu in the 4th"
    but the code checks planet id 7, which is **Rahu**. Moot for us now that #2 is dropped; noted for an
    upstream report.
  - Signs, not degrees: "with Rahu" means the same sign, as upstream's condition #5 does.
- **Tests.** `tests/test_pitru_rule.py`: each kept condition fires alone, and the 9th is counted from the lagna;
  every dropped upstream condition is asserted to fire *upstream* (so the fixture is real) and not
  under ours; en/hi descriptions; `get_doshas` matches the predicate for CHART1 in both languages; the
  stored prevalence must sit in 25–40% (a figure back near 90 means the json was regenerated against
  the old rule).
- **Help/FAQ:** `help.a.yogaAndDosha` now says a present dosha carries a measured prevalence and why
  Pitru's rule is narrower. **Docs:** FEATURES.md onboarding "Calm framing" bullet.

### 83.2 Hindi for the newcomer screens (§82.3) — ✅ SHIPPED 2026-10-06
- **What.** 214 new `hi.json` keys: all of `firstLook.*` (title/intro/card labels, 12 rising + 12 Moon
  sentences, 9+9 chapter lines, caveats, starters, and a **Hindi copy of the 27 star rows** — the
  "separate hi table" §82.3 asked for; `test_first_look_tables.py` reads only `en.json`, so it keeps pinning
  the English to `reference_data.py`), `welcome.*`, `checklist.*`, `pageHint.*`, `preview.*`, plus the
  labels the new Help answers point at (`nav.start`, the Start tile, Settings → `tabs.general`,
  `general.pageHints*`) and four Help entries (`whereToStart`, `featStart`, `tryWithoutAccount`, `firstWeek`).
  `predictions.*` (Topic Reading) was already in Hindi.
- **Consistency choices.** "पन्ना" for page (the file's existing word, 10:1 over "पेज"); "दैनिक डाइजेस्ट" because
  that is what the Notifications toggle the checklist points to already says; the landing heading is quoted
  in English in the Hindi Help answer because `LandingPage.js` is still hard-coded English.
- **Checks.** A merge script added keys only where hi had none and failed on any `{{placeholder}}` set that
  differs from en (none did); prettier clean; frontend config/components/i18n suites 325/325.
  Browser (Playwright, `lang=hi`, owner's chart): /start shows वृषभ / सिंह / मघा 4 में से पाद 1 with the Hindi
  star line, Rahu chapter with Hindi dates, Hindi page hint; dashboard checklist "आपका पहला सप्ताह · 4 में से
  1 पूरे"; Doshas tab shows the new Hindi Pitru text (absent for the owner under the narrowed rule).
- **Known wrinkle.** In Hindi the Moon card reads "चंद्र राशि · राशि": the plain label and the Sanskrit term are
  the same word. The term is the small grey glossary link, so it reads as label + term; left as is.
- **Left (still §82.3):** Hindi Help answers are ~190 of ~200 missing, and page hints quote them, so most
  page hints stay English in Hindi. Glossary (~25 terms), landing page, and the by-design English names.
- **Help/FAQ:** `languageAndTheme` now says plainly that Hindi doesn't cover every screen yet. **Docs:**
  FEATURES.md onboarding list; I18N doc §6 items 4 and 6 decided, plus the Pitru exception under §5.

### 83.3 Mangal Dosha prevalence on Compatibility (§82.4) — ✅ SHIPPED 2026-10-06
- **What.** `_mangal_dosha` moved, unchanged, from inside `get_compatibility` to module level in
  `astrology/compute_match.py`, so `scripts/dosha_prevalence.py` measures **the function the tab calls** on
  the same 5,000 sampled births (no extra rng draws, so every earlier figure reproduced exactly). Stored under
  `compatibility.mangal` in `dosha_prevalence.json`; `get_compatibility` returns `prevalence_percent` +
  `uncancelled_percent` in `mangal_dosha`; the Mangal tab shows "about N of every 100 charts are Manglik,
  because Mars is counted from the Lagna, the Moon and Venus. About M in 100 have it with no cancellation".
- **Measured: 88.9%** Manglik, **50.8%** with no cancellation listed. Cross-check: 6 of 12 houses from each
  of three references → 1−(½)³ = 87.5% if independent. The Birth Chart's `dosha.manglik` is a different rule
  (42.3%), which the Help answer now explains so the two tabs disagreeing isn't a surprise.
- **New owner call** logged in §82.1: keep this rule (now labelled) or narrow it. Not changed unasked;
  a match-making verdict is a bigger thing to move than a single-chart line.
- **Also:** Hindi for the Mangal card's labels (`compat.mangal.*` had none) and the Mars sign now goes through
  `ln()`. The verdict sentence and the cancellation reasons are still English backend f-strings (same class
  as the raja-yoga labels in §82.3).
- **Tests.** `test_dosha_prevalence.py::test_compatibility_mangal_carries_its_own_measured_figure` — API value
  == stored value; stored figure in 82–94% (the probability argument) and uncancelled < total. Backend
  golden/pitru/prevalence green; frontend 525/525 incl. the page harness; live API returned 88.9/50.8 after
  a backend restart. Not browser-driven (the tab needs two partner profiles).
- **Help/FAQ:** `featCompatibility` says the Mangal tab's rule makes ~9 in 10 Manglik and why it differs from
  the Birth Chart. **Docs:** FEATURES.md Compatibility line.

### 83.4 Topic Reading: wealth, education, travel (§82.4) — ✅ SHIPPED 2026-10-06
- **What.** Three new `prediction_type`s in `_build_prediction_prompt`, each naming its classical houses
  and karakas: **finance** ("Wealth": 2nd + 11th and lords, Jupiter, dhana yogas; *plus* the 2nd/11th from
  the **Hora Lagna**, the same second-opinion pattern as career's Ghati Lagna), **education** (4th, 5th, 2nd,
  Mercury, Jupiter; *plus* the **D24**), **travel** (3rd, 9th, 12th, Rahu; no extra technique, no settled
  single rule). Page `TOPICS` + en/hi labels and hints.
- **Trap — an instruction about data the model doesn't have.** D24 isn't in `DEFAULT_VARGAS` (1/9/10), and the
  page sends no varga list. Telling the model to read the D24 without it would invite an invented chart.
  `TOPIC_EXTRA_VARGAS` + `topic_vargas()` (in `llm/prompts.py`, next to the instruction) make `/predict` add
  D24 for education only; an explicit caller list still wins. The Hora Lagna is already in every context.
- **Tests.** `test_topic_reading_topics.py`: the existing guard now covers seven page topics; new tests pin
  that education's context gets D24 (and keeps the defaults), the caller's list wins, and each new focus
  names its houses. Routes snapshot unchanged. Browser (hi): the picker shows all seven, शिक्षा shows its hint.
  Not exercised: a live model generating these readings (depends on the configured provider).
- **Help/FAQ:** `featPredictions` lists the new topics and their second opinions. **Docs:** FEATURES.md Topic Reading.

### 83.5 Glossary in Hindi (§82.3) — ✅ SHIPPED 2026-10-06
- All 33 `GLOSSARY` terms now have `glossaryTerms.*` in hi.json (was 10), in the existing "शब्द — परिभाषा"
  style. They reach the chart tooltips (`GlossaryTerm`) and the Help glossary via `lookupGlossary(term, t)`;
  English stays the fallback. Frontend config/constants/components 303/303.
- Help/FAQ: n/a — no answer describes which glossary entries are translated; `languageAndTheme` (§83.2) already
  says Hindi coverage is partial. Docs: n/a beyond this entry.
### 83.6 The landing page in Hindi, with its own language button (§82.3) — ✅ SHIPPED 2026-10-06
- **Why now.** §83.2 translated the preview form embedded in the landing page, so a visitor whose browser
  asks for Hindi would have seen English copy around a Hindi form. Owner chose to translate the page
  (over pinning the form to English).
- **What.** Every string in `LandingPage.js` moved to `landing.*` (en + hi, ~150 strings incl. the pricing
  plans; the dev-facing pricing note stays English). `PLANS`/`FEATURES` keep only structure (ids, prices,
  icons, classes); `DEPTH_CHIPS` became a locale array. Inline markup uses `<Trans>` (`<accent>`, `<b>`,
  `<strong>`, `<br/>`, and `<cite1>`/`<cite2>` spans that keep their source titles). A **language button**
  beside the theme toggle offers the other of English/हिन्दी (Sanskrit has no landing copy) via
  `updateSetting("language")`, so it lazy-loads the hi chunk and persists like the Settings choice.
  The shared **`LocationSearch`** (landing preview, Welcome, profile forms, Settings) was hard-coded English
  too: now `locationSearch.*` in en + hi.
- **Bugs fixed on the way (both pre-existing, both visible in English):** the hero's "See your chart free" ghost
  button was dark-on-dark in the light theme (the hero is a night sky in both themes; `.final` already had the
  override, the hero didn't). The preview form's place search (input + button + tip, ~345px) spilled under the
  submit button from a 200px grid track; it now spans two tracks from 720px up.
- **Tests.** `pages/landingCopy.test.js`: every literal `landing.*` key the page uses exists in en; keys built from
  `PLANS`/`FEATURES` ids exist; hi mirrors en's shape. The page harness already mounts LandingPage (it discovers
  every `*Page.js`). Frontend 528/528, eslint/prettier clean. Browser (Playwright): English → click हिन्दी → Hindi
  hero/nav/sections, no raw keys, no page errors, choice survives reload; `<strong>`×4, cites×2, accent and `<br>`
  render; form at 1280/1024/390px has no overlap and no horizontal scroll.
- **Help/FAQ:** `languageAndTheme` mentions the front page's own language button; hi `tryWithoutAccount` now
  quotes the Hindi heading. **Docs:** FEATURES.md "Public landing page".
### 83.7 The page harness mounts every page on real payloads (§82.5) — ✅ SHIPPED 2026-10-06
- **What.** A third harness mode, `realistic`: the real `services/api.js` functions run, with axios's adapter
  (and `fetch`) answering from `src/pages/__fixtures__/realistic.json` — 47 endpoints, 290 KB, recorded from
  the running app for the owner's chart by `frontend/scripts/record_page_fixtures.py` (Playwright; reads the
  harness's `KEY_BY_COMPONENT` and `mockProfile`, so the lists can't drift; skips AI, auth, per-user records
  and `/api/llm` — the machine's own model list isn't chart data). Unrecorded paths get the 400.
- **Trap 1 — the mode passed while doing nothing.** CRA's Jest doesn't transform axios's ESM build, so
  `requireActual("../services/api")` threw on every call and pages swallowed it: 38 of 51 pages "passed".
  Fix: `package.json` `"jest": {"moduleNameMapper": {"^axios$": "axios/dist/node/axios.cjs"}}`. Guard:
  `realistic mode is real` requires ≥3 recorded answers on the Birth Chart page and the recorded degrees on
  screen (As 25.1°, Ju 22.9° — houses are numbered, so "Taurus" never appears). Instrumented once: every
  chart page is served its data; 0-hit pages are the expected ones (admin, history, journal, settings, and
  pages that need input first — Compatibility, Muhurta, Prashna).
- **Real bug it found:** `offlineCache.openDb` stored `Promise.reject(err)` in `dbPromise` when IndexedDB is
  unavailable (private windows) with no handler attached — an "Uncaught (in promise)" in those browsers on the
  first cached response. Now marked handled; later callers still see the rejection.
- **Tests.** Harness 197 → 198 cases (+51 realistic mounts, +1 realness check); frontend 583/583, eslint and
  prettier clean. Re-record when a route's payload changes shape (the recorder's docstring says how).
- **Help/FAQ:** n/a — test infrastructure plus an invisible console-error fix. **Docs:** ARCHITECTURE.md testing.

---

## §84 Compatibility's Mangal dosha — from the Lagna, and cancellations cancel (owner ask 2026-10-06) — ✅ SHIPPED 2026-10-06

Owner: "fix that compatibility rule" (the §83.3 finding that 88.9% of charts came out Manglik).

- **Measured first** (same sampler as `scripts/dosha_prevalence.py`, seed 76, n=5000): any of Lagna/Moon/Venus
  88.9%; Lagna only 50.6%; Lagna only with no cancellation 27.3% in the scratch run; 2+ of 3 references with no
  cancellation 26.4%; all three 13.3%.
- **Rule chosen** (`compute_match._mangal_dosha`): **Manglik = Mars in house 1/2/4/7/8/12 from the Lagna, with no
  classical cancellation.** Cancellations: Mars in its own sign (Aries/Scorpio) or exalted (Capricorn), the
  sign-specific exception for the house it occupies *from the Lagna*, or Jupiter conjunct Mars. The same houses
  from the Moon and Venus are returned as `supporting` and shown as added weight, not as the verdict. Each
  partner gets `status` = `manglik` | `cancelled` | `none`; the mutual-cancellation verdict now runs on real
  Manglik flags.
- **31.0%, not 27.3%:** the old cancellation list also counted Moon/Venus house exceptions; those no longer cancel
  a Lagna placement. 31.0% comes from the app's own function and is what the tab shows, next to "Mars in a dosha
  house from the Lagna in ~51 of 100" (`placement_percent`, replacing `uncancelled_percent`). Cross-check: 6 of
  12 houses gives 50% by pure probability, measured 50.6%.
- **Not touched:** the Birth Chart's Manglik (`dosha.manglik`, 42.3%) is still PyJHora's rule. The two tabs can
  disagree, and the Help answer says so. Aligning them would be a separate call.
- **Tests.** `tests/test_mangal_rule.py`: a Lagna placement makes Manglik; Moon/Venus alone are only supporting;
  own sign, exaltation and Jupiter cancel; a Moon-house exception doesn't cancel a Lagna placement.
  `test_dosha_prevalence.py`: API == stored figures, placement within 3 points of 50%, Manglik below placement
  and ≥20% (a figure near 89 means the old rule is back).
- **Help/FAQ:** `featCompatibility` states the rule in plain words (~3 in 10). **Docs:** FEATURES.md Compatibility.

---

## §85 Future work — everything still open after §83–§84 (captured 2026-10-06) — 🔴 OPEN

The single list to pick up from. Each item says why it's open and where the detail lives. The "Open work"
index at the top mirrors it. Paste-ready session prompt: `docs/NEXT_WORK_PROMPT.md`.

### 85.1 Owner calls 🔴
- [x] ✅ **Align the Birth Chart's Manglik with Compatibility's?** — owner: yes (2026-10-06), shipped in §86. The Birth Chart still uses PyJHora's
      `dosha.manglik` (42.3% of charts); Compatibility now uses our own rule, Mars from the Lagna with
      cancellations (31.0%, §84). A reader can be "Manglik" on one tab and not on the other. The Help answer
      says so, but one rule would be clearer. Options: keep both (they answer slightly different questions),
      or make the Birth Chart use `_mangal_dosha`. Re-run `scripts/dosha_prevalence.py` after.
- [ ] ⏸ **Hindi typo `म्रृगशीर्षा`** in `src/jhora/lang/list_values_hi.txt` — owner: ignore for now (I18N doc §4.5).
- [ ] ⏸ **Vite migration** — owner: not now. The page harness (incl. realistic mode, §83.7) would catch a
      build regression if it's ever taken up.

### 85.2 Translation (P2) — owner decision: translate, Hindi first
- [x] ✅ **Hindi Help answers** — all 216 `help.*` strings (§88).
- [x] ✅ **Compatibility verdict + cancellation reasons** — `verdict_key` + `cancellation_codes`, translated
      in the frontend; the Birth Chart's Hindi Manglik line now names the real reasons (§88).
- [ ] **Still English by design** (I18N doc §5/§6.5): Kendra-Trikona raja-yoga labels (our f-strings),
      panchanga limb values, Ashtakoot koota names.
- [x] ✅ **The rest of the app in Hindi** — every en key has a hi string; `i18n/hindiCoverage.test.js` keeps it so (§88).
- [ ] **Sanskrit**: UI keys fall back to English; engine text routes sa→hi. Authoring `sa` is deferred (I18N
      doc §6.1); the hand-written Sanskrit is unreviewed (§6.2).

### 85.3 Product follow-ups (P2)
- [ ] **Report upstream:** PyJHora `dosha.pitru_dosha` condition #2 says "Ketu in the 4th" but tests planet id
      7 (Rahu) (§83.1). The app no longer calls it.
- [x] ✅ **Exercise the new Topic Reading topics with a live model** (wealth, education, travel; §83.4) — owner
      ran them, works (2026-10-06). It surfaced one bug, fixed in f3ef787: a page's "Recent readings" strip
      loaded only on page open and hides while empty, so a first reading looked unsaved (it was saved). The
      strip now reloads on a `jyotir:ai-reading-saved` event api.js fires after every AI reading — all pages.
- [x] ✅ **Drive the Compatibility page in a browser** — owner checked, works (2026-10-06) with two partner profiles (§83.3/§84 were checked via
      tests and the live API only): status line, "cancelled", supporting Moon/Venus, prevalence line, in en + hi.

### 85.4 Upkeep (ongoing)
- [ ] **Re-record the page-harness fixtures** when a route's payload changes shape:
      `frontend/scripts/record_page_fixtures.py` (§83.7; needs the app running and Playwright in a scratch venv).
- [ ] **Re-run `scripts/dosha_prevalence.py`** after any dosha rule change. Tests pin Pitru 25–40%, compat
      Mangal placement ≈50% and Manglik < placement.

### 85.5 Hardening (P3) — only if the condition becomes true
- [x] ✅ **A birth exactly on the equator or Greenwich meridian** swapped in Chennai — fixed in §89.
- [ ] **Scaled past one uvicorn worker** → move the anonymous rate limit (`ratelimit.public_check`) to Redis.
- [ ] **Origin reachable without Cloudflare** → trust `CF-Connecting-IP`/`X-Forwarded-For` only from Cloudflare's
      ranges (the global hourly cap is the floor until then).
- [ ] **Funnel counts start to matter** → sample or dedupe `landing_view` beacons by session.

---

## §86 One Manglik rule — and every UTC+0 birth had been charted as IST (2026-10-06) — ✅ SHIPPED

### 86.1 The Birth Chart's Manglik is Compatibility's (owner call on §85.1)
- `get_doshas` now calls `compute_match._mangal_dosha` instead of upstream `dosha.manglik`: Mars in
  1/2/4/7/8/12 from the Lagna, no classical cancellation. A reader is Manglik on both tabs or neither.
- Description is ours, like Pitru (§83.1): `_MANGLIK_TEXT` en + hi in `compute_strength.py` — the rule, the
  house from the Lagna, and any cancellation. The cancellation reasons are English f-strings (§85.2), so
  Hindi gets a generic "परिहार लागू है" line and no sign name, never mixed-language text.
- Prevalence: Birth Chart Manglik 42.3% → **31.0%**, equal to Compatibility's figure (now asserted in
  `test_dosha_prevalence.py`). `tests/test_manglik_one_rule.py` pins the agreement on both reference charts.
- Help `yogaAndDosha` + `featCompatibility` (en), FEATURES.md, I18N doc §5 updated.

### 86.2 `tz or 5.5` — found because the two figures came out 30.9% vs 31.0%
- The same rule on the same sampled charts should agree exactly. It didn't: `get_doshas` did
  `tz_offset = tz or 5.5`, so **tz=0.0 became IST**. The script's London samples (UTC+0) were charted 5½ h off.
- The pattern was in **30 places** across `astrology/*.py` plus the two compatibility routes
  (`male_timezone or female_timezone`). Every birth in a UTC+0 zone — London, Lisbon, Dublin, Accra,
  Reykjavik, Dakar — got the wrong chart on every page: a London noon birth (1990-05-10) showed a
  Gemini Lagna; the right one is Leo.
- Fixed to `5.5 if tz is None else tz` (None is still "not given"). The frontend never had the bug.
- `tests/test_utc_zero_timezone.py`: the London chart, plus a source scan that fails on any
  `tz/timezone or …` fallback in `astrology/`, `routes/` or the backend root.
- Prevalence moved slightly from the corrected London samples (Kalathra 4.1 → 4.2, Pitru 31.5 → 31.6).
- **Not touched:** `if not lat or not lon` (Chennai fallback) has the same shape for lat/lon = 0
  (equator / Greenwich meridian exactly). Rare enough to leave; noted in §85.5.

## §87 Daily periods to avoid as a calendar feed (owner ask 2026-10-06) — ✅ SHIPPED 2026-10-06

The Today page lists **Periods to avoid** (Rahu Kalam, Yamaganda, Gulika Kalam); the owner asked
for them in the Settings → Calendar subscription too.

- **A second, separate feed**, not more events in the chart feed: ~3 events/day would bury the
  rare bhukti/eclipse entries, and a separate subscription is a separate calendar the app lets
  you colour or switch off. `GET /api/calendar/periods-token` (bearer) →
  `GET /api/calendar/periods/{token}.ics` (public, signed). 45-day rolling window, timed events
  in UTC (`DTSTART:…Z`/`DTEND`), UID keyed on the instant so a refresh updates rather than
  duplicates.
- **Per user, at the current location** (`user_settings.get_current_location`), never a birth
  place — these windows divide the reader's own sunrise→sunset ([[viewer-location-not-server]]).
  No location → an empty feed (not an error, not a guess); the Settings section says so and
  links to the Location tab. The zone's offset is resolved **per day**, so the event text
  quotes the correct wall-clock time across a DST change.
- **Own signing domain** (`"periods|"` prefix): a chart-feed token can't open the periods feed
  and vice versa — the payloads would otherwise both be plain `a:b` strings.
- Times come from `get_panchanga` (the same values the Today digest and Almanac show);
  `ical.AVOID_PERIODS` mirrors `compute_digests._avoid_windows` — keep them in step.
  ~3 ms/day, so no cache.
- Trap hit while testing: across a DST change the **UTC instant stays put and the local time
  jumps** — the sun ignores clocks. The test asserts that, plus the post-change local time in
  the description.
- Tests: `tests/test_ical_periods.py` (tokens, panchanga parity, DST, empty location, ICS
  shape, endpoints); `routes_snapshot.json` +2; help `calendarPeriods` (+ "rahu kalam" prose,
  "rahukaal"/"yamagandam" search). Dashboard search n/a — Settings is `navOnly` with no tile;
  Help/FAQ is the search path. No AI tool — the AI already sees these via the digest/panchanga.

## §88 Hindi everywhere — UI, Help, and the Compatibility verdict (§85.2, 2026-10-06) — ✅ SHIPPED 2026-10-06

### 88.1 Compatibility verdict + cancellations translate
- `_mangal_dosha` returns `cancellation_codes` beside the English `cancellations` (one-for-one:
  `own_sign`/`exalted`/`exception`/`jupiter`, with `sign`/`house`); `compute_match` adds `verdict_key`
  (`both`/`boy`/`girl`/`neither`). The English stays for the AI and the API. The page translates
  the keys (`compat.mangal.verdict.*`, `.cancel.*`) and falls back to the English when a cached
  response predates them. The "Dosha from" line's references (Lagna/Moon/Venus) were English too.
- Birth Chart: the Hindi Manglik description builds its reasons from the codes, so it now says *which*
  cancellation applies, in Hindi, with the sign in Hindi (it used to say only "परिहार लागू है").
- Tests: `tests/test_mangal_cancellation_codes.py` (every code fires, matches the English one-for-one, Hindi has
  no Latin script); `test_manglik_one_rule.py` updated.

### 88.2 Every UI key in Hindi
- hi went from 1,230 of 2,898 keys to all of them (+1,734 strings including the 26 that were the English
  copied over, e.g. the digest cautions block and `help.a.digestTaraBala`). Help: all 216 strings.
- Vocabulary kept to what hi.json already used: डाइजेस्ट (digest), पन्ना (page), पाठ (reading), and the
  nav labels for page names. Settings tab names in Help answers match the Settings tabs.
- `i18n/hindiCoverage.test.js`: every en key has a hi string, none is the English copied over (bar a
  short allow-list of strings identical in both), and placeholders match. **A new en key now needs its
  Hindi in the same change.**
- Hindi ordinals use i18next's ordinal plurals: hi has a `_many` category (6 → 6ठा) that en lacks, so
  `muhurta.subtools.house_ordinal_many` exists only in hi.

### 88.3 Bugs found while translating
- **Page hints were the whole Help answer in Hindi**: `firstSentence` split on `.!?` only, never on the danda
  `।`. Fixed and tested (`onboarding.test.js`).
- Muhurta's no-name toggle read **"Score against your's chart"** in English (`{{name}}'s` with name = "your");
  now `muhurta.personalizeYou`.
- The Sarvatobhadra finding line printed the planet and benefic/malefic in English and was built from
  fragments that don't fit Hindi word order; now `ln()` + `sbc.nature.*`, and the Hindi fragments end in a colon.
- PlanetExplorer's "Ask AI" prefill localizes the planet and sign names (the reader's question; the chart
  context sent with it stays canonical).
- Help `languageAndTheme` (en + hi) no longer says Help is mostly English.

### Still open (§85.2)
- Kendra-Trikona raja-yoga labels, panchanga limb values and Ashtakoot koota names (English by design).
  Strings the backend composes in English (e.g. `window_label`, Sarvatobhadra anchor labels) still show
  inside Hindi sentences.
- Sanskrit UI is deferred; the new Hindi is Claude-written and has not been reviewed by a native reader.

## §89 A birth on the equator or the Greenwich meridian was charted in Chennai (§85.5, 2026-10-06) — ✅ SHIPPED 2026-10-06

- `if not lat or not lon` (58 sites across `astrology/*.py`) and `lat or 13.0827` (2 sites) read a 0.0
  coordinate as "not given" and substituted Chennai — the coordinate twin of §86.2's `tz or 5.5`. A noon
  birth at 5.6°N 0.0°E (Accra's meridian) got Chennai's Libra Lagna; it is Cancer. Now `is None`; a missing
  coordinate still falls back to Chennai (the frontend never sends 0 for "unknown").
- `tests/test_zero_coordinates.py`: equator and Greenwich births differ from Chennai and match a
  1e-6° nudge, plus a source scan that fails on `not <lat>` / `<lat> or <number>` in the backend.
- §85.5's other three items re-checked against `docker-compose.nas.yml`: still one uvicorn worker, no
  published ports (Cloudflare tunnel only), and the funnel counts only feed the admin Overview. The owner
  isn't planning to change the deployment, so they stay parked.

## §90 A Jupiter ingress into the natal Moon sign was read as "the 12th from your Moon" (owner report 2026-10-26) — ✅ SHIPPED 2026-10-26

- The owner's fortnight reading (Krishna Paksha 2026-10-26 → 11-09) said *"Jupiter enters Leo, activating
  the 12th house from your natal Moon"*. The natal Moon is in Leo, so it is the **1st** (Janma Guru). The
  engine was right; the prompt was not: the only house in the data was the snapshot's (`Jupiter transits your
  12th from the Moon (Cancer)`, today), and `Jupiter enters Leo on 2026-10-31` carried none, so the model
  joined them.
- Now every ingress carries the house **of the sign entered**: `get_transits` upcoming entries get
  `house_from_lagna`/`house_from_moon`; period-digest events get `to_sign` + `house_from_moon`; highlights and
  both period prompts plus the daily/chart prompts print it ("… (your 1st from the natal Moon)"). The
  snapshot line now reads "Jupiter **now** transits …" (and uses `_ordinal` — it would have said "1th").
- Family digest: `_split_highlights` keeps the bare ingress in the shared sky and the house-bearing line
  under the person, since the house differs per chart.
- Tests: `test_golden.py::test_ingress_lines_carry_the_house_of_the_sign_entered` (owner's chart on
  2026-10-26: Leo = 1st, today's Cancer = 12th) and `test_digest.py::test_ingress_house_stays_personal_…`.


## §90 MCP / public API leaked the birth details §78 keeps from hosted models (owner ask 2026-11-01) — ✅ SHIPPED 2026-11-01

§78 redacts at `LLMService`'s send points — where *our* model calls leave. `/api/v1` (and the
hosted `/mcp` that proxies it) is the other way out: the client pulls raw JSON into a model we
can't see, so `list_profiles` handed out dob/tob/place verbatim, and tool results carried them
too (`get_saturn_transits` → birth date; `get_now_chart`, `get_panchanga`, `get_pancha_pakshi` →
place).

- `routes/v1.py`: `_api_privacy()` builds the caller's `PrivacyPolicy` from the same Settings → AI
  prefs (`ai_share_birth_*`) and applies it to `/api/v1/profiles` and every tool result. **No
  self-hosted exemption** — an API caller is always treated as hosted, since we can't tell. No
  prefs / no DB → withhold all (fails closed).
- `llm/privacy.py`: `PrivacyPolicy.redact_payload()` — `_redact_obj` plus the labelled-line pass
  on every nested string (factored out as `_redact_lines`, shared with `redact_text`).
- Computation is unaffected: `profile_id` resolves the real birth data server-side. The MCP
  `list_profiles` description tells the model to pass `profile_id`, never copy a withheld value.
- Copy: Settings → AI hint `settings.ai.privacy.connectedApps` + the `privAiProviders` FAQ answer
  (en + hi); FEATURES.md, mcp/README.md.
- Tests: `test_api_v1.py` — default withholds, opt-in honoured, profile listing keeps id+name,
  nested labelled lines.
- **Names (same day, owner ask; reworked after discussion):** the full name never reaches a hosted
  model. It is swapped at its SOURCE, not by text search — a find-and-replace of "Rohini" or
  "Chandra" would rewrite "Rohini nakshatra"/"Chandra Bala" (a first cut did exactly that, with a
  stoplist; dropped). Every prompt gets the name as a `name=` argument: all 32 route call sites +
  life report + digest pass it through `llm.privacy.shown_name(cfg, name)` → the profile's
  nickname, or "this person" when there is none / it equals the full name; the real name only when
  `may_leave(cfg)` is false (primary AND every fallback self-hosted — a busy local GPU falls back
  to the cloud and the prompt is built first) or the new `ai_share_full_name` switch is on.
  Birth-details `name` fields (tool results, API/MCP) are swapped by key. History titles keep the
  real name (they stay on the server). `user_settings.privacy_policy()` is the one builder (deps,
  digest, v1): prefs + every saved profile's nickname + the request's birth details.
- **Place, same reason:** a lone town is no longer hunted in bare text ("Rohini" is also a Delhi
  district); only a full "City, State" string is. The labelled line and `place`/coordinate fields
  are still always redacted.
- Not covered, by design: what the user types themselves ("I'm Asha Verma…") — scanning it would
  bring the collision problem back. Settings → AI's "always sent" line already says so.
- Profile form: nickname placeholder/hints + a warning when the profile name equals the full name.
- Docs/copy sweep: ARCHITECTURE (llm/privacy.py + the swap-at-source rule), AI_TOOL_CALLING_DESIGN
  (tool results are redacted; a tool must never paste the name/dob into free text), README, SETUP,
  FEATURES, mcp/README; in-app (en + hi): Settings → AI, API-access safety note, `help.a.apiAccess`,
  `help.a.privAiProviders`, and a landing-page privacy line.
- Possible follow-up (not built): a per-token "include birth details" flag for a personal script
  or a local-model MCP client, so it needn't loosen the hosted-provider switches for everything.

## §91 claude.ai, through the MCP connector, read a chart it never fetched (owner report 2026-11-10) — ✅ SHIPPED 2026-11-10

The owner connected the hosted `/mcp` to claude.ai and asked for the year ahead, career and money,
and how 2026 went. Five turns, seven tools, **`get_natal_chart` never called**: the forecast was
read off `get_upcoming_events` alone, the career answer made **no tool call** (house talk built on
transit dates), "how did 2026 go" was refused ("I can't tell you"), and the transit Ashtakavarga
bindus of Saturn's *sign* were read as "Saturn is your strongest planet". Cause: claude.ai loads
connector tools by keyword search, and nothing told it a reading starts from the chart — our
descriptions were written for the in-app reader, which has the chart pre-seeded
(`get_natal_chart` literally said "call this first *if the placements were not already
provided*").

- **Server instructions** — `web/mcp/instructions.py` (dependency-free so the backend tests can
  import it), passed as `Server(..., instructions=)`. Workflow: `list_profiles` → `profile_id`;
  `get_reading_context` first; natal → dasha → transits; how to read a past period; bindus are the
  sign's not the planet's; Vimsottari level names. Dockerfile copies it.
- **`get_reading_context(topic, date?)`** (new, `tools.py`, ALWAYS_TOOLS, "Core chart"): one call =
  natal chart with `owns_houses`, the topic's focus houses (`READING_TOPICS`: houses + the varga it
  is read in — D10 career, D2 money, D9 relationships, D30 health, D24 education, D7 children, D4
  property/foreign, D3 siblings, D20 spirituality) each with sign, lord, where the lord sits, and
  occupants; the varga; the dasha (running chain, or the Maha/Bhukti on `date`); the Saturn phase
  from the Moon; transits (with bindus); dated events (next 12 months, or ±9 months round `date`);
  and `go_deeper_with` tools per topic. ~6–11 KB. One `get_transits` call supplies both natal and
  sky. In date mode the Saturn phase drops `is_current` (relative to today, not to `date`).
- **Past periods**: `get_transits` takes `date`, `get_upcoming_events` takes `from_date` (both
  validated by `_check_date` → ToolError the model can correct).
- **Bug**: `get_life_timeline`'s overview built its window from a year back, so `next_ingresses`
  opened on past ingresses (Jupiter→Gemini 2025-12-05 listed as "next" in Nov 2026). Now filtered
  to ≥ the reader's today, with `as_of` stated.
- Descriptions: `get_natal_chart` says it is the foundation of every reading; `get_transits`
  says the bindus belong to the sign; `get_dasha_chain` uses Antardasha/Pratyantardasha, not
  "Antara" (see the dasha-level naming rule).
- Tests: `tests/test_reading_context.py` (18) — every topic returns a grounded reading (9 natal
  planets, lords placed, varga lagna, dasha chain), topics ↔ vargas ↔ follow-up tools resolve, the
  schema enum matches `READING_TOPICS`, a past date reads the Maha covering it, bad topic/date
  raise, transits/events take dates, timeline "next" lists hold no past dates, and **the MCP
  instructions name only real tools**. Backend 1270 passed.
- Not done: no UI change (the AI capabilities page lists the catalog itself); Help/FAQ unchanged —
  nothing user-visible beyond the connector answering better. Re-run the owner's five questions on
  claude.ai after deploy (the hosted MCP container must be rebuilt for the instructions).
- **Follow-up, same day (Haiku):** after deploy, Sonnet built readings from many tools but Haiku
  5.5 searched for `get_reading_context` by name and then still answered "next year" from
  `get_upcoming_events` alone — whose description advertised "what should I watch for this
  year", a closer keyword match than any instruction. Fixes: that phrase dropped (and
  `get_varshaphal`'s "how is <year> for me?" reworded) in favour of "not a reading on its own —
  call get_reading_context first"; `get_upcoming_events` / `get_transits` / `get_life_timeline`
  results carry a `note` (`_FOUNDATION_NOTE`) saying they are timing only — a model that skims
  descriptions still reads its results; the instructions open with a one-paragraph RULE for
  forecasts. Tests pin the note and the absence of the bait phrase.
- **Follow-up 2 (Sonnet, no vargas):** Sonnet searched for `get_reading_context` by exact name
  twice, didn't get it (connector tool list still the pre-§91 cache / old backend), assembled the
  reading from single tools and said it "hadn't cross-checked D9, D10". `get_reading_context` now
  returns `vargas` — the D9 for every topic plus the topic's own (general → D10, so D9+D10);
  instructions say to confirm a planet in the D9. Test asserts the exact varga set per topic.

## §92 Gemini can't connect to the hosted MCP — it requires OAuth (owner report 2026-12-04) — ✅ SHIPPED 2026-12-04

Adding `https://www.jyotirai.win/mcp` as a Gemini custom connector failed with "This MCP server
uses an authentication method that Gemini doesn't support. Gemini requires standard OAuth." The
endpoint only took a pasted `Authorization: Bearer jyd_…`, its 401 said `Bearer realm="jyotir-ai"`
and pointed nowhere, and `/.well-known/oauth-*` returned the SPA's `index.html` with a 200.
**Gemini uses the first discovery URL that answers at all**, so that 200 is what told it "no
OAuth" (Google: developers.google.com/connected-apps/mcp/oauth). Owner's calls: keep the pasted
token alongside OAuth, include dynamic client registration, tokens last until revoked.

- **`backend/oauth.py` + `routes/oauth.py`** — OAuth 2.1, code + **PKCE S256 (mandatory)**.
  Discovery: `/.well-known/oauth-authorization-server`, `/.well-known/oauth-protected-resource[/mcp]`
  (issuer = `OAUTH_ISSUER` or `APP_BASE_URL`). `POST /api/oauth/register` (RFC 7591; `none` /
  `client_secret_post` / `client_secret_basic`; redirect URIs: https, http on loopback only, or a
  private-use scheme; never javascript:/data:/file:, never a fragment; 60/hour per IP from
  `CF-Connecting-IP`, since behind the tunnel `request.client` is always the proxy).
  `POST /api/oauth/token`, `POST /api/oauth/revoke` (RFC 7009: what Gemini calls on unlink).
  Errors are RFC 6749 bodies (`{"error","error_description"}`) with `Cache-Control: no-store`, not
  FastAPI `detail`s.
- **The token issued is an ordinary `jyd_` API token**, labelled "<client> (OAuth)" and tagged
  `oauth_client_id`, so `/api/v1`, the profile scope and `mcp/server.py` needed no change, and the
  user revokes it under Settings → API access (new *Connected app* badge; `list_tokens` returns
  `oauth: true`). No `expires_in`, no refresh token. Google recommends refresh tokens but doesn't
  require them, and a never-expiring token links just as persistently. Re-linking the same client
  revokes its previous token. At the 20-token cap the least-recently-used **OAuth** token makes
  room; a hand-made one is never evicted.
- **Consent = SPA page `/oauth/authorize`** (`OAuthAuthorizePage.js`, the metadata's
  `authorization_endpoint`). It calls `GET /api/oauth/authorize/check`: an unknown client or
  unregistered redirect is shown as an error and **never redirected to**. Other faults (no PKCE,
  `plain`, wrong response_type) go back to the client's verified redirect as `error=` (RFC 6749
  §4.1.2.1). Signed out → `/login` with `state.returnTo`. `LoginPage` + `GoogleSignInButton` now
  honour it via `returnTarget`, which only allows in-app paths. The page names the client **and the
  host the code is sent to**, and adds "only allow if you started this from an app you trust" for
  DCR clients. With anonymous DCR, this page is the real gate. Same `ApiProfileScope` picker as a
  hand-made token, validated by the same `_validated_scope`. `POST /api/oauth/authorize/decision`
  (session-authed) re-checks everything, then mints a hashed, single-use, 10-minute code bound
  to client + redirect URI + PKCE challenge, claimed atomically with `find_one_and_update`.
- **Static client** (optional): `OAUTH_STATIC_CLIENT_ID/SECRET/NAME`, for UIs that want a client ID
  and secret typed in. Redirects are matched by prefix against `OAUTH_STATIC_REDIRECT_PREFIXES`,
  defaulting to Google's six (`oauth-redirect{,-sandbox,-test}.googleusercontent.com/{r,a}/`). Not
  needed for Gemini, which uses DCR. A community report says Gemini registers all six in one DCR
  request, so one rejected URI fails the whole registration; a test pins that all six pass.
- **nginx**: `location /.well-known/` → backend (all of it, so the backend 404s what it doesn't
  serve instead of the SPA answering 200).
- **MCP server**: the 401 now carries `resource_metadata="<origin>/.well-known/oauth-protected-resource/mcp"`.
  Origin = `JYOTIR_PUBLIC_URL` (compose passes `${APP_BASE_URL}`; not a secret, so the no-`env_file`
  rule stands), else Host / X-Forwarded-Proto. Each token is checked against the new
  `GET /api/v1/whoami` (cached 60 s), so a revoked or unknown token is a 401 + `error="invalid_token"`
  that makes an OAuth client sign in again, instead of a session whose every call fails.
- Admin: `oauth_codes` is in `USER_COLLECTIONS` (cascade delete). `oauth_clients` is not per-user,
  and never-used registrations are pruned after 7 days. New security action `oauth_token_issued`.
- Help/FAQ `connectByAddress` (en + hi). The `apiAccess` answer points to it. Settings → API access
  guide gains an "Apps that sign in for you" block above the token steps.
- Tests: `tests/test_oauth.py` (36) runs the whole flow against an in-memory Mongo: metadata
  fields Gemini requires, redirect-URI rules, all six Google redirects, fatal vs redirected errors,
  single-use / expired / wrong-verifier / wrong-client / wrong-redirect codes, confidential client
  via Basic, re-link replaces, cap evicts OAuth-only, revoke, static client, and the routes. The
  route snapshot gained the 9 routes. Backend suite and frontend (597) green; lint and format clean.
  **Live run** against a real backend + MCP server: 401 with `resource_metadata` → metadata →
  register → check → decision → token → MCP `initialize` 200 with the token → revoke → bogus token
  401 `invalid_token`.
- **To deploy**: `./dev.sh nas deploy` (backend, web for nginx + the page, mcp). `APP_BASE_URL`
  must be the public https origin; it already is. Then add the URL in Gemini with the client
  boxes empty.
- Not done: no browser walk-through of the consent page (the every-page mount harness renders it in
  all three modes). Dev mode has no OAuth: the issuer is the CRA origin, which doesn't proxy
  `/api`. Wire rows n/a: engine, compute, AI tool, prompt (auth, not a capability); dashboard search
  (Settings tabs aren't indexed); Essentials/Everything (Settings is in both).
- **Follow-up, same day: deployed, Gemini signed in and was dropped back on its connect dialog.**
  The live `/api/oauth/token` was a **500 for every request**, even an unsupported grant type,
  which fails on the first line. Cause: `request.form()` needs `python-multipart`, which Starlette
  checks only at request time. It was in the dev venv but **not in `requirements.txt`**, so every
  test passed and the image didn't have it. Pinned `python-multipart==0.0.32` (the tested venv's
  version); `test_form_parsing_dependency_is_pinned` guards it. Found by replaying Gemini's side
  against the live site (register the six Google redirects → check → token): every step answered
  as expected except the token endpoint. NAS container logs need `sudo docker` (password),
  so they weren't reachable from a non-interactive session.

## §93 Compatibility, Bhava Chalit, activation windows and journal patterns for the AI (owner ask 2026-12-04) — ✅ SHIPPED 2026-12-04

Another LLM, looking only at the MCP tool list, suggested compatibility, a chalit check, a
transit-to-natal window finder, dasha sandhi and journal correlation. Two already existed in the
app but were never AI tools; the rest were new. Owner's call: all three steps, **Vedic only**
(sign-based graha drishti, no Western orbs).

- **Step 1: existing features exposed.** `get_compatibility` (Ashtakoota + Dashakoota + Mangal
  both sides + each 7th house from `get_marriage_workspace`) and `get_bhava_chalit` (whole-sign
  house beside cuspal bhava, `shifted` list). The partner is **another saved profile**: the
  dispatch is sync, so `deps.attach_profile_directory` pre-hangs `_profiles` on birth_details
  (same convention as `_journal`), filtered by the API token's profile scope. Called with no
  `partner_profile_id` the tool lists the profiles it can pair with, so the model can find them
  without being told. Ashtakoota is directional, so `this_person` (male/female) is required and
  asked for. Only the partner's *profile name* is ever returned; v1 also adds the partner's birth
  details to the privacy policy's `seen`.
- **Step 2: `compute_activation.py` (new mixin) → `get_activation_windows`**, REST
  `POST /api/astrology/activation-windows`, Timeline tab **When it activates**. Double transit
  per house (Jupiter AND Saturn influence the house sign or its lord's natal sign; back-to-back
  windows of one house are merged). Activations: Jupiter/Saturn/Rahu/Ketu/Mars occupying or
  aspecting each natal graha's sign, with `pass` > 1 for a retrograde re-entry and Mars flagged
  `fast_trigger`. Vimsottari Maha/Antar **handovers**, each with the double transits and slow
  activations live that day. Every row carries structured `dasha_links` and is ranked
  dasha-linked first. Drishti comes from **the engine's own `const.graha_drishti`** (nodes = 7th
  only, the engine's choice). **No sandhi width is invented**: the texts give none, so a
  handover is a date.
- **Step 3: `get_journal_patterns`** + `POST /api/journal/patterns` + a *Patterns in your
  journal* card on /journal. Groups entries by Maha, Maha/Antar, Saturn-from-Moon house and
  Jupiter-from-Lagna house (recomputed per date, so entries saved before the dasha snapshot
  existed count too), plus settled reading outcomes grouped by `running_then`. Below 8 entries
  the note says it's too few for a pattern; it always says "testimony, not statistics".
- **Trap caught by the test:** `get_bhava_chart`'s `lagna.sign_name` is the sign **bhava 1
  starts in**, which a cusp can put a sign behind the ascendant (Cancer 6° → Gemini). The first
  draft counted whole-sign houses from it and was one house off for every planet. The payload
  now also carries `ascendant_sign_name` (additive, the UI's drawing is untouched).
- **i18n:** compute emits structure, not sentences (`{"how","on"}`, `{"lord","level"}`), so the
  UI renders it in Hindi. Ordinals use i18next `_ordinal_*` plurals: the first cut printed "3th".
- Wired: `tools.py` (handlers, `ALWAYS_TOOLS`, `_DISPLAY`), `mcp/instructions.py` (new lines for
  "when will X", two people, chalit), dashboard search sub-item `/timeline?tab=activation`,
  Help/FAQ `activationWindows` + `journalPatterns` (en + hi), FEATURES.md, tool count 51 → 55.
- Tests: `tests/test_activation_tools.py` (13). Every double-transit window is re-checked at its
  midpoint against an independent ephemeris read; every handover lands on a real Vimsottari
  boundary; whole-sign houses match the natal chart under all four cusp methods; compatibility
  gives the same total from either side and leaks no partner birth data; the profile directory
  honours token scope. Route snapshot +2. Backend suite and frontend (608) green. **Live run** on
  the owner chart: both tabs render, no page errors.

### §93b Named lenses: transit-to-natal windows and dasha sandhi (owner relay 2026-12-05) — ✅ SHIPPED 2026-12-05

The other LLM, re-reading the connector, still reported "no Transit-to-Natal Window Finder or
Dasha Sandhi Radar". Both lived inside `get_activation_windows`, but hosted clients find tools by
**name and keyword** (§91), so a capability folded into a differently named tool doesn't exist
for them. Rather than aliases, two focused tools that each add something:

- **`get_transit_natal_windows`**: filter by `transit_planet` (Jupiter/Saturn/Rahu/Ketu/Mars) and
  `natal_point`: a graha, **`Lagna`** (new as a target, also in `get_activation_windows` now), or
  a house lord as `lord_of_7` / `7th lord`, resolved from the Lagna. Up to 60 months (the cap went
  36 → 60 for the parent too). An empty result says why (`empty_because`) instead of a bare `[]`.
- **`get_dasha_sandhi`**: `AstrologyCompute.get_dasha_sandhi`, handovers at depth 1-3 (Maha → Antar
  → **Pratyantar**, the new level), expanded only along branches overlapping the window via
  `get_dasha_children`, so the dates are full precision. Each side carries rules/occupies houses;
  the double transits and slow activations live that day come from `get_activation_windows`, so
  the two tools can't disagree. A new Antar also starts a new Pratyantar; it's reported once, at
  the higher level. Still no invented sandhi width.
- MCP instructions name both; Help `activationWindows` answer (en + hi) says the AI can narrow to a
  pair or list sandhis; tool count 55 → 57. No new page: the Timeline tab already shows the
  Maha/Antar handovers and the touches. These are AI-facing cuts of the same data.
- Tests (+3 in `test_activation_tools.py`, 16 total): house-lord resolution in both spellings,
  filters hold, bad input is a ToolError, the empty case explains itself, and every sandhi date
  at every depth is a real child-period start.


## §94 The profile banner took ~85px on every chart page; the navbar was crowded (owner ask 2026-12-05) — ✅ SHIPPED 2026-12-05

- **Banner → navbar chip.** `ProfileBanner` is gone (35 pages). `PageHeader` renders `ProfileChip` (avatar + profile name ▾) from `useProfile()`; its popover (shared `PortalMenu`, role=dialog, Esc closes) holds birth name/date/time/place + Change Chart. `showProfile={false}` on the 9 pages that never had the banner (Settings, Help, Admin, AI Tools, History, Compare, Compatibility, Full Report, Now Chart). Phones: avatar only.
- **Navbar decluttered** to `[page actions] [AI pill — only while working] [chip] [☰]`. Theme toggle and Help moved into the drawer footer (Help now opens `helpLinkForPath` for the current page, as the "?" did). Dashboard navbar dropped Welcome/username, Theme, Help, Settings, Logout — all already in the drawer.
- **Ask** page's New chat / History / Export became a slim `.ask-toolbar` row; its duplicate Change Chart went (the chip has it). `PortalMenu` extracted from AskAstrologerPage to `components/PortalMenu.js`; its CSS moved Chat.css → Shared.css.
- `.dashboard-content` top padding space-3xl → space-xl (was sized to sit above the banner). Dead density tokens `--banner-mb/--avatar-size/--banner-name-size` removed; `--banner-pad` stays (still used). `.change-profile-btn` kept — SharedChartPage's "Open the app" uses it.
- **Trap fixed:** `.dashboard-container .navbar h1 { nowrap }` (meant for the dashboard brand) also caught every PageHeader title, so on phones a long title slid under the chip. Now `.navbar-brand > h1`, and the phone header lets the title wrap.
- Strings: `profileChip.label`, `ask.toolbar` (en/hi/sa).

### §94a Initials in the chip when the account has several profiles (owner ask 2026-12-05) — ✅ SHIPPED 2026-12-05

- `ProfileChip` shows the profile's first letter instead of the person icon once `profiles.length > 1` (one profile: nothing to tell apart, icon stays). `utils/profileInitial.js` takes the first **grapheme** (Intl.Segmenter; Array.from fallback) so "किरण" → "कि", not a bare consonant; empty name → icon.
- **Trap:** a reload restores only `selectedProfile` from localStorage — `profiles` stayed `[]` on every page but the picker, so the count read as zero. ProfileContext now loads the list once per session when a profile is selected and the list is empty (ref-guarded so a short list never refetches).
