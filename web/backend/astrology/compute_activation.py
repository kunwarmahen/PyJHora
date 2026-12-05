"""Activation timing: double transit, transit→natal activations, dasha handovers,
and the journal-pattern join (§93).

`get_upcoming_events` says *when the sky changes* — Saturn leaves your 8th. What
it cannot say is *what that touches*: which natal graha, which house lord, which
house both slow planets are working on at once. This module is that join, kept
strictly Parashari:

* **Influence is sign-based graha drishti**, never a Western orb. A transiting
  graha influences the sign it occupies and the signs its drishti falls on —
  the engine's own table (`const.graha_drishti`: every graha the 7th, Mars also
  4th/8th, Jupiter 5th/9th, Saturn 3rd/10th; the nodes the 7th only, which is
  the engine's choice and we don't second-guess it).
* **Double transit** is K.N. Rao's rule: an event of a house matures when
  Jupiter AND Saturn both influence that house or its lord. We date the windows
  where both hold at once.
* **Dasha handover** ("sandhi") is reported as the boundary date and the lords on
  either side, plus what is active on that date. The texts give no single width
  for a sandhi, so we invent none.

Nothing here is a verdict. It is the timing skeleton a reading hangs the natal
promise and the running dasha on.
"""
from .engine import *  # noqa: F401,F403  (constants + helpers the bodies use)

# Rebound by core.py once the composed class exists (late binding).
AstrologyCompute = None


# Slow grahas whose sign-transits carry timing weight. Mars is included because
# its 4th/8th drishti makes it a classical trigger, but it is flagged fast so a
# reading weighs a six-week touch below a two-year one.
_ACTIVATION_PLANETS = (4, 6, 7, 8, 2)        # Jupiter, Saturn, Rahu, Ketu, Mars
_FAST = {2}

# How far back to scan so a span already in progress gets its real entry date
# (Saturn holds a sign ~2.5 years; the nodes ~1.5).
_SCAN_BACK_DAYS = 1000


def _ordinal(n: int) -> str:
    return f"{n}{'th' if 10 <= n % 100 <= 20 else {1: 'st', 2: 'nd', 3: 'rd'}.get(n % 10, 'th')}"


class ActivationMixin:

    @staticmethod
    def _influenced_signs(pl_idx: int, sign0: int) -> Dict[int, str]:
        """Signs a graha in `sign0` influences → how ("occupies" / "7th aspect")."""
        out = {sign0: "occupies"}
        for n in const.graha_drishti.get(pl_idx, [7]):
            out.setdefault((sign0 + n - 1) % 12, f"{_ordinal(n)} aspect")
        return out

    @staticmethod
    def _vimsottari_periods(dob, tob, place, lat, lon, tz, ayanamsa):
        """Every Vimsottari Mahadasha and Antardasha as dated rows."""
        d = AstrologyCompute.get_dashas(dob, tob, place, lat=lat, lon=lon, tz=tz,
                                        ayanamsa=ayanamsa)
        mahas, antars = [], []
        if d.get("status") != "success":
            return mahas, antars
        for m in d.get("dasha_sequence", []):
            mahas.append({"lord": m["lord"], "start": m["start_date"], "end": m["end_date"]})
            for b in m.get("sub_periods", []):
                antars.append({"maha": m["lord"], "lord": b["lord"],
                               "start": b["start_date"], "end": b["end_date"]})
        return mahas, antars

    @staticmethod
    def _period_at(rows, date_iso):
        return next((r for r in rows if r["start"] <= date_iso < r["end"]), None)

    @staticmethod
    def get_activation_windows(dob: str, tob: str, place: str,
                               lat: Optional[float] = None, lon: Optional[float] = None,
                               tz: Optional[float] = None, months: int = 12,
                               from_date: Optional[str] = None,
                               ayanamsa: str = DEFAULT_AYANAMSA) -> Dict:
        """Double-transit windows per house, transit→natal-graha activations and
        Vimsottari handovers over `months` from `from_date` (the reader's today)."""
        if not ENGINE_AVAILABLE:
            return {"error": "Jyotir AI engine not available", "status": "failed"}
        try:
            from datetime import datetime, timedelta
            _set_ayanamsa(ayanamsa)

            months = max(1, min(int(months or 12), 60))
            start = datetime.strptime(from_date, "%Y-%m-%d") if from_date else datetime.now()
            end = start + timedelta(days=int(months * 30.44))
            start_iso, end_iso = start.strftime("%Y-%m-%d"), end.strftime("%Y-%m-%d")

            year, month, day = map(int, dob.split("-"))
            tp = tob.split(":")
            hour = int(tp[0]); minute = int(tp[1]) if len(tp) > 1 else 0
            if lat is None or lon is None:
                lat, lon = 13.0827, 80.2707
            tz_offset = tz if tz is not None else 5.5
            place_obj = drik.Place(place, lat, lon, tz_offset)

            natal = charts.rasi_chart(swe.julday(year, month, day, hour + minute / 60.0),
                                      place_obj)
            lagna = natal[0][1][0]
            natal_sign = {pidx: rasi for pidx, (rasi, _d) in natal[1:] if pidx in PLANET_NAMES}
            name = PLANET_NAMES.get

            def house_of(sign0):
                return (sign0 - lagna) % 12 + 1

            # The houses each graha rules, counted from this Lagna (nodes rule none).
            rules: Dict[str, List[int]] = {}
            for h in range(1, 13):
                rules.setdefault(RASI_LORDS[(lagna + h - 1) % 12], []).append(h)

            jd_start = swe.julday(start.year, start.month, start.day, 0.0)
            jd_end = swe.julday(end.year, end.month, end.day, 0.0)

            def iso(jd):
                g = utils.jd_to_gregorian(jd)
                return f"{g[0]:04d}-{g[1]:02d}-{g[2]:02d}"

            # ── Sign spans of each activating graha ─────────────────────────
            spans: Dict[int, List[tuple]] = {}
            for p in _ACTIVATION_PLANETS:
                raw = AstrologyCompute._planet_sign_spans(
                    p, jd_start - _SCAN_BACK_DAYS, jd_end, tz_offset)
                spans[p] = [s for s in raw if s[2] > jd_start]

            mahas, antars = AstrologyCompute._vimsottari_periods(
                dob, tob, place, lat, lon, tz, ayanamsa)

            def running_lords(s_iso, e_iso):
                """Maha/Antar lords overlapping [s, e) → {lord: [level names]}."""
                out: Dict[str, List[str]] = {}
                for lvl, rows in (("Mahadasha", mahas), ("Antardasha", antars)):
                    for r in rows:
                        if r["start"] < e_iso and r["end"] > s_iso:
                            out.setdefault(r["lord"], [])
                            if lvl not in out[r["lord"]]:
                                out[r["lord"]].append(lvl)
                return out

            # ── Transit → natal graha activations ───────────────────────────
            # Natal points a transit can touch: the nine grahas and the Lagna.
            natal_points = dict(natal_sign)
            natal_points["L"] = lagna

            def point_name(q):
                return "Lagna" if q == "L" else name(q)

            activations = []
            for p in _ACTIVATION_PLANETS:
                seen_signs: Dict[int, int] = {}
                for sign0, s, e in spans[p]:
                    seen_signs[sign0] = seen_signs.get(sign0, 0) + 1
                    s_iso, e_iso = iso(s), iso(e)
                    lords_then = running_lords(max(s_iso, start_iso), min(e_iso, end_iso))
                    for tsign, how in AstrologyCompute._influenced_signs(p, sign0).items():
                        hit = [q for q, ns in natal_points.items() if ns == tsign]
                        for q in hit:
                            if q == p and how == "occupies":
                                kind = "return"
                            else:
                                kind = how
                            # The running dasha lord this touch involves —
                            # the transit itself, or the natal graha.
                            links = []
                            for who in dict.fromkeys((name(p), point_name(q))):
                                for lvl in lords_then.get(who, []):
                                    links.append({"lord": who, "level": lvl})
                            activations.append({
                                "transit": name(p),
                                "natal": point_name(q),
                                "how": kind,
                                "natal_sign": ZODIAC_NAMES[tsign],
                                "house_from_lagna": house_of(tsign),
                                "natal_rules_houses": rules.get(point_name(q), []),
                                "start": s_iso, "end": e_iso,
                                "began_before_window": s < jd_start,
                                "pass": seen_signs[sign0],
                                "fast_trigger": p in _FAST,
                                "dasha_links": links,
                            })
            activations.sort(key=lambda a: (not a["dasha_links"], a["fast_trigger"], a["start"]))

            # ── Double transit (Jupiter + Saturn) per house ─────────────────
            def influence_intervals(p, target_signs):
                """Spans where graha p influences any of `target_signs`, with how:
                [{"how": "occupies" | "5th aspect", "on": "house" | "lord"}]."""
                out = []
                for sign0, s, e in spans[p]:
                    inf = AstrologyCompute._influenced_signs(p, sign0)
                    hows = [{"how": inf[t], "on": on} for t, on in target_signs if t in inf]
                    if hows:
                        out.append((max(s, jd_start), min(e, jd_end), hows))
                return out

            double = []
            for h in range(1, 13):
                hs = (lagna + h - 1) % 12
                lord = RASI_LORDS[hs]
                lord_pidx = next((q for q in natal_sign if name(q) == lord), None)
                targets = [(hs, "house")]
                if lord_pidx is not None:
                    targets.append((natal_sign[lord_pidx], "lord"))
                ju = influence_intervals(4, targets)
                sa = influence_intervals(6, targets)
                for js, je, jh in ju:
                    for ss, se, sh in sa:
                        a, b = max(js, ss), min(je, se)
                        if b - a < 1.0:
                            continue
                        a_iso, b_iso = iso(a), iso(b)
                        lords_then = running_lords(a_iso, b_iso)
                        links = [{"lord": lo, "levels": lv, "relation": "rules"}
                                 for lo, lv in lords_then.items() if h in rules.get(lo, [])]
                        links += [{"lord": lo, "levels": lv, "relation": "occupies"}
                                  for lo, lv in lords_then.items()
                                  if any(name(q) == lo and natal_sign[q] == hs for q in natal_sign)]
                        double.append({
                            "house_from_lagna": h,
                            "house_sign": ZODIAC_NAMES[hs],
                            "house_lord": lord,
                            "start": a_iso, "end": b_iso,
                            "jupiter": jh, "saturn": sh,
                            "dasha_links": links,
                        })
            # A retrograde/ingress boundary changes *how* the pair holds a house,
            # not *whether* — fold back-to-back windows of one house into one.
            double.sort(key=lambda d: (d["house_from_lagna"], d["start"]))
            merged = []
            for d in double:
                last = merged[-1] if merged else None
                if last and last["house_from_lagna"] == d["house_from_lagna"] \
                        and d["start"] <= last["end"]:
                    last["end"] = max(last["end"], d["end"])
                    for k in ("jupiter", "saturn", "dasha_links"):
                        last[k] += [x for x in d[k] if x not in last[k]]
                else:
                    merged.append(d)
            double = sorted(merged, key=lambda d: (d["start"], d["house_from_lagna"]))

            # ── Vimsottari handovers inside the window ──────────────────────
            handovers = []
            for lvl, rows in (("Mahadasha", mahas), ("Antardasha", antars)):
                for prev, nxt in zip(rows, rows[1:]):
                    b = nxt["start"]
                    if not (start_iso <= b <= end_iso):
                        continue
                    row = {"level": lvl, "date": b, "from": prev["lord"], "to": nxt["lord"],
                           "from_rules_houses": rules.get(prev["lord"], []),
                           "to_rules_houses": rules.get(nxt["lord"], [])}
                    if lvl == "Antardasha":
                        row["mahadasha"] = nxt["maha"]
                    row["double_transit_active"] = sorted({
                        d["house_from_lagna"] for d in double if d["start"] <= b <= d["end"]})
                    row["activations_active"] = [
                        {"transit": a["transit"], "how": a["how"], "natal": a["natal"]}
                        for a in activations
                        if a["start"] <= b <= a["end"] and not a["fast_trigger"]]
                    handovers.append(row)
            handovers.sort(key=lambda r: r["date"])

            return {
                "status": "success",
                "window": {"from": start_iso, "to": end_iso, "months": months},
                "lagna_sign": ZODIAC_NAMES[lagna],
                "method": ("Parashari sign-based graha drishti (engine table: all "
                           "grahas 7th; Mars 4/8, Jupiter 5/9, Saturn 3/10; nodes 7th). "
                           "Double transit = Jupiter and Saturn both influencing a "
                           "house or its lord at once (K.N. Rao). Houses are whole-sign "
                           "from the natal Lagna."),
                "double_transit": double,
                "activations": activations,
                "dasha_handovers": handovers,
                "note": ("Transits only deliver what the natal chart promises and the "
                         "running dasha activates: weigh windows with dasha_links first. "
                         "'pass' > 1 means a retrograde re-entry into the same sign. "
                         "A handover's date is exact; no fixed sandhi width is assumed."),
            }
        except Exception as e:
            import traceback
            traceback.print_exc()
            return {"error": str(e), "status": "failed"}
        finally:
            _set_ayanamsa(DEFAULT_AYANAMSA)

    @staticmethod
    def get_dasha_sandhi(dob: str, tob: str, place: str,
                         lat: Optional[float] = None, lon: Optional[float] = None,
                         tz: Optional[float] = None, months: int = 24,
                         from_date: Optional[str] = None, depth: int = 3,
                         ayanamsa: str = DEFAULT_AYANAMSA) -> Dict:
        """Vimsottari handovers ("sandhi") in a window, down to `depth` (1 Maha,
        2 Antar, 3 Pratyantar). Each names both lords, what each rules and occupies
        in the natal chart, and the double transits and slow-planet touches live on
        the date — from `get_activation_windows`, so the two can never disagree.

        A sandhi is reported as its exact date. The texts give no single width for
        the junction, so none is assumed; a larger handover simply ranks higher."""
        if not ENGINE_AVAILABLE:
            return {"error": "Jyotir AI engine not available", "status": "failed"}
        try:
            from datetime import datetime, timedelta
            months = max(1, min(int(months or 24), 60))
            depth = max(1, min(int(depth or 3), 3))
            start = datetime.strptime(from_date, "%Y-%m-%d") if from_date else datetime.now()
            end = start + timedelta(days=int(months * 30.44))
            start_iso, end_iso = start.strftime("%Y-%m-%d"), end.strftime("%Y-%m-%d")
            kw = dict(lat=lat, lon=lon, tz=tz, ayanamsa=ayanamsa)

            act = AstrologyCompute.get_activation_windows(
                dob, tob, place, months=months, from_date=start_iso, **kw)
            if act.get("status") != "success":
                return act
            _set_ayanamsa(ayanamsa)

            # Natal placements of each lord: houses ruled and the house occupied.
            y, m, d = map(int, dob.split("-"))
            tp = tob.split(":")
            hh = int(tp[0]); mm = int(tp[1]) if len(tp) > 1 else 0
            plat, plon = (lat, lon) if lat is not None and lon is not None else (13.0827, 80.2707)
            place_obj = drik.Place(place, plat, plon, tz if tz is not None else 5.5)
            natal = charts.rasi_chart(swe.julday(y, m, d, hh + mm / 60.0), place_obj)
            lagna = natal[0][1][0]
            occupies = {PLANET_NAMES[p]: (r - lagna) % 12 + 1
                        for p, (r, _d) in natal[1:] if p in PLANET_NAMES}
            rules: Dict[str, List[int]] = {}
            for h in range(1, 13):
                rules.setdefault(RASI_LORDS[(lagna + h - 1) % 12], []).append(h)

            def lord_info(lo):
                return {"lord": lo, "rules_houses": rules.get(lo, []),
                        "occupies_house": occupies.get(lo)}

            # Every period at each level, full precision from the engine. Only the
            # branches overlapping the window are expanded.
            def children(path):
                r = AstrologyCompute.get_dasha_children(dob, tob, place, path, **kw)
                return r.get("children") or []

            mahas, _ = AstrologyCompute._vimsottari_periods(dob, tob, place, lat, lon, tz, ayanamsa)
            levels = {1: [{"path": [r["lord"]], "start": r["start"], "end": r["end"]}
                          for r in mahas]}
            names = {1: "Mahadasha", 2: "Antardasha", 3: "Pratyantardasha"}
            for lvl in range(2, depth + 1):
                rows = []
                for parent in levels[lvl - 1]:
                    if parent["end"] < start_iso or parent["start"] > end_iso:
                        continue
                    rows += [{"path": c["path"], "start": c["start_date"], "end": c["end_date"]}
                             for c in children(parent["path"])]
                levels[lvl] = rows

            sandhis = []
            for lvl, rows in levels.items():
                for prev, nxt in zip(rows, rows[1:]):
                    b = nxt["start"]
                    if not (start_iso <= b <= end_iso):
                        continue
                    # The deepest level at which the lords actually change: a new
                    # Antar also starts a new Pratyantar, reported once, at the top.
                    if lvl > 1 and prev["path"][:-1] != nxt["path"][:-1]:
                        continue
                    sandhis.append({
                        "level": names[lvl], "date": b,
                        "running_above": nxt["path"][:-1],
                        "from": lord_info(prev["path"][-1]),
                        "to": lord_info(nxt["path"][-1]),
                        "double_transit_active": sorted({
                            dt["house_from_lagna"] for dt in act["double_transit"]
                            if dt["start"] <= b <= dt["end"]}),
                        "slow_activations_active": [
                            {"transit": a["transit"], "how": a["how"], "natal": a["natal"]}
                            for a in act["activations"]
                            if a["start"] <= b <= a["end"] and not a["fast_trigger"]],
                    })
            sandhis.sort(key=lambda r: (r["date"], list(names.values()).index(r["level"])))
            return {
                "status": "success",
                "window": {"from": start_iso, "to": end_iso, "months": months},
                "depth": names[depth],
                "sandhis": sandhis,
                "note": ("Each sandhi is the exact date one Vimsottari lord hands over "
                         "to the next. Weigh a Mahadasha change above an Antardasha, "
                         "and that above a Pratyantardasha. Read what the outgoing lord "
                         "closes and the incoming lord opens through the houses each "
                         "rules and occupies. No fixed sandhi width is assumed."),
            }
        except Exception as e:
            import traceback
            traceback.print_exc()
            return {"error": str(e), "status": "failed"}
        finally:
            _set_ayanamsa(DEFAULT_AYANAMSA)

    @staticmethod
    def get_journal_patterns(dob: str, tob: str, place: str, entries: List[Dict],
                             lat: Optional[float] = None, lon: Optional[float] = None,
                             tz: Optional[float] = None,
                             ayanamsa: str = DEFAULT_AYANAMSA) -> Dict:
        """Group the user's logged life events by the chart state on each date:
        the Vimsottari Maha/Antar lords and the houses Jupiter and Saturn were
        transiting (from the Lagna and from the Moon)."""
        if not ENGINE_AVAILABLE:
            return {"error": "Jyotir AI engine not available", "status": "failed"}
        try:
            _set_ayanamsa(ayanamsa)
            year, month, day = map(int, dob.split("-"))
            tp = tob.split(":")
            hour = int(tp[0]); minute = int(tp[1]) if len(tp) > 1 else 0
            if lat is None or lon is None:
                lat, lon = 13.0827, 80.2707
            tz_offset = tz if tz is not None else 5.5
            place_obj = drik.Place(place, lat, lon, tz_offset)
            natal = charts.rasi_chart(swe.julday(year, month, day, hour + minute / 60.0),
                                      place_obj)
            lagna, moon = natal[0][1][0], natal[2][1][0]
            rules: Dict[str, List[int]] = {}
            for h in range(1, 13):
                rules.setdefault(RASI_LORDS[(lagna + h - 1) % 12], []).append(h)

            mahas, antars = AstrologyCompute._vimsottari_periods(
                dob, tob, place, lat, lon, tz, ayanamsa)

            def bump(groups, key, cat):
                g = groups.setdefault(key, {"count": 0, "categories": {}})
                g["count"] += 1
                g["categories"][cat] = g["categories"].get(cat, 0) + 1

            rows, by_dasha, by_maha = [], {}, {}
            by_sat_moon, by_jup_lagna = {}, {}
            for e in entries:
                d = (e.get("date") or "")[:10]
                try:
                    y, m, dd = map(int, d.split("-"))
                except ValueError:
                    continue
                cat = e.get("category") or "other"
                ma = AstrologyCompute._period_at(mahas, d)
                an = AstrologyCompute._period_at(antars, d)
                cht = charts.rasi_chart(swe.julday(y, m, dd, 12.0), place_obj)
                sat, jup = cht[7][1][0], cht[5][1][0]          # [0]=Lagna, so +1
                sat_moon = (sat - moon) % 12 + 1
                jup_lagna = (jup - lagna) % 12 + 1
                row = {"date": d, "category": cat, "title": e.get("title"),
                       "mahadasha": ma and ma["lord"], "antardasha": an and an["lord"],
                       "saturn_house_from_moon": sat_moon,
                       "jupiter_house_from_lagna": jup_lagna}
                if an:
                    row["antardasha_lord_rules_houses"] = rules.get(an["lord"], [])
                rows.append(row)
                if ma:
                    bump(by_maha, ma["lord"], cat)
                if ma and an:
                    bump(by_dasha, f"{ma['lord']}/{an['lord']}", cat)
                bump(by_sat_moon, sat_moon, cat)        # house number, 1-12
                bump(by_jup_lagna, jup_lagna, cat)

            def ranked(groups):
                return [{"key": k, **v} for k, v in
                        sorted(groups.items(), key=lambda kv: -kv[1]["count"])]

            n = len(rows)
            return {
                "status": "success",
                "entries_used": n,
                "by_mahadasha": ranked(by_maha),
                "by_dasha_period": ranked(by_dasha),
                "by_saturn_house_from_moon": ranked(by_sat_moon),
                "by_jupiter_house_from_lagna": ranked(by_jup_lagna),
                "events": rows,
                "note": ("Counts of the user's own logged events — testimony, not a "
                         "statistical sample. "
                         + ("Too few entries to call anything a pattern; describe "
                            "what each event coincided with instead."
                            if n < 8 else
                            "A group of one or two is coincidence until more events "
                            "join it; only repeated co-occurrence suggests a pattern.")),
            }
        except Exception as e:
            import traceback
            traceback.print_exc()
            return {"error": str(e), "status": "failed"}
        finally:
            _set_ayanamsa(DEFAULT_AYANAMSA)
