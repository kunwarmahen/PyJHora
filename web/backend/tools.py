"""
Tool registry for the agentic ("tool-call") Ask-AI mode.

Each tool is a thin, provider-neutral wrapper over an `AstrologyCompute` static.
The model is shown only the *free* parameters of each tool (e.g. `varga_factor`);
the birth details (dob/tob/place/lat/lon/tz) and the ayanamsa are **injected by
the backend at dispatch time**, never supplied by the model — so a question can
never be redirected to a different person or ayanamsa.

Two consumers:
  - `tool_specs()` returns provider-neutral specs (name/description/JSON-schema of
    params). `llm_service` formats these into OpenAI `tools`, Gemini
    `function_declarations`, or the prompt-based JSON-protocol instructions.
  - `dispatch(name, model_args, birth_details, ayanamsa)` validates the name,
    coerces args, runs the handler, and returns a JSON-serialisable result dict.

Result shapes deliberately mirror the per-section shapes assembled by
`chart_context.build_chart_context`, so a section reads the same whether it was
pre-seeded into the prompt or fetched on demand via a tool.
"""
from typing import Any, Callable, Dict, List, Optional

from astrology import (AstrologyCompute, DEFAULT_AYANAMSA, SUPPORTED_VARGAS,
                       SUPPORTED_DASHAS, chart_positions, sanitize,
                       strip_layout, strip_layout_all)
from astrology import yoga_catalog
from chart_context import _running_dasha_chain
import rag


# --------------------------------------------------------------------------- #
# Helpers
# --------------------------------------------------------------------------- #
def _args(birth_details: Dict[str, Any]) -> Dict[str, Any]:
    """Map a BirthDetails dict onto the dob/tob/place/lat/lon/tz kwargs every
    AstrologyCompute method takes."""
    return {
        "dob": birth_details["dob"],
        "tob": birth_details["tob"],
        "place": birth_details.get("place", ""),
        "lat": birth_details.get("latitude"),
        "lon": birth_details.get("longitude"),
        "tz": birth_details.get("timezone"),
    }


class ToolError(Exception):
    """Raised for an unknown tool name or invalid arguments."""


# --------------------------------------------------------------------------- #
# Handlers — each returns a JSON-serialisable dict
# --------------------------------------------------------------------------- #
def _natal_chart(bd, ayanamsa, **_):
    args = _args(bd)
    chart = AstrologyCompute.calculate_birth_chart(ayanamsa=ayanamsa, **args)
    if "error" in chart:
        return chart
    # `rasi`/`house` off the compute layer are sign numbers for the Kundali
    # renderer; chart_positions turns them into real houses from the Lagna.
    natal = chart_positions(chart.get("lagna", {}), chart.get("d1_chart", {}))
    d1 = natal["planets"]
    moon = d1.get("Moon", {})
    sun = d1.get("Sun", {})
    return {
        "house_system": natal["house_system"],
        "lagna": natal["lagna"],
        "moon_sign": {
            "sign_name": moon.get("sign_name", "Unknown"),
            "house": moon.get("house"),
            "nakshatra": moon.get("nakshatra", "Unknown"),
            "nakshatra_pada": moon.get("nakshatra_pada", 0),
        },
        "sun_sign": {
            "sign_name": sun.get("sign_name", "Unknown"),
            "house": sun.get("house"),
            "nakshatra": sun.get("nakshatra", "Unknown"),
            "nakshatra_pada": sun.get("nakshatra_pada", 0),
        },
        "planetary_positions": d1,
    }


def _dasha_chain(bd, ayanamsa, dhasa_type: str = "vimsottari",
                 current_tz: Optional[float] = None, **_):
    args = _args(bd)
    dashas = AstrologyCompute.get_dashas(dhasa_type=dhasa_type,
                                         current_tz=current_tz, ayanamsa=ayanamsa, **args)
    if dashas.get("status") == "failed":
        return dashas
    result = {
        "current_dasha": dashas.get("current_dasha", {}),
        "next_dasha": dashas.get("next_dasha", {}),
        "current_bhukthi": dashas.get("current_bhukthi", {}),
    }
    # The precise running Maha -> Bhukti -> Antara -> Sookshma chain (Vimsottari).
    if dhasa_type == "vimsottari":
        result["dasha_tree"] = _running_dasha_chain(args, dashas, current_tz, ayanamsa=ayanamsa)
    return result


def _dasha_children(bd, ayanamsa, lords_path: Optional[List[str]] = None, **_):
    if not lords_path or not isinstance(lords_path, list):
        raise ToolError("get_dasha_children requires a non-empty 'lords_path' list "
                        "of dasha lords from Maha downward, e.g. ['Venus', 'Sun'].")
    args = _args(bd)
    res = AstrologyCompute.get_dasha_children(lords_path=lords_path, ayanamsa=ayanamsa, **args)
    if res.get("status") != "success":
        return res
    return {"lords_path": lords_path, "children": res.get("children", [])}


def _yogas(bd, ayanamsa, **_):
    y = AstrologyCompute.get_yogas(ayanamsa=ayanamsa, **_args(bd))
    return {"yogas": yoga_catalog.for_ai(y)}


def _doshas(bd, ayanamsa, **_):
    d = AstrologyCompute.get_doshas(ayanamsa=ayanamsa, **_args(bd))
    return {"doshas": d.get("doshas", []) if d.get("status") == "success" else []}


def _check_date(value: Optional[str], arg: str) -> Optional[str]:
    """Validate an optional model-supplied YYYY-MM-DD, so a malformed date is a
    ToolError the model can correct rather than a compute-layer crash."""
    if not value:
        return None
    from datetime import datetime
    try:
        datetime.strptime(str(value), "%Y-%m-%d")
    except ValueError:
        raise ToolError(f"'{arg}' must be a date as YYYY-MM-DD, got {value!r}.")
    return str(value)


# Rides on the timing-only results (§91). A model that skipped the instructions
# and the descriptions still reads the payload it got back.
_FOUNDATION_NOTE = (
    "Timing data only. Events trigger what the natal chart and the running "
    "dasha promise — before interpreting, get the foundation with "
    "get_reading_context (or get_natal_chart), unless it is already in your "
    "context.")


def _transits(bd, ayanamsa, current_tz: Optional[float] = None,
              date: Optional[str] = None, **_):
    # `date` reads the sky on another day — past or future — counted against the
    # same natal chart. Without it, "how did 2026 go" had no transit tool at all
    # and the model told the user so (§91).
    t = AstrologyCompute.get_transits(ayanamsa=ayanamsa, current_tz=current_tz,
                                      current_date=_check_date(date, "date"),
                                      **_args(bd))
    if t.get("status") != "success":
        return t
    return {
        "transit_date": t.get("transit_date"),
        "note": _FOUNDATION_NOTE,
        "natal": strip_layout_all(t.get("natal", {})),
        # Each row already carries house_from_lagna / _moon / _al / _ul; the
        # layout-only sign numbers would compete with them.
        "planets": strip_layout_all(t.get("planets", {})),
        "upcoming": t.get("upcoming", []),
        # The natal arudhas each transit is also counted from (§60):
        # every planet row carries house_from_al / _ul / _padas.
        "arudhas": t.get("arudhas"),
    }


def _now_chart(bd, ayanamsa, current_place: Optional[str] = None,
               current_lat: Optional[float] = None,
               current_lon: Optional[float] = None,
               current_tz: Optional[float] = None, **_):
    """The sky right now, cast as its own chart — not the natal chart, and not a
    transit overlay on it.

    Where it is cast from matters more here than anywhere else: the ascendant
    moves a degree every four minutes, so the wrong meridian doesn't approximate
    this answer, it answers a different question. Hence `location` in the result
    and the instruction in the description to quote it: `current_*` is the
    viewer's real place when the request carried one, and their birth place when
    it did not, and the model must not present the second as the first.
    """
    a = _args(bd)
    lat = current_lat if current_lat is not None else a["lat"]
    lon = current_lon if current_lon is not None else a["lon"]
    tz = current_tz if current_tz is not None else a["tz"]
    from_viewer = current_lat is not None and current_lon is not None
    place = (current_place if from_viewer else None) or a["place"]

    r = AstrologyCompute.get_now_chart(
        place=place or "", lat=lat, lon=lon, tz=tz, current_tz=tz,
        ayanamsa=ayanamsa)
    if r.get("status") != "success":
        return r
    view = chart_positions(r.get("lagna", {}), r.get("d1_chart", {}))
    return {
        "moment": r.get("moment", {}),
        "location": {
            "place": place,
            "source": "viewer_current_location" if from_viewer else "birth_place",
        },
        "house_system": view["house_system"],
        "lagna": view["lagna"],
        "planets": strip_layout_all(view["planets"]),
        "panchanga": r.get("panchanga"),
        "hora_lord": r.get("hora_lord"),
    }


def _ashtakavarga(bd, ayanamsa, **_):
    av = AstrologyCompute.get_ashtakavarga(ayanamsa=ayanamsa, **_args(bd))
    if av.get("status") != "success":
        return av
    # Sarva is the high-signal summary; Bhinna is large, so omit it.
    return {
        "signs": av.get("signs", []),
        "sarva": av.get("sarva", []),
        "sarva_total": av.get("sarva_total"),
    }


def _shadbala(bd, ayanamsa, **_):
    sb = AstrologyCompute.get_shadbala(ayanamsa=ayanamsa, **_args(bd))
    if sb.get("status") != "success":
        return sb
    # Per-planet totals/ratio/rank only (drop the six raw components for economy).
    return {"shadbala": [
        {"planet": p["planet"], "total_rupa": p["total_rupa"],
         "strength_ratio": p["strength_ratio"], "rank": p["rank"],
         "sufficient": p["sufficient"]}
        for p in sb.get("planets", [])
    ]}


def _chart_details(bd, ayanamsa, **_):
    return AstrologyCompute.get_chart_details(ayanamsa=ayanamsa, **_args(bd))


def _aspects(bd, ayanamsa, **_):
    a = AstrologyCompute.get_aspects(ayanamsa=ayanamsa, **_args(bd))
    if a.get("status") != "success":
        return a
    return {"planets": a.get("planets", []), "note": a.get("note")}


def _arudha_padas(bd, ayanamsa, **_):
    a = AstrologyCompute.get_arudha_padas(ayanamsa=ayanamsa, **_args(bd))
    if a.get("status") != "success":
        return a
    return {"arudha_padas": a.get("arudha_padas", []), "note": a.get("note")}


def _divisional_chart(bd, ayanamsa, varga_factor: Optional[int] = None, **_):
    try:
        factor = int(varga_factor)
    except (TypeError, ValueError):
        raise ToolError("get_divisional_chart requires an integer 'varga_factor'.")
    if factor == 1:
        raise ToolError("For the D1/Rasi (natal) chart use get_natal_chart, not "
                        "get_divisional_chart.")
    if factor not in SUPPORTED_VARGAS:
        supported = ", ".join(str(f) for f in sorted(SUPPORTED_VARGAS) if f != 1)
        raise ToolError(f"varga_factor {factor} is not supported. "
                        f"Choose one of: {supported}.")
    vc = AstrologyCompute.calculate_divisional_chart(
        varga_factor=factor, ayanamsa=ayanamsa, **_args(bd))
    if vc.get("status") != "success":
        return vc
    # A varga's houses are counted from the VARGA's own lagna, not the D1's.
    view = chart_positions(vc.get("lagna", {}), vc.get("planets", {}))
    return {
        "varga": vc.get("varga"),
        "code": vc.get("code"),
        "name": vc.get("name"),
        "significance": vc.get("significance"),
        "house_system": view["house_system"],
        "note": (f"Signs and houses here belong to the {vc.get('code')} only, "
                 f"counted from the {vc.get('code')} Lagna. They are NOT natal "
                 f"(D1) placements — never quote them as the birth chart's."),
        "lagna": view["lagna"],
        "planets": view["planets"],
    }


def _panchanga(bd, ayanamsa, date: Optional[str] = None, **_):
    a = _args(bd)
    return AstrologyCompute.get_panchanga(
        date=date, place=a["place"], lat=a["lat"], lon=a["lon"], tz=a["tz"])


def _varshaphal(bd, ayanamsa, year: Optional[int] = None,
                current_tz: Optional[float] = None, **_):
    try:
        yr = int(year)
    except (TypeError, ValueError):
        raise ToolError("get_varshaphal requires an integer 'year' (e.g. 2026).")
    v = AstrologyCompute.get_varshaphal(year=yr, ayanamsa=ayanamsa,
                                        current_tz=current_tz, **_args(bd))
    if v.get("status") != "success":
        return v
    view = chart_positions(v.get("lagna", {}), v.get("planets", {}))
    return {
        "year": v.get("year"),
        "age": v.get("age"),
        "year_entry": v.get("year_entry", {}),
        "house_system": view["house_system"],
        "lagna": view["lagna"],
        "planets": view["planets"],
        "muntha": v.get("muntha", {}),
        "year_lord": v.get("year_lord"),
        "sahams": v.get("sahams", []),
        "tajaka_yogas": v.get("tajaka_yogas", []),
        "annual_dasha": v.get("annual_dasha", {}),
    }


def _pravesh_summary(pravesh):
    if not pravesh:
        return None
    return {
        # lagna carries a drawing-only sign number under `house`; drop it so the
        # model doesn't read it as a bhava.
        "lagna": strip_layout(pravesh.get("lagna") or {}),
        "muntha": pravesh.get("muntha"),
        "year_lord": pravesh.get("year_lord"),
        "tajaka_yogas": pravesh.get("tajaka_yogas", []),
    }


def _fortnightly_digest(bd, ayanamsa, date: Optional[str] = None, **_):
    f = AstrologyCompute.get_fortnightly_digest(date=date, ayanamsa=ayanamsa, **_args(bd))
    if f.get("status") != "success":
        return f
    return {
        "start_date": f.get("start_date"), "end_date": f.get("end_date"),
        "span_days": f.get("span_days"), "window": f.get("window_label"),
        "dasha": f.get("dasha"), "events": f.get("events", []),
        "paksha_pravesha": _pravesh_summary(f.get("pravesh")),
        "highlights": f.get("highlights", []),
    }


def _monthly_digest(bd, ayanamsa, date: Optional[str] = None,
                    basis: Optional[str] = None, **_):
    b = "lunar" if str(basis or "solar").lower() == "lunar" else "solar"
    m = AstrologyCompute.get_monthly_digest(date=date, basis=b, ayanamsa=ayanamsa, **_args(bd))
    if m.get("status") != "success":
        return m
    return {
        "start_date": m.get("start_date"), "end_date": m.get("end_date"),
        "span_days": m.get("span_days"), "basis": b, "window": m.get("window_label"),
        "dasha": m.get("dasha"), "events": m.get("events", []),
        "monthly_pravesha": _pravesh_summary(m.get("pravesh")),
        "highlights": m.get("highlights", []),
    }


def _tithi_pravesha(bd, ayanamsa, year: Optional[int] = None,
                    date: Optional[str] = None, **_):
    yr = int(year) if year not in (None, "") else None
    t = AstrologyCompute.get_tithi_pravesha(year=yr, date=date, ayanamsa=ayanamsa, **_args(bd))
    if t.get("status") != "success":
        return t
    view = chart_positions(t.get("lagna") or {}, t.get("planets") or {})
    return {
        "label": t.get("label"), "window": t.get("window"),
        "house_system": view["house_system"],
        "lagna": view["lagna"], "planets": view["planets"],
        "muntha": t.get("muntha"), "year_lord": t.get("year_lord"),
        "tajaka_yogas": t.get("tajaka_yogas", []),
    }


def _raja_yogas(bd, ayanamsa, **_):
    r = AstrologyCompute.get_raja_yogas(ayanamsa=ayanamsa, **_args(bd))
    if r.get("status") != "success":
        return r
    return {"count": r.get("count"), "raja_yogas": r.get("raja_yogas", [])}


def _planet_conditions(bd, ayanamsa, **_):
    r = AstrologyCompute.get_planet_conditions(ayanamsa=ayanamsa, **_args(bd))
    if r.get("status") != "success":
        return r
    # Only the flagged planets matter to the model; drop the clean ones.
    return {"counts": r.get("counts"),
            "flagged": [{"planet": p["planet"], "sign": p["sign_name"],
                         "house": p["house"],
                         "conditions": [{"name": f["label"], "tone": f["tone"],
                                         **({"partner": f["partner"]} if f.get("partner") else {})}
                                        for f in p["flags"]]}
                        for p in r.get("flagged", [])]}


def _friendships(bd, ayanamsa, **_):
    r = AstrologyCompute.get_friendships(ayanamsa=ayanamsa, **_args(bd))
    if r.get("status") != "success":
        return r
    return {
        "matrix": [{"planet": row["planet"],
                    "relations": {x["to"]: x["label"] for x in row["relations"]
                                  if not x.get("self")}}
                   for row in r.get("matrix", [])],
        "house_lords": [{"house": h["house"], "lord": h["lord"],
                         "lord_in_house": h["lord_house"]}
                        for h in r.get("house_lords", [])],
        "parivartana": r.get("parivartana", []),
    }


def _avasthas(bd, ayanamsa, **_):
    r = AstrologyCompute.get_avasthas(ayanamsa=ayanamsa, **_args(bd))
    if r.get("status") != "success":
        return r
    return {"planets": [{"planet": p["planet"], "sign": p["sign_name"],
                         "dignity": p["dignity"],
                         "baladi": p["baladi"]["state"],
                         "jagradadi": p["jagradadi"]["state"],
                         "deeptadi": p["deeptadi"]["state"],
                         "deeptadi_tone": p["deeptadi"]["tone"]}
                        for p in r.get("planets", [])]}


def _saturn_transits(bd, ayanamsa, **_):
    r = AstrologyCompute.get_saturn_transits(ayanamsa=ayanamsa, **_args(bd))
    if r.get("status") != "success":
        return r
    cur = r.get("current") or {}
    return {
        "moon_sign": r.get("moon_sign"),
        "in_sade_sati": bool(cur.get("sade_sati")),
        "current_phase": (cur.get("sade_sati") or {}).get("current_phase"),
        "in_ashtama": bool(cur.get("ashtama")),
        "in_kantaka": bool(cur.get("kantaka")),
        "sade_sati_periods": [
            {"start": p["start_date"], "end": p["end_date"],
             "is_current": p["is_current"], "is_past": p["is_past"]}
            for p in r.get("sade_sati_periods", [])],
    }


def _kota_chakra(bd, ayanamsa, current_date: Optional[str] = None, **_):
    r = AstrologyCompute.get_kota_chakra(ayanamsa=ayanamsa, current_date=current_date,
                                         **_args(bd))
    if r.get("status") != "success":
        return r
    # Per-ring occupancy only — the 28 star cells are far too much for a prompt,
    # and the reading is about which grahas reached which enclosure.
    return {
        "transit_date": r.get("transit_date"),
        "birth_star": r.get("birth_star", {}).get("name"),
        "kota_swami": r.get("kota_lord"),
        "kota_paala": r.get("kota_paala"),
        "rings": [
            {"ring": ring["name"],
             "malefics": [p["name"] for c in ring["cells"] for p in c["transit"] if p["malefic"]],
             "benefics": [p["name"] for c in ring["cells"] for p in c["transit"] if not p["malefic"]]}
            for ring in r.get("rings", [])],
        "findings": [f["text"] for f in r.get("findings", [])],
    }


def _kaala_chakra(bd, ayanamsa, current_date: Optional[str] = None, **_):
    r = AstrologyCompute.get_kaala_chakra(ayanamsa=ayanamsa, current_date=current_date,
                                          **_args(bd))
    if r.get("status") != "success":
        return r
    return {
        "transit_date": r.get("transit_date"),
        "base_star": r.get("base_star", {}).get("name"),
        "directions": [
            {"direction": d["direction"], "verdict": d["tone"],
             "malefics": d["malefics"], "benefics": d["benefics"]}
            for d in r.get("directions", [])],
        "favourable": r.get("favourable", []),
        "avoid": r.get("avoid", []),
    }


def _tripataki_chakra(bd, ayanamsa, current_date: Optional[str] = None,
                      basis: Optional[str] = None, year: Optional[int] = None, **_):
    r = AstrologyCompute.get_tripataki_chakra(
        ayanamsa=ayanamsa, current_date=current_date,
        basis=basis or "transit", year=year, **_args(bd))
    if r.get("status") != "success":
        return r
    return {
        "basis": r.get("basis"),
        "date": r.get("transit_date"),
        "lagna": r.get("natal_lagna"),
        "moon": r.get("transit_moon"),
        "vedha": [
            {"target": v["target"], "sign": v["sign"], "sign_class": v["sign_class"],
             "verdict": v["tone"],
             "obstructed_by": [f"{h['planet']} from {h['from_sign']}"
                               for h in v["obstructed_by"]]}
            for v in r.get("vedha", [])],
    }


def _sarvatobhadra(bd, ayanamsa, current_date: Optional[str] = None, **_):
    r = AstrologyCompute.get_sarvatobhadra_chakra(
        ayanamsa=ayanamsa, current_date=current_date, **_args(bd))
    if r.get("status") != "success":
        return r
    # The 9x9 grid itself is far too large for a prompt; the findings ARE the reading.
    return {
        "transit_date": r.get("transit_date"),
        "anchors": {k: a.get("name") for k, a in (r.get("anchors") or {}).items()},
        "findings": [
            {"planet": f.get("planet"), "nature": f.get("planet_nature"),
             "kind": f.get("kind"), "tone": f.get("tone"), "on": f.get("label")}
            for f in r.get("findings", [])],
    }


def _dasha_periods(bd, ayanamsa, dhasa_type: str = "",
                   current_tz: Optional[float] = None, **_):
    if not dhasa_type or dhasa_type not in SUPPORTED_DASHAS:
        raise ToolError(
            "get_dasha_periods requires a 'dhasa_type' from: "
            + ", ".join(SUPPORTED_DASHAS) + ". For Vimsottari use get_dasha_chain.")
    r = AstrologyCompute.get_dasha_periods(dhasa_type, ayanamsa=ayanamsa, **_args(bd))
    if r.get("status") != "success":
        return r
    import timezones
    today = timezones.today_at_offset(current_tz)
    periods = r.get("periods", [])
    current = next((p for p in periods
                    if p["start_date"] <= today <= p["end_date"]), None)
    return {
        "dhasa_type": r.get("dhasa_type"),
        "name": r.get("name"),
        "lord_type": r.get("lord_type"),
        "chakra_refs": r.get("chakra_refs"),
        "current": current,
        # Cap the list — Sudarshana runs to 108 one-year periods, which would
        # dominate the prompt. 24 rows covers a lifetime for the multi-year raasi
        # systems and ~24 years of the yearly wheel; `current` is always included
        # above, and total_periods tells the model the list is truncated.
        "periods": periods[:24],
        "total_periods": len(periods),
    }


def _applicable_dashas(bd, ayanamsa, **_):
    r = AstrologyCompute.get_applicable_dashas(ayanamsa=ayanamsa, **_args(bd))
    if r.get("status") != "success":
        return r
    # `picker_key` is the get_dasha_periods `dhasa_type`, so the model can go
    # straight from "this one applies" to actually reading its periods.
    return {
        "applicable": [{"name": a["name"], "why": a["description"],
                        "dhasa_type": a["picker_key"]}
                       for a in r.get("applicable", [])],
        "note": "Vimsottari always applies and is not listed here. These are the "
                "conditional nakshatra dashas whose classical precondition THIS "
                "chart meets; read them alongside Vimsottari, not instead of it.",
    }


def _strength(bd, ayanamsa, **_):
    r = AstrologyCompute.get_strength(ayanamsa=ayanamsa, **_args(bd))
    if r.get("status") != "success":
        return r
    return {
        "shadbala": [{"planet": p["planet"], "total_rupa": p["total_rupa"],
                      "required_rupa": p["required_rupa"], "ratio": p["strength_ratio"],
                      "rank": p["rank"], "sufficient": p["sufficient"]}
                     for p in r.get("planets", [])],
        "bhava_bala": [{"house": b["house"], "signification": b["signification"],
                        "rupa": b["rupa"], "ratio": b["strength_ratio"]}
                       for b in r.get("bhava_bala", [])],
        "vimsopaka": [{"planet": v["planet"], "shodhasavarga": v["shodhasavarga"]}
                      for v in r.get("vimsopaka", [])],
    }


def _upcoming_events(bd, ayanamsa, months: int = 12,
                     current_tz: Optional[float] = None,
                     from_date: Optional[str] = None, **_):
    """The dated things this chart has coming (§70).

    `get_life_timeline` answers "what is running"; this answers "what changes,
    and when" — which is the question a reader actually asks and the one the app
    could not answer at all before. "Today" is the *reader's* date, so a calendar
    never opens on yesterday. `from_date` moves the window (e.g. 2026-01-01 with
    months=12 is a review of 2026) — §91.
    """
    import timezones
    r = AstrologyCompute.get_upcoming_events(
        months=months,
        from_date=(_check_date(from_date, "from_date")
                   or timezones.today_at_offset(current_tz)),
        ayanamsa=ayanamsa, **_args(bd))
    if r.get("status") != "success":
        return r
    return {"from_date": r["from_date"], "to_date": r["to_date"],
            # §91: a small hosted model answered "how is my next year" from this
            # list alone. Results are read even when descriptions aren't.
            "note": _FOUNDATION_NOTE,
            "counts": r["counts"],
            # Capped: a three-year horizon is ~80 events, and the model needs the
            # next ones, not all of them.
            "events": r["events"][:40]}


def _life_timeline(bd, ayanamsa, target_date: Optional[str] = None,
                   current_tz: Optional[float] = None, **_):
    # A specific date → the "what's running" window context (maha/bhukti, Saturn
    # phase, nearby ingresses/eclipses). No date → a compact overview: the current
    # dasha, the active Saturn phase, and the next few slow-planet ingresses.
    if target_date:
        c = AstrologyCompute.get_timeline_window_context(
            target_date=target_date, ayanamsa=ayanamsa, **_args(bd))
        if c.get("status") != "success":
            return c
        return {"target_date": c.get("target_date"), "moon_sign": c.get("moon_sign"),
                "maha": c.get("maha"), "bhukti": c.get("bhukti"),
                "saturn_phase": c.get("saturn_phase"),
                "ingresses": c.get("ingresses", []), "eclipses": c.get("eclipses", [])}
    tl = AstrologyCompute.get_life_timeline(
        years_before=1, years_after=5, ayanamsa=ayanamsa, **_args(bd))
    if tl.get("status") != "success":
        return tl
    cur_maha = next((m for m in tl.get("maha_bands", []) if m.get("is_current")), None)
    cur_bhukti = next((b for b in tl.get("bhukti_bands", []) if b.get("is_current")), None)
    cur_sat = next((p for p in tl.get("saturn_phases", []) if p.get("is_current")), None)
    # The timeline window opens a year back (it draws the past too), so its
    # ingress list starts in the past. Labelled "next", those read as coming —
    # a hosted model told the owner a 2025 Jupiter ingress was ahead (§91).
    import timezones
    today = timezones.today_at_offset(current_tz)
    return {
        "as_of": today,
        "note": _FOUNDATION_NOTE,
        "moon_sign": tl.get("moon_sign"),
        "current_maha": cur_maha, "current_bhukti": cur_bhukti,
        "current_saturn_phase": cur_sat,
        "next_ingresses": [i for i in tl.get("ingresses", [])
                           if i.get("date", "") >= today][:6],
        "upcoming_eclipses": [e for e in tl.get("eclipses", [])
                              if e.get("date", "") >= today][:4],
    }


# --------------------------------------------------------------------------- #
# get_reading_context (§91) — the foundation of a reading in one call
# --------------------------------------------------------------------------- #
# A hosted client (claude.ai) loads tools by keyword search, so a reading built
# from whatever its search happened to surface can skip the natal chart
# entirely — it did: five turns, seven tools, never get_natal_chart, and a
# career reading with no house lords. This bundles the parts every topic reading
# stands on, so missing a tool can't leave a reading without them.
#
# topic → (focus houses from the Lagna, the varga the tradition reads it in).
# The D9 rides along with every topic — it is where a planet's natal promise is
# confirmed or undone — so "general" names the D10 and gets both (§91: Sonnet
# wrote a year forecast that said it "hadn't cross-checked D9, D10").
READING_TOPICS: Dict[str, Any] = {
    "general":      ([1, 4, 7, 10], 10),
    "career":       ([10, 6, 2, 11], 10),
    "money":        ([2, 11, 5, 9], 2),
    "relationships": ([7, 2, 11, 5], 9),
    "health":       ([1, 6, 8, 12], 30),
    "education":    ([4, 5, 9, 2], 24),
    "children":     ([5, 9, 11], 7),
    "property":     ([4, 11, 2], 4),
    "siblings":     ([3, 11], 3),
    "spirituality": ([9, 12, 5], 20),
    "foreign":      ([12, 9, 3, 7], 4),
}

# Specific follow-up tools per topic, named so the model can go deeper.
_TOPIC_NEXT: Dict[str, List[str]] = {
    "general":      ["get_yogas", "get_strength", "get_upcoming_events"],
    "career":       ["get_raja_yogas", "get_strength", "get_jaimini", "get_sahams"],
    "money":        ["get_ashtakavarga", "get_yogas", "get_sahams", "get_strength"],
    "relationships": ["get_arudha_padas", "get_doshas", "get_jaimini"],
    "health":       ["get_strength", "get_planet_conditions", "get_longevity"],
    "education":    ["get_yogas", "get_strength", "get_sahams"],
    "children":     ["get_yogas", "get_sahams", "get_jaimini"],
    "property":     ["get_ashtakavarga", "get_strength", "get_arudha_padas"],
    "siblings":     ["get_aspects", "get_strength"],
    "spirituality": ["get_jaimini", "get_yogas", "get_nadi"],
    "foreign":      ["get_arudha_padas", "get_yogas", "get_aspects"],
}

_HOUSE_MEANING = [
    "Self, body, vitality", "Wealth, family, speech", "Courage, siblings, effort",
    "Home, mother, property, comfort", "Children, intellect, learning, merit",
    "Health, enemies, debts, service", "Partner, marriage, partnerships",
    "Longevity, sudden change, hidden matters", "Fortune, dharma, father, teachers",
    "Career, status, action", "Gains, income, networks, aspirations",
    "Loss, expense, foreign lands, liberation",
]


def _reading_context(bd, ayanamsa, topic: str = "general",
                     date: Optional[str] = None,
                     current_tz: Optional[float] = None, **_):
    from chart_context import _house_rulers
    import timezones

    topic = (topic or "general").strip().lower()
    if topic not in READING_TOPICS:
        raise ToolError(f"Unknown topic {topic!r}. Choose one of: "
                        f"{', '.join(READING_TOPICS)}.")
    date = _check_date(date, "date")
    today = timezones.today_at_offset(current_tz)
    as_of = date or today
    houses, varga = READING_TOPICS[topic]

    # One transit call carries the natal chart (with lordships) AND the sky on
    # the chosen day, counted from it.
    t = AstrologyCompute.get_transits(ayanamsa=ayanamsa, current_tz=current_tz,
                                      current_date=date, **_args(bd))
    if t.get("status") != "success":
        return t
    natal = t.get("natal") or {}
    natal_planets = natal.get("planets") or {}
    lagna = natal.get("lagna") or {}
    rulers = _house_rulers(lagna)

    focus = []
    for h in houses:
        r = rulers[h - 1]
        lord = natal_planets.get(r["lord"], {})
        focus.append({
            "house": h,
            "signifies": _HOUSE_MEANING[h - 1],
            "sign": r["sign"],
            "lord": r["lord"],
            "lord_sits_in": {"house": lord.get("house"), "sign": lord.get("sign_name"),
                             "retrograde": lord.get("retrograde")},
            "occupants": sorted(n for n, p in natal_planets.items()
                                if p.get("house") == h),
        })

    # Dasha running on the chosen day.
    if date:
        w = AstrologyCompute.get_timeline_window_context(
            target_date=date, ayanamsa=ayanamsa, **_args(bd))
        dasha = ({"mahadasha": w.get("maha"), "antardasha": w.get("bhukti")}
                 if w.get("status") == "success" else {"error": w.get("error")})
        saturn_phase = w.get("saturn_phase") if w.get("status") == "success" else None
        if saturn_phase:
            # `is_current` is relative to today; here the phase covers `date`.
            saturn_phase = {k: v for k, v in saturn_phase.items() if k != "is_current"}
        events = {"window": "±9 months around the date",
                  "ingresses": w.get("ingresses", []),
                  "eclipses": w.get("eclipses", [])}
    else:
        chain = _dasha_chain(bd, ayanamsa, current_tz=current_tz)
        dasha = {"chain": chain.get("dasha_tree") or chain.get("error"),
                 "next_mahadasha": chain.get("next_dasha")}
        tl = _life_timeline(bd, ayanamsa, current_tz=current_tz)
        saturn_phase = tl.get("current_saturn_phase")
        up = _upcoming_events(bd, ayanamsa, months=12, current_tz=current_tz)
        events = {"window": "next 12 months", "events": up.get("events", [])[:15]}

    vargas = {}
    for f in ([9] + ([varga] if varga != 9 else [])):
        vc = _divisional_chart(bd, ayanamsa, varga_factor=f)
        vargas[vc.get("code") or f"D{f}"] = vc

    return {
        "topic": topic,
        "as_of": as_of,
        "is_past": as_of < today,
        "how_to_use": (
            "Read the natal promise first (focus houses: their lords, where the "
            "lords sit, occupants; then confirm in the vargas — D9 for every "
            "planet's real strength, plus the topic's own varga), then time it "
            "with the dasha "
            "lords — which houses they own and occupy — and only then the "
            "transits. Transit `sav_bindus` are the Sarva Ashtakavarga bindus of "
            "the SIGN being transited (28+ = supportive), not a planet's "
            "strength."),
        "natal": {
            "lagna": {"sign_name": lagna.get("sign_name"),
                      "degrees": lagna.get("degrees")},
            "moon": {k: (natal.get("moon") or {}).get(k)
                     for k in ("sign_name", "degrees", "nakshatra")},
            "planets": {n: {k: p.get(k) for k in
                            ("sign_name", "degrees", "house", "nakshatra",
                             "retrograde", "owns_houses")}
                        for n, p in natal_planets.items()},
        },
        "focus_houses": focus,
        "vargas": vargas,
        "dasha": dasha,
        "saturn_phase_from_moon": saturn_phase,
        "transits": {
            "date": t.get("transit_date"),
            "planets": {n: {k: p.get(k) for k in
                            ("sign_name", "house_from_lagna", "house_from_moon",
                             "retrograde", "sav_bindus", "bindu_label")}
                        for n, p in (t.get("planets") or {}).items()},
        },
        "events": events,
        "go_deeper_with": _TOPIC_NEXT[topic],
    }


def _nadi(bd, ayanamsa, gender: Optional[int] = None, **_):
    # Nadi karaka reading: the fixed significators + placement by sign, the life
    # themes each karaka heads, and the slow-graha transit triggers.
    r = AstrologyCompute.get_nadi_reading(gender=gender, ayanamsa=ayanamsa, **_args(bd))
    if r.get("status") != "success":
        return r
    return {
        "ascendant": r.get("ascendant"), "moon_sign": r.get("moon_sign"),
        "spouse_karaka": r.get("spouse_karaka"),
        "karakas": [
            {"planet": k["planet"], "signifies": k["significations"],
             "sign": k["sign_name"], "dispositor": k["sign_lord"],
             "star_lord": k["star_lord"], "conjunct": k["conjunct"]}
            for k in r.get("karakas", [])
        ],
        "themes": r.get("themes", []),
        "triggers": r.get("triggers", [])[:8],
    }


def _longevity(bd, ayanamsa, **_):
    r = AstrologyCompute.get_longevity(ayanamsa=ayanamsa, **_args(bd))
    if r.get("status") != "success":
        return r
    return {"category_name": r.get("category_name"),
            "category_desc": r.get("category_desc"),
            "factors": r.get("factors", [])}


def _pancha_pakshi(bd, ayanamsa, date: Optional[str] = None,
                   current_place: Optional[str] = None,
                   current_lat: Optional[float] = None,
                   current_lon: Optional[float] = None,
                   current_tz: Optional[float] = None, **_):
    r = AstrologyCompute.get_pancha_pakshi(
        date=date, current_place=current_place, current_lat=current_lat,
        current_lon=current_lon, current_tz=current_tz, ayanamsa=ayanamsa, **_args(bd))
    if r.get("status") != "success":
        return r
    # Trim the full 10×5 timeline to the summary the model actually needs.
    return {
        "date": r.get("date"),
        # These are wall-clock windows; without the place they are in, the model
        # can only present them as bare numbers and the reader cannot know which
        # clock to read them on.
        "place": r.get("place"),
        "birth_bird": r.get("birth_bird", {}),
        "best_times": r.get("best_times", []),
        "avoid_times": r.get("avoid_times", []),
    }


def _sphuta(bd, ayanamsa, **_):
    r = AstrologyCompute.get_sphuta(ayanamsa=ayanamsa, **_args(bd))
    if r.get("status") != "success":
        return r
    return {"sphutas": r.get("sphutas", [])}


def _special_points(bd, ayanamsa, **_):
    r = AstrologyCompute.get_special_points(ayanamsa=ayanamsa, **_args(bd))
    if r.get("status") != "success":
        return r
    return {
        "lagna_sign_name": r.get("lagna_sign_name"),
        "special_lagnas": r.get("special_lagnas", []),
        "upagrahas": r.get("upagrahas", []),
        "varnadas": r.get("varnadas", []),
        "varnada_method_name": r.get("varnada_method_name"),
        "sphutas": r.get("sphutas", []),
        "interpreted": r.get("interpreted", []),
        "note": r.get("note"),
    }


def _sahams(bd, ayanamsa, **_):
    r = AstrologyCompute.get_sahams(ayanamsa=ayanamsa, **_args(bd))
    if r.get("status") != "success":
        return r
    return {"sahams": r.get("sahams", [])}


def _argala(bd, ayanamsa, **_):
    r = AstrologyCompute.get_argala(ayanamsa=ayanamsa, **_args(bd))
    if r.get("status") != "success":
        return r
    # Only the houses with a net argala/virodhargala are worth the tokens.
    houses = [h for h in r.get("houses", []) if h.get("net") not in (None, "none", "balanced")]
    return {"houses": houses}


def _kp(bd, ayanamsa, **_):
    a = _args(bd)
    r = AstrologyCompute.get_kp_details(dob=a["dob"], tob=a["tob"], place=a["place"],
                                        lat=a["lat"], lon=a["lon"], tz=a["tz"])
    if r.get("status") != "success":
        return r
    return {"planets": r.get("planets", []), "cusps": r.get("cusps", []),
            "significators": r.get("significators", {}),
            "ruling_planets": (r.get("ruling_planets") or {}).get("planets", [])}


def _jaimini(bd, ayanamsa, **_):
    r = AstrologyCompute.get_jaimini(ayanamsa=ayanamsa, **_args(bd))
    if r.get("status") != "success":
        return r
    return {"chara_karakas": r.get("chara_karakas", []),
            "atmakaraka": r.get("atmakaraka"),
            "karakamsa": r.get("karakamsa", {}), "swamsa": r.get("swamsa", {}),
            "argala": r.get("argala", [])}


def _vedic_clock(bd, ayanamsa, date: Optional[str] = None, **_):
    # Ephemeris-only (no ayanamsa): pass just the location fields.
    a = _args(bd)
    r = AstrologyCompute.get_vedic_clock(date=date, place=a["place"],
                                         lat=a["lat"], lon=a["lon"], tz=a["tz"])
    if r.get("status") != "success":
        return r
    return {"date": r.get("date"), "sunrise": r.get("sunrise"), "sunset": r.get("sunset"),
            "ghati": r.get("ghati"), "vighati": r.get("vighati"),
            "current_hora": r.get("current_hora"), "panchanga": r.get("panchanga")}


def _muhurta_day_row(d):
    """One day of a muhurta scan, flattened for a model: the almanac limbs plus
    the four personal verdicts, with no nesting to walk."""
    p = d.get("personal") or {}
    tb = p.get("tarabala") or {}
    cb = p.get("chandrabala") or {}
    row = {"date": d["date"], "weekday": d["weekday"], "rating": d["rating"],
           "score": d["score"], "panchanga_score": d.get("panchanga_score"),
           "nakshatra": d["nakshatra"]["name"], "tithi": d["tithi"]["name"]}
    if tb:
        row["tara_bala"] = f"{tb.get('tara')} ({tb.get('tone')})"
    if cb:
        row["chandra_bala"] = (f"the Moon transits house {cb.get('position')} counted "
                               f"from the natal Moon ({cb.get('tone')})")
    for lord in (p.get("dasha") or {}).get("lords", []):
        row[f"{lord['level'].lower()}_lord_gochara"] = (
            f"{lord['lord']} transits house {lord['house_from_moon']} counted from "
            f"the natal Moon — {lord['verdict']}")
    return row


def _muhurta(bd, ayanamsa, activity: str = "general",
             start_date: Optional[str] = None, end_date: Optional[str] = None, **_):
    a = _args(bd)
    # The birth details are already in hand here, so the model always gets the
    # personalised search (§68.6): Tara Bala, Chandra Bala, the running dasha
    # lords' gochara and per-window lagna shuddhi, not the bare almanac.
    r = AstrologyCompute.get_muhurta(
        activity=activity, start_date=start_date, end_date=end_date,
        place=a["place"], lat=a["lat"], lon=a["lon"], tz=a["tz"],
        birth_dob=a["dob"], birth_tob=a["tob"],
        birth_lat=a["lat"], birth_lon=a["lon"], birth_tz=a["tz"],
        ayanamsa=ayanamsa)
    if r.get("status") != "success":
        return r
    return {
        "activity": r.get("activity"),
        "activity_label": r.get("activity_label"),
        "start_date": r.get("start_date"),
        "end_date": r.get("end_date"),
        "personalized": r.get("personalized", False),
        "personal_basis": r.get("personal_basis"),
        "best_windows": r.get("best_windows", [])[:8],
        # The day rows carry the Tara Bala / Chandra Bala verdict the model needs
        # to explain WHY a date is this person's day rather than just a good day.
        # Flattened and capped: the full `personal` block per day over a month-long
        # range is several thousand tokens of nesting for four facts each.
        "days": [_muhurta_day_row(d) for d in r.get("days", [])[:15]],
    }


def _retrograde(bd, ayanamsa, date: Optional[str] = None, **_):
    a = _args(bd)
    r = AstrologyCompute.get_retrograde(date=date, place=a["place"],
                                        lat=a["lat"], lon=a["lon"], tz=a["tz"])
    if r.get("status") != "success":
        return r
    # Drop the heavy orbit arrays — the model only needs status + stations.
    planets = [{k: v for k, v in p.items() if k not in ("orbit_x", "orbit_y")}
               for p in r.get("planets", [])]
    return {"date": r.get("date"), "retrograde_now": r.get("retrograde_now", []),
            "planets": planets, "nodes": r.get("nodes", [])}


def _classical_texts(bd, ayanamsa, query: str = "", **_):
    if not query.strip():
        return {"error": "Provide a `query` describing the topic to look up."}
    passages = rag.retrieve(query, k=3)
    if not passages:
        return {"available": False,
                "note": "No classical-text corpus is indexed (or embeddings are "
                        "unavailable). Answer from chart logic without citations.",
                "passages": []}
    return {"available": True, "passages": passages}


def _journal_entries(bd, ayanamsa, category: Optional[str] = None, **_):
    # The journal is DB-backed (async) so it's pre-fetched by the endpoint and
    # injected onto birth_details as `_journal`; we just filter/return it here.
    entries = bd.get("_journal") or []
    if category:
        entries = [e for e in entries if e.get("category") == category]
    return {"count": len(entries), "entries": entries}


def _reading_outcomes(bd, ayanamsa, **_):
    # Like the journal, this is DB-backed (async) and pre-fetched by the endpoint
    # onto birth_details as `_outcomes`. Only *settled* verdicts are ever put
    # there — a prediction whose window hasn't closed says nothing yet.
    rows = bd.get("_outcomes") or []
    if not rows:
        return {"count": 0, "outcomes": [],
                "note": "This person has not yet told us how any past reading "
                        "turned out. Do not claim a track record."}
    return {"count": len(rows), "outcomes": rows}


def _nakshatra_profile(bd, ayanamsa, current_date: Optional[str] = None, **_):
    r = AstrologyCompute.get_nakshatra_profile(
        ayanamsa=ayanamsa, current_date=current_date, **_args(bd))
    if r.get("status") != "success":
        return r
    cal = r.get("tarabala_calendar", [])
    return {
        "profile": r.get("profile"),
        "moon_sign": r.get("moon_sign"),
        "favourable_days": [c["date"] for c in cal if c["tone"] in ("very_good", "good")],
        "caution_days": [c["date"] for c in cal if c["tone"] in ("bad", "caution")],
    }


def _gochara_phala(bd, ayanamsa, current_date: Optional[str] = None,
                   current_tz: Optional[float] = None, **_):
    r = AstrologyCompute.get_gochara_phala(
        ayanamsa=ayanamsa, current_date=current_date, current_tz=current_tz,
        **_args(bd))
    if r.get("status") != "success":
        return r
    return {
        "transit_date": r.get("transit_date"),
        "moon_sign": r.get("moon_sign"),
        "results": [{"planet": x["planet"], "house_from_moon": x["house_from_moon"],
                     "verdict": x["verdict"], "obstructed_by": x["obstructed_by"]}
                    for x in r.get("results", [])],
    }


def _nakshatra_gochara(bd, ayanamsa, current_date: Optional[str] = None,
                       current_tz: Optional[float] = None,
                       horizon_days: Optional[int] = None, **_):
    r = AstrologyCompute.get_nakshatra_gochara(
        ayanamsa=ayanamsa, current_date=current_date, current_tz=current_tz,
        horizon_days=horizon_days or 1100, **_args(bd))
    if r.get("status") != "success":
        return r
    # Trimmed for the model: the full row carries pada, degrees and every
    # upcoming star, which crowds out the four facts a reading actually uses.
    # `symbolism` stays whole and stays named — it is the block the prompt must
    # be able to point at and call imagery.
    return {
        "transit_date": r.get("transit_date"),
        "janma": r.get("janma"),
        "dasha": r.get("dasha"),
        "grahas": [{
            "planet": g["planet"],
            "retrograde": g["retrograde"],
            "nakshatra": g["nakshatra"],
            "nakshatra_lord": g["nakshatra_lord"],
            "window": g["window"],
            "next_stars": (g.get("upcoming") or [])[:3],
            "tarabala": g["tarabala"],
            "house_from_lagna": g["house_from_lagna"],
            "house_from_moon": g["house_from_moon"],
            "owns_houses": g["owns_houses"],
            "support": g["support"],
            "support_reasons": g["support_reasons"],
            "emphasis": g["emphasis"],
            "symbolism_not_a_rule": g["symbolism"],
        } for g in r.get("grahas", [])],
        "no_window": r.get("no_window"),
    }


# ── §93: two-chart, cuspal and activation tools ────────────────────────────── #
def _profile_directory(bd) -> List[Dict[str, Any]]:
    """The caller's other saved profiles, pre-hung on birth_details as
    `_profiles` by `deps.attach_profile_directory` (DB-backed, so async; the
    dispatch is sync — same convention as `_journal`). A scoped API token only
    ever sees the profiles it may see."""
    return [p for p in (bd.get("_profiles") or [])
            if not (p["birth_details"].get("dob") == bd.get("dob")
                    and p["birth_details"].get("tob") == bd.get("tob"))]


def _compatibility(bd, ayanamsa, partner_profile_id: Optional[str] = None,
                   this_person: Optional[str] = None, **_):
    others = _profile_directory(bd)
    listing = [{"profile_id": p["id"], "profile_name": p["profile_name"]} for p in others]
    partner = next((p for p in others if p["id"] == partner_profile_id), None)
    if partner is None:
        return {"needs": "partner_profile_id",
                "available_profiles": listing,
                "note": ("Call again with the partner's profile_id from this list. "
                         "If the partner is not listed, ask the user to save their "
                         "birth details as a profile first."
                         if listing else
                         "No other saved profile is visible. Ask the user to save "
                         "the partner's birth details as a profile first.")}
    if this_person not in ("male", "female"):
        return {"needs": "this_person",
                "note": ("Ashtakoota is directional (the boy's star against the "
                         "girl's). Pass this_person='male' or 'female' for the "
                         "profile being read; ask the user if you don't know.")}
    me, them = bd, partner["birth_details"]
    m, f = (me, them) if this_person == "male" else (them, me)

    def side(prefix, d):
        return {f"{prefix}_dob": d["dob"], f"{prefix}_tob": d["tob"],
                f"{prefix}_place": d.get("place", ""),
                f"{prefix}_lat": d.get("latitude"), f"{prefix}_lon": d.get("longitude"),
                f"{prefix}_tz": d.get("timezone")}
    kw = {**side("male", m), **side("female", f)}
    c = AstrologyCompute.get_compatibility(
        **kw, tz=next((z for z in (m.get("timezone"), f.get("timezone"))
                       if z is not None), 5.5))
    if "error" in c:
        return c
    ws = AstrologyCompute.get_marriage_workspace(**kw, ayanamsa=ayanamsa)
    me_key, them_key = ("male", "female") if this_person == "male" else ("female", "male")
    star = {"male": c.get("boy"), "female": c.get("girl")}
    seventh = (ws.get("seventh_house") or {}) if ws.get("status") == "success" else {}
    mangal = dict(c.get("mangal_dosha") or {})
    mangal["this_profile"] = mangal.pop("boy" if this_person == "male" else "girl", None)
    mangal["partner"] = mangal.pop("girl" if this_person == "male" else "boy", None)
    return {
        "partner_profile": partner["profile_name"],
        "this_profile_is": this_person,
        "moon_star": {"this_profile": star[me_key], "partner": star[them_key]},
        "ashtakoota": {"total": c.get("total_score"), "max": c.get("max_score"),
                       "verdict": c.get("status"), "kootas": c.get("kootas")},
        "dashakoota": c.get("dashakoota"),
        "mangal_dosha": mangal,
        "seventh_house": {"this_profile": seventh.get(me_key),
                          "partner": seventh.get(them_key)},
        "note": ("Guna milan is one input, not the verdict: read each chart's 7th "
                 "house, its lord, Venus/Jupiter and the D9 alongside it. Houses "
                 "in seventh_house are counted from each person's own Lagna."),
    }


def _bhava_chalit(bd, ayanamsa, method: str = "SRIPATI", **_):
    r = AstrologyCompute.get_bhava_chart(method=method, ayanamsa=ayanamsa, **_args(bd))
    if r.get("status") != "success":
        return r
    from astrology import ZODIAC_NAMES
    lagna_sign = ZODIAC_NAMES.index(r["ascendant_sign_name"])
    planets, shifted = [], []
    for nm, p in r["planets"].items():
        whole = (ZODIAC_NAMES.index(p["sign_name"]) - lagna_sign) % 12 + 1
        row = {"planet": nm, "sign_name": p["sign_name"], "degrees": p["degrees"],
               "house_whole_sign": whole, "bhava_by_cusp": p["bhava"],
               "shifted": whole != p["bhava"]}
        planets.append(row)
        if row["shifted"]:
            shifted.append(f"{nm}: whole-sign house {whole} → bhava {p['bhava']}")
    return {
        "method": r["method"], "method_label": r["method_label"],
        "method_note": r["method_note"],
        "lagna": {"sign_name": r["ascendant_sign_name"], "degrees": r["lagna"]["degrees"]},
        "planets": planets,
        "shifted": shifted,
        "bhavas": [{"bhava": h["bhava"], "cusp_sign_name": h["sign_name"],
                    "start_deg": h["start"], "cusp_deg": h["cusp"], "end_deg": h["end"],
                    "planets": h["planets"]} for h in r["houses"]],
        "note": ("Whole-sign houses from the Lagna stay the primary frame for this "
                 "app's readings. A shifted planet sits near a cusp: its results "
                 "can flow through the bhava it falls in by cusp, so mention both "
                 "and lean on the dasha to decide which shows."),
    }


def _activation_windows(bd, ayanamsa, months: int = 12,
                        current_tz: Optional[float] = None,
                        from_date: Optional[str] = None, **_):
    import timezones
    r = AstrologyCompute.get_activation_windows(
        months=months,
        from_date=(_check_date(from_date, "from_date")
                   or timezones.today_at_offset(current_tz)),
        ayanamsa=ayanamsa, **_args(bd))
    if r.get("status") != "success":
        return r
    r.pop("status", None)
    r["foundation"] = _FOUNDATION_NOTE
    # Ranked dasha-linked first; the long tail of fast Mars touches is noise for
    # a model that needs the next few things that matter.
    r["activations_total"] = len(r["activations"])
    r["activations"] = r["activations"][:60]
    return r


_GRAHAS = ("Sun", "Moon", "Mars", "Mercury", "Jupiter", "Venus", "Saturn", "Rahu", "Ketu")


def _resolve_natal_point(bd, ayanamsa, natal_point: str):
    """'Venus' / 'Lagna' / 'lord_of_7' (or '7th lord') → the natal point's name,
    plus what was asked for when it was a house lord."""
    import re
    raw = (natal_point or "").strip()
    m = re.match(r"^(?:lord[_ ]of[_ ](\d{1,2})|(\d{1,2})(?:st|nd|rd|th)?[_ ]lord)$", raw, re.I)
    if m:
        h = int(m.group(1) or m.group(2))
        if not 1 <= h <= 12:
            raise ToolError("natal_point house must be 1-12.")
        chart = AstrologyCompute.calculate_birth_chart(ayanamsa=ayanamsa, **_args(bd))
        from astrology import ZODIAC_NAMES, RASI_LORDS
        lagna = ZODIAC_NAMES.index(chart["lagna"]["sign_name"]) if "sign_name" in chart.get("lagna", {}) \
            else chart["lagna"]["sign_num"] - 1
        return RASI_LORDS[(lagna + h - 1) % 12], f"lord of house {h}"
    for g in _GRAHAS + ("Lagna",):
        if raw.lower() == g.lower():
            return g, None
    raise ToolError("natal_point must be a graha (e.g. 'Venus'), 'Lagna', or a house "
                    "lord like 'lord_of_7'.")


def _transit_natal_windows(bd, ayanamsa, transit_planet: Optional[str] = None,
                           natal_point: Optional[str] = None, months: int = 24,
                           current_tz: Optional[float] = None,
                           from_date: Optional[str] = None, **_):
    import timezones
    tp = None
    if transit_planet:
        tp = next((g for g in ("Jupiter", "Saturn", "Rahu", "Ketu", "Mars")
                   if g.lower() == str(transit_planet).strip().lower()), None)
        if tp is None:
            raise ToolError("transit_planet must be one of Jupiter, Saturn, Rahu, "
                            "Ketu, Mars (the grahas slow enough to time by).")
    target, asked = (None, None)
    if natal_point:
        target, asked = _resolve_natal_point(bd, ayanamsa, natal_point)
    r = AstrologyCompute.get_activation_windows(
        months=months,
        from_date=(_check_date(from_date, "from_date")
                   or timezones.today_at_offset(current_tz)),
        ayanamsa=ayanamsa, **_args(bd))
    if r.get("status") != "success":
        return r
    rows = [a for a in r["activations"]
            if (tp is None or a["transit"] == tp) and (target is None or a["natal"] == target)]
    rows.sort(key=lambda a: a["start"])
    out = {"window": r["window"], "method": r["method"],
           "transit_planet": tp or "Jupiter, Saturn, Rahu, Ketu, Mars",
           "natal_point": target or "all grahas + Lagna",
           "windows": rows[:80], "count": len(rows),
           "note": ("Sign-based: a window runs while the transiting graha sits in, or "
                    "casts graha drishti on, the natal point's sign — Parashari "
                    "aspects, no orbs. 'pass' > 1 is a retrograde re-entry. Windows "
                    "with dasha_links involve a running dasha lord and weigh most. "
                    + _FOUNDATION_NOTE)}
    if asked:
        out["natal_point_asked"] = asked
    if not rows:
        out["empty_because"] = ("The transiting graha neither occupies nor aspects that "
                                "sign in this window; widen `months` (up to 60).")
    return out


def _dasha_sandhi(bd, ayanamsa, months: int = 24, depth: int = 3,
                  current_tz: Optional[float] = None,
                  from_date: Optional[str] = None, **_):
    import timezones
    r = AstrologyCompute.get_dasha_sandhi(
        months=months, depth=depth,
        from_date=(_check_date(from_date, "from_date")
                   or timezones.today_at_offset(current_tz)),
        ayanamsa=ayanamsa, **_args(bd))
    if r.get("status") != "success":
        return r
    r.pop("status", None)
    r["foundation"] = _FOUNDATION_NOTE
    return r


def _journal_patterns(bd, ayanamsa, **_):
    entries = bd.get("_journal") or []
    outcomes = bd.get("_outcomes") or []
    out: Dict[str, Any] = {}
    if entries:
        r = AstrologyCompute.get_journal_patterns(entries=entries, ayanamsa=ayanamsa,
                                                  **_args(bd))
        if r.get("status") != "success":
            return r
        r.pop("status", None)
        out["journal"] = r
    else:
        out["journal"] = {"entries_used": 0,
                          "note": "No journal entries are logged for this person."}
    # Settled reading outcomes already carry the dasha running when the reading
    # was made (`running_then`); group the user's verdicts by it.
    by_period: Dict[str, Dict[str, int]] = {}
    for o in outcomes:
        key = o.get("running_then") or "unknown"
        v = o.get("user_reported") or "unknown"
        by_period.setdefault(key, {})
        by_period[key][v] = by_period[key].get(v, 0) + 1
    out["reading_outcomes_by_dasha"] = [{"dasha_period": k, "verdicts": v}
                                        for k, v in by_period.items()]
    if not entries and not outcomes:
        out["note"] = ("Nothing logged yet: no pattern can be read. Suggest the "
                       "user log key life events in the Astro-journal.")
    return out


# --------------------------------------------------------------------------- #
# Registry
# --------------------------------------------------------------------------- #
_EMPTY_PARAMS = {"type": "object", "properties": {}, "required": []}

_DASHA_KEYS = ", ".join(sorted(SUPPORTED_DASHAS))

_VARGA_DESC = "; ".join(
    f"{f}={SUPPORTED_VARGAS[f][0]} ({SUPPORTED_VARGAS[f][2]})"
    for f in sorted(SUPPORTED_VARGAS) if f != 1
)


class _Tool:
    __slots__ = ("name", "description", "parameters", "handler")

    def __init__(self, name: str, description: str,
                 parameters: Dict[str, Any], handler: Callable):
        self.name = name
        self.description = description
        self.parameters = parameters
        self.handler = handler


TOOLS: Dict[str, _Tool] = {t.name: t for t in [
    _Tool(
        "get_natal_chart",
        "Natal (D1/Rasi) chart: Lagna, Sun & Moon signs/nakshatras, and the "
        "sign/degrees/nakshatra of all nine grahas plus the house each occupies, "
        "counted from the Lagna. This is the FOUNDATION of every reading: call it "
        "(or get_reading_context, which includes it) before interpreting any "
        "house, lord, life area or timing, unless the natal placements are "
        "already in your context. Never describe houses from transits or events "
        "alone.",
        _EMPTY_PARAMS, _natal_chart,
    ),
    _Tool(
        "get_reading_context",
        "START HERE for any reading or life-area question (career, money, "
        "relationships, health, education, children, property, siblings, "
        "spirituality, foreign, or a general 'how is my year'). One call returns "
        "the foundation: the natal chart with each planet's house and the houses "
        "it rules; the topic's focus houses with their lords, where those lords "
        "sit and who occupies them; the Navamsa (D9) plus the topic's own "
        "divisional chart (D10 career and general, D2 money…); the running dasha; the Saturn phase; the "
        "transits; and the dated events. Pass `date` to read a past or future "
        "point instead of today (e.g. 2026-06-15 for 'how was 2026'). It names "
        "the specific tools to go deeper with. If the natal chart is already in "
        "your context, prefer the specific tools.",
        {"type": "object", "properties": {
            "topic": {"type": "string", "enum": list(READING_TOPICS),
                      "default": "general",
                      "description": "The life area being asked about."},
            "date": {"type": "string",
                     "description": "YYYY-MM-DD to read that point in time "
                                    "(past or future); omit for today."}},
         "required": []},
        _reading_context,
    ),
    _Tool(
        "get_dasha_chain",
        "The currently-running dasha periods. For Vimsottari this returns the full "
        "active chain Mahadasha -> Antardasha (Bhukti) -> Pratyantardasha -> "
        "Sookshma plus the next Mahadasha. Use for timing events; read each lord "
        "through the houses it owns and occupies in the natal chart.",
        {"type": "object", "properties": {
            "dhasa_type": {"type": "string", "default": "vimsottari",
                           "description": "Dasha system; usually 'vimsottari'."}},
         "required": []},
        _dasha_chain,
    ),
    _Tool(
        "get_dasha_children",
        "Drill into the sub-periods of a specific Vimsottari node. Provide the lords "
        "from Maha downward, e.g. ['Venus'] for Venus's Bhuktis, or ['Venus','Sun'] "
        "for the Antaras within Venus-Sun. Use to time events more precisely than the "
        "running chain.",
        {"type": "object", "properties": {
            "lords_path": {"type": "array", "items": {"type": "string"},
                           "description": "Dasha lords from Maha downward."}},
         "required": ["lords_path"]},
        _dasha_children,
    ),
    _Tool(
        "get_yogas",
        "Classical named yogas present in the Rasi chart (name, description, "
        "nature: supportive|challenging). Use for personality, strengths, and "
        "special combinations.",
        _EMPTY_PARAMS, _yogas,
    ),
    _Tool(
        "get_doshas",
        "Common doshas with present/absent status and descriptions (e.g. Mangal/"
        "Kuja, Kaal Sarpa, Sade Sati). Use for marriage, obstacles, afflictions.",
        _EMPTY_PARAMS, _doshas,
    ),
    _Tool(
        "get_transits",
        "Planetary transits (Gochara) over the natal chart — today, or on any "
        "past or future `date`: each planet's sign/degree/nakshatra, house from "
        "natal Lagna and Moon, retrograde flag, plus the following sign "
        "ingresses. `sav_bindus`/`bindu_label` are the Sarva Ashtakavarga bindus "
        "of the SIGN being transited (28+ supports the transit) — NOT a measure "
        "of the planet's own strength. Use for timing, including reviewing a "
        "past period (pass a date in it). Also "
        "counts each transit from the natal bhava arudhas — house_from_al (the "
        "Arudha Lagna: image, standing, the visible face of a matter), "
        "house_from_ul (the Upapada: marriage) and house_from_padas for all "
        "twelve — so a transit can be read for how a season LOOKS as well as how "
        "it feels. The classical good/bad gochara tables are counted from the "
        "Moon, not from an arudha; treat the arudha houses as position only.",
        {"type": "object", "properties": {
            "date": {"type": "string",
                     "description": "YYYY-MM-DD to read the sky on that day "
                                    "(past or future); omit for today."}},
         "required": []},
        _transits,
    ),
    _Tool(
        "get_now_chart",
        "Chart of the moment: the sky RIGHT NOW cast as a chart in its own "
        "right — its own ascendant, planets by house from that ascendant, "
        "today's panchanga and the running hora lord. Distinct from "
        "get_transits, which overlays the same sky on the NATAL chart: use this "
        "one for 'what is the sky doing now', for judging the present moment to "
        "act (muhurta/prashna-flavoured questions), and for the quality of the "
        "hour itself. The result's `location` says which place it was cast for; "
        "when its source is birth_place, say so rather than implying it is "
        "where the user is standing.",
        _EMPTY_PARAMS, _now_chart,
    ),
    _Tool(
        "get_ashtakavarga",
        "Sarva Ashtakavarga: combined benefic bindus per sign (higher = more "
        "supportive), with the total out of 337. Use to gauge which signs/houses "
        "are strong.",
        _EMPTY_PARAMS, _ashtakavarga,
    ),
    _Tool(
        "get_shadbala",
        "Shadbala planetary strength: total rupas, strength ratio (>=1.0 is "
        "sufficient) and rank per planet. Use to judge which planets can deliver "
        "their results.",
        _EMPTY_PARAMS, _shadbala,
    ),
    _Tool(
        "get_chart_details",
        "Additional natal chart details (house-by-house breakdown and related "
        "specifics). Use when a question needs house-level detail beyond the natal "
        "placements.",
        _EMPTY_PARAMS, _chart_details,
    ),
    _Tool(
        "get_aspects",
        "Graha drishti (planetary aspects): for each graha, the houses and planets "
        "it aspects (incl. the Mars 4/8, Jupiter 5/9, Saturn 3/10 special aspects), "
        "the planets it aspects by rasi (sign) drishti, and a 0-100% strength per "
        "graha->planet aspect (100 = full). Use to judge influences on a planet/house.",
        _EMPTY_PARAMS, _aspects,
    ),
    _Tool(
        "get_arudha_padas",
        "Bhava arudhas of the Rasi chart: AL (Arudha Lagna = the perceived self, "
        "image, status and material manifestation), UL (Upapada = spouse/marriage), "
        "and A2..A11 for houses 2-11 — each the sign the arudha falls in. Use for "
        "questions about reputation, public image, how one is seen, or (via UL) the "
        "marriage partner.",
        _EMPTY_PARAMS, _arudha_padas,
    ),
    _Tool(
        "get_divisional_chart",
        "A divisional (varga) chart for a life area, with its own Lagna and the "
        "planet placements — each planet's `house` is counted from THAT chart's "
        "Lagna, not the D1's. Pick the varga_factor by topic — " + _VARGA_DESC + ".",
        {"type": "object", "properties": {
            "varga_factor": {"type": "integer",
                             "enum": [f for f in sorted(SUPPORTED_VARGAS) if f != 1],
                             "description": "Divisional factor, e.g. 9 for Navamsa "
                                            "(marriage), 10 for Dasamsa (career)."}},
         "required": ["varga_factor"]},
        _divisional_chart,
    ),
    _Tool(
        "get_panchanga",
        "Daily almanac (panchanga) for a date at the birth place: tithi, vara, "
        "nakshatra, yoga, karana and key timings. Defaults to today if no date is "
        "given. Use for muhurta / auspicious-timing questions.",
        {"type": "object", "properties": {
            "date": {"type": "string",
                     "description": "Date as YYYY-MM-DD; defaults to today."}},
         "required": []},
        _panchanga,
    ),
    _Tool(
        "get_varshaphal",
        "Varshaphal / Tajaka annual (solar-return) horoscope for a target year: the "
        "annual Ascendant + planet signs, the Muntha (progressed point), the year-lord "
        "(Varsheshwara), key Sahams (sensitive points), present Tajaka yogas, and the "
        "annual Mudda dasha sub-periods. Adds the Tajaka annual view to a 'how is "
        "<year> for me?' reading — call get_reading_context first; this does not "
        "replace the natal chart and dasha.",
        {"type": "object", "properties": {
            "year": {"type": "integer",
                     "description": "Target Gregorian year, e.g. 2026 (>= birth year)."}},
         "required": ["year"]},
        _varshaphal,
    ),
    _Tool(
        "get_fortnightly_digest",
        "A personalized fortnight reading anchored to the Paksha Pravesha chart: "
        "the running lunar fortnight (Shukla or Krishna paksha, ~14.8 days) with "
        "its Lagna/Muntha and Tajaka yogas, the running Vimsottari dasha, and the "
        "transit events (sign-ingresses & retrograde stations) inside the paksha. "
        "Use for 'how is my fortnight / this paksha?' questions.",
        {"type": "object", "properties": {
            "date": {"type": "string",
                     "description": "A date within the target paksha as YYYY-MM-DD; defaults to today."}},
         "required": []},
        _fortnightly_digest,
    ),
    _Tool(
        "get_monthly_digest",
        "A personalized month reading anchored to a progressed monthly chart, plus "
        "the running dasha and the month's transit events. basis='solar' (default) "
        "uses the Maasa Pravesha (Tajaka monthly solar return, ~30.4d); "
        "basis='lunar' uses the birth-tithi return (lunar month, ~29.5d). Either "
        "way the 'month' is that pravesha window, NOT a calendar month. Use for "
        "'how is my month / this month?' questions.",
        {"type": "object", "properties": {
            "date": {"type": "string",
                     "description": "A date within the target month as YYYY-MM-DD; defaults to today."},
            "basis": {"type": "string", "enum": ["solar", "lunar"], "default": "solar",
                      "description": "Which pravesha ladder to cast the monthly chart on."}},
         "required": []},
        _monthly_digest,
    ),
    _Tool(
        "get_tithi_pravesha",
        "Tithi Pravesha — the ANNUAL *lunar*-return chart, cast when the person's "
        "natal tithi and lunar month recur (~354 days). This is the lunar "
        "counterpart of the solar-return Varshaphal (get_varshaphal) and is read "
        "alongside it, classically for the year's emotional/domestic texture. "
        "Returns the TP Lagna, planets, Muntha, year-lord and Tajaka yogas. Use for "
        "'how is this year for me?' when a lunar-return view is wanted.",
        {"type": "object", "properties": {
            "year": {"type": "integer",
                     "description": "Target Gregorian year of the lunar return; defaults to the current TP window."},
            "date": {"type": "string",
                     "description": "A date inside the target TP window as YYYY-MM-DD; defaults to today."}},
         "required": []},
        _tithi_pravesha,
    ),
    _Tool(
        "get_life_timeline",
        "The dasha–transit life timeline. With NO target_date: a compact overview "
        "— the current Vimsottari Mahadasha + Bhukti, the active Sade Sati / Ashtama "
        "/ Kantaka Saturn phase (if any), and the next few Jupiter/Saturn/Rahu "
        "ingresses and eclipses. With a target_date (YYYY-MM-DD): 'what's running' "
        "at that point — the Maha/Bhukti covering it, the Saturn phase, and the "
        "ingresses/eclipses within ~9 months. Use for 'what's happening in my life "
        "now / around <date>', period timing, and Sade Sati questions.",
        {"type": "object", "properties": {
            "target_date": {"type": "string",
                            "description": "A date as YYYY-MM-DD to read that window; omit for a current overview."}},
         "required": []},
        _life_timeline,
    ),
    _Tool(
        "get_upcoming_events",
        "The chart's forward calendar: every dated thing coming up, soonest "
        "first — Mahadasha/Antardasha changes, Sade Sati / Ashtama / Kantaka "
        "phases beginning and ending, Jupiter/Saturn/Mars sign changes and the "
        "nodal axis shifting, retrograde stations, and eclipses (flagged when "
        "one falls on a natal nakshatra). Each event names the house it falls in "
        "counted from the Lagna, the Moon and the Arudha Lagna. Use for 'what is "
        "coming up', 'when does my dasha change', 'when does Sade Sati end'. "
        "NOT a reading on its own: a dated list says WHEN, not what it means for "
        "this chart — for a forecast ('next year', 'this year') call "
        "get_reading_context first. `get_life_timeline` says what is "
        "running NOW; this one says what CHANGES and when. Pass `from_date` to "
        "list a past stretch instead — e.g. from_date=2026-01-01, months=12 "
        "for 'how did 2026 go'.",
        {"type": "object", "properties": {
            "months": {"type": "integer", "default": 12,
                       "description": "How far ahead to look, in months (1-60)."},
            "from_date": {"type": "string",
                          "description": "YYYY-MM-DD the window starts on (past "
                                         "or future); omit for today."}},
         "required": []},
        _upcoming_events,
    ),
    _Tool(
        "get_saturn_transits",
        "Sade Sati and Saturn's transits from the natal Moon: the ~7½-year Sade "
        "Sati cycles (rising/peak/setting phases with dates), Ashtama (8th) and "
        "Kantaka (4th) Shani periods, and whether any is running now. Use for "
        "'am I in Sade Sati?', Saturn-period timing, and Shani questions. Frame it "
        "as a period of maturing, never doom.",
        _EMPTY_PARAMS,
        _saturn_transits,
    ),
    _Tool(
        "get_strength",
        "The full strength picture: Shadbala (six-fold planetary strength — total "
        "vs required rupas, ratio, rank), Bhava Bala (strength of the 12 houses) and "
        "Vimsopaka Bala (varga-dignity 0-20 per planet). Use for 'which planets/"
        "houses are strong or weak' and to weigh whether a graha can deliver its "
        "promise. Strength ≠ good/bad — a strong malefic acts forcefully.",
        _EMPTY_PARAMS,
        _strength,
    ),
    _Tool(
        "get_friendships",
        "Planetary relationships in THIS chart: the compound-friendship matrix "
        "(natural folded with temporal placement — Adhimitra great-friend → "
        "Adhishatru great-enemy), the house-lord placements (which house each "
        "bhava's lord occupies) and any Parivartana (mutual sign exchange). Use to "
        "judge how planets cooperate and how houses are linked.",
        _EMPTY_PARAMS,
        _friendships,
    ),
    _Tool(
        "get_avasthas",
        "The planetary avasthas (states) for the seven grahas — Baladi (infant→"
        "dead by degree, Yuva=prime), Jagradadi (awake/dreaming/asleep by dignity) "
        "and Deeptadi (radiant…agitated). Describes each planet's *vitality and "
        "mood* — how ready it is to give results — complementing raw Shadbala. Use "
        "for nuanced strength questions and why a planet's results feel muted or lively.",
        _EMPTY_PARAMS,
        _avasthas,
    ),
    _Tool(
        "get_planet_conditions",
        "Classical point-conditions (\"flags\") per planet that modify how it "
        "delivers results but don't show on a plain chart: Combust (Asta), "
        "Vargottama, Pushkara Navamsa/Bhaga, Mrityu Bhaga, Marana Karaka Sthana, "
        "Gandanta, Graha Yuddha (planetary war) and Retrograde — each with a "
        "benefic/challenging/neutral tone. Use to sharpen dignity/strength "
        "judgements and when asked why a planet feels strong or strained.",
        _EMPTY_PARAMS,
        _planet_conditions,
    ),
    _Tool(
        "get_raja_yogas",
        "Dedicated Raja Yoga analysis of the natal (Rasi) chart: the fundamental "
        "Kendra-Trikona raja yogas (quadrant lord + trine lord, with a coarse "
        "strength) and the named special types (Dharma-Karmadhipati, Vipareeta, "
        "Neecha-Bhanga) with descriptions. Use for questions about power, status, "
        "success and rise in life.",
        _EMPTY_PARAMS,
        _raja_yogas,
    ),
    _Tool(
        "get_nadi",
        "Nadi karaka reading: reads the chart through the fixed natural "
        "significators (karakas) and their placement by SIGN — setting houses and "
        "aspects aside. Returns each graha's karakatwas, the sign it sits in (and "
        "its dispositor + star-lord), whom it is conjunct, the life themes each "
        "karaka heads (marriage → Venus/Jupiter, career → Saturn, etc.), and the "
        "next Jupiter/Saturn/Rahu transits into the pivotal karaka signs that time "
        "events. Use for karaka-based, conjunction-driven readings and Nadi-style "
        "event timing. Pass gender (0=male, 1=female) to foreground the right "
        "spouse karaka.",
        {"type": "object", "properties": {
            "gender": {"type": "integer", "enum": [0, 1],
                       "description": "0=male, 1=female — selects the spouse karaka."}},
         "required": []},
        _nadi,
    ),
    _Tool(
        "get_longevity",
        "Ayu (longevity) *category* — Alpa (short) / Madhya (medium) / Purna (long) "
        "— from the classical sign-pair Ayurdaya method, with the contributing "
        "factors. Returns a conditional category only, never a death date or age. "
        "Use ONLY when the person explicitly asks about vitality/longevity, and "
        "always frame it gently as conditional and multi-factorial.",
        _EMPTY_PARAMS,
        _longevity,
    ),
    _Tool(
        "get_pancha_pakshi",
        "Pancha Pakshi Sastra day-timing: the person's birth bird and today's (or a "
        "given date's) strongest and weakest activity windows (with clock times). "
        "Use for 'what is a good time today for X' muhurta-style questions.",
        {"type": "object", "properties": {
            "date": {"type": "string",
                     "description": "Date as YYYY-MM-DD; defaults to today."}},
         "required": []},
        _pancha_pakshi,
    ),
    _Tool(
        "get_sphuta",
        "The classical Sphutas — sensitive longitudes derived from the natal chart "
        "(Tri/Chatur/Pancha/Prana/Deha/Beeja/Kshetra/Tithi/Yoga/Yogi/Avayogi), each "
        "as a sign + degree + house. Supporting points that fine-tune longevity, "
        "vitality and progeny reasoning. Do not over-weight the Mrityu point.",
        _EMPTY_PARAMS,
        _sphuta,
    ),
    _Tool(
        "get_special_points",
        "Every non-planetary sensitive longitude in one table, as Jagannatha Hora "
        "prints them: the special lagnas (Bhava/Hora/Ghati/Vighati kaala lagnas, "
        "Sree, Indu, Bhrigu Bindu, Pranapada, Kunda, Varnada), the eleven upagrahas "
        "(six kaala-velas incl. Gulika/Maandi + five solar), Varnada V1..V12 and the "
        "Sphutas. Use Hora Lagna for wealth and income questions (judge the 2nd and "
        "11th from it), Ghati Lagna for power, authority and promotion questions "
        "(judge the 10th from it), Varnada Lagna for the chart's overall direction, "
        "and Gulika for chronic difficulty. The `interpreted` field lists the points "
        "that carry a settled classical rule — report the positions of the others but "
        "do NOT invent verdicts from them.",
        _EMPTY_PARAMS,
        _special_points,
    ),
    _Tool(
        "get_sahams",
        "The 36 natal Sahams (Arabic-part-like sensitive points) for life themes — "
        "Punya (fortune), Vidya (education), Karma (career), Artha (wealth), Vivaha "
        "(marriage), Puthra (children), Rajya (authority), Laabha (gains), etc. — each "
        "as a sign + house. Use to corroborate a specific life-area question.",
        _EMPTY_PARAMS,
        _sahams,
    ),
    _Tool(
        "get_argala",
        "Argala (planetary intervention) and Virodhargala (obstruction) per bhava: "
        "which houses receive strong supportive intervention vs obstruction from "
        "planets in the 2nd/4th/5th/11th (argala) and 12th/10th/9th/3rd (virodhargala). "
        "Use to judge which life areas are reinforced or blocked.",
        _EMPTY_PARAMS,
        _argala,
    ),
    _Tool(
        "get_vedic_clock",
        "Vedic day-clock now (or a given date): sunrise/sunset, the elapsed ghati/"
        "vighati, the running hora (planetary hour) lord, and the current panchanga "
        "limbs (tithi/nakshatra/yoga). Use for 'what is the vedic time / current hora' "
        "and muhurta-flavoured questions.",
        {"type": "object", "properties": {
            "date": {"type": "string",
                     "description": "Date as YYYY-MM-DD; defaults to today."}},
         "required": []},
        _vedic_clock,
    ),
    _Tool(
        "get_muhurta",
        "Muhurta (electional astrology): auspicious time windows for an activity over "
        "a date range at the birth place. activity ∈ general|marriage|travel|business|"
        "housewarming|education|medical. Returns ranked best windows (date + clock time) "
        "with the nakshatra/tithi/hora reason, avoiding Rahu Kalam/Yamaganda/Gulika. "
        "**Scored against THIS person's chart, not just the almanac**: every day also "
        "carries their Tara Bala (from the janma star), Chandra Bala (Moon from the "
        "natal Moon) and the running Vimsottari Mahadasha/Bhukti lords' gochara, and "
        "every window a lagna-shuddhi verdict (the sign rising at that window counted "
        "from the janma rasi and lagna; 'avoid' = the classical 8th-house bar). Use "
        "for 'when is a good time to <do X>' questions.",
        {"type": "object", "properties": {
            "activity": {"type": "string",
                         "enum": ["general", "marriage", "travel", "business",
                                  "housewarming", "education", "medical"],
                         "description": "The activity to time."},
            "start_date": {"type": "string",
                           "description": "Range start YYYY-MM-DD; defaults to today."},
            "end_date": {"type": "string",
                         "description": "Range end YYYY-MM-DD; defaults to +14 days."}},
         "required": []},
        _muhurta,
    ),
    _Tool(
        "get_retrograde",
        "Retrograde (Vakra) status now (or a given date): which grahas are retrograde "
        "and the next station (direction-change) dates for Mars/Mercury/Jupiter/Venus/"
        "Saturn. Use for 'is Mercury retrograde', 'what's retrograde now' questions.",
        {"type": "object", "properties": {
            "date": {"type": "string",
                     "description": "Date as YYYY-MM-DD; defaults to today."}},
         "required": []},
        _retrograde,
    ),
    _Tool(
        "get_kp",
        "Krishnamurti Paddhati (KP) view: the sign/star(nakshatra)/sub lord of the "
        "Ascendant and every graha, the 12 Placidus cuspal sub-lords, the four-fold "
        "house significators, and the current ruling planets. Use for KP-style "
        "questions ('what does the 7th cuspal sub-lord say', significators, ruling planets).",
        _EMPTY_PARAMS,
        _kp,
    ),
    _Tool(
        "get_jaimini",
        "Jaimini toolkit: the 8 Chara Karakas (with sign/house), the Karakamsa (the "
        "Atmakaraka's Navamsa sign) and Swamsa (D9 Lagna) with their occupants and "
        "Jaimini rasi-drishti aspects, and the argala on the Lagna & 7th. Use for "
        "Jaimini/Karakamsa questions about calling, soul-agenda, and self/partner.",
        _EMPTY_PARAMS,
        _jaimini,
    ),
    _Tool(
        "get_nakshatra_profile",
        "Janma-nakshatra (birth star) profile: the Moon's nakshatra + pada with its "
        "classical attributes (ruling planet, deity, symbol, gana, yoni, nadi, guna, "
        "varna, naming syllable, theme), plus this month's tarabala — the personal "
        "favourable/caution days as the Moon cycles the 27 stars. Use for "
        "personality-by-birth-star questions and 'which days are good for me'.",
        {"type": "object", "properties": {
            "current_date": {"type": "string",
                             "description": "Anchor date YYYY-MM-DD for the 27-day "
                                            "tarabala calendar; defaults to today."}},
         "required": []},
        _nakshatra_profile,
    ),
    _Tool(
        "get_gochara_phala",
        "Classical Moon-referenced gochara-phala with vedha: for each transiting "
        "graha, the house it occupies from the natal Moon, whether that is a "
        "favourable position, and whether a vedha (another graha in the obstruction "
        "house) cancels the good result. The panchang-tradition transit verdict, "
        "complementing the degree-based transit view. Use for 'how are the transits "
        "for me right now' questions.",
        {"type": "object", "properties": {
            "current_date": {"type": "string",
                             "description": "Transit date YYYY-MM-DD; defaults to today."}},
         "required": []},
        _gochara_phala,
    ),
    _Tool(
        "get_nakshatra_gochara",
        "Nakshatra-level gochara: which of the 27 stars each graha is CURRENTLY "
        "TRANSITING, the dated window it holds that star for (entered / leaves, "
        "including retrograde re-entries) and the next stars ahead, joined to this "
        "native's own chart — the tarabala of the transit star counted from their "
        "birth star, the house from Lagna and Moon, the houses the graha owns, "
        "whether it or the star's lord is the running dasha lord, and a computed "
        "supportive/mixed/pressured verdict. Finer than get_transits (signs) and "
        "get_gochara_phala (houses from the Moon). Use for 'what is Saturn doing to "
        "me', 'how long does this last' and any transit question needing DATES. "
        "The `symbolism_not_a_rule` block (star deity, symbol, theme) is imagery "
        "for language only — never derive a prediction from it.",
        {"type": "object", "properties": {
            "current_date": {"type": "string",
                             "description": "Transit date YYYY-MM-DD; defaults to today."},
            "horizon_days": {"type": "integer",
                             "description": "How far ahead the star calendar runs "
                                            "(90-3660, default 1100 \u2248 3 years)."}},
         "required": []},
        _nakshatra_gochara,
    ),
    _Tool(
        "get_journal_entries",
        "The user's astro-journal: their own dated life events (career/relationship/"
        "health/move/… + free notes), each with the Vimsottari maha/bhukti that was "
        "running on that date. Use to ground timing questions in what actually "
        "happened in this person's life, or when asked how a past dasha/bhukti "
        "behaved for them. Optionally filter by category.",
        {"type": "object", "properties": {
            "category": {"type": "string",
                         "description": "Optional filter: career|relationship|family|"
                                        "health|finance|move|education|spiritual|loss|"
                                        "milestone|other."}},
         "required": []},
        _journal_entries,
    ),
    _Tool(
        "get_reading_outcomes",
        "How earlier readings for this person actually turned out, in their own "
        "words: for each judged reading, what it was, when it was written, "
        "whether the person reported it happened / partly happened / did not "
        "happen, what they said about it, and which Vimsottari period was "
        "running when it landed. This is FEEDBACK on past predictions, not "
        "chart data — use it to see which of this chart's significations have "
        "already been confirmed or contradicted before predicting more of the "
        "same, and never to flatter the reading.",
        {"type": "object", "properties": {}, "required": []},
        _reading_outcomes,
    ),
    _Tool(
        "get_sarvatobhadra_chakra",
        "Sarvatobhadra Chakra: the transiting grahas mapped onto the all-directions "
        "star grid, reporting which of the native's sensitive points (birth star, "
        "Moon sign, birth tithi/weekday) each graha OCCUPIES or casts VEDHA "
        "(obstruction) on, with a supportive/stressful tone. Use for 'is today "
        "good/bad for me', muhurta-style day judgement and general auspiciousness.",
        {"type": "object", "properties": {
            "current_date": {"type": "string",
                             "description": "YYYY-MM-DD; defaults to today."}},
         "required": []},
        _sarvatobhadra,
    ),
    _Tool(
        "get_kota_chakra",
        "Kota Chakra (the fort): the 28 nakshatras as four concentric enclosures "
        "counted from the birth star — Baahya (outer wall), Praakaara (rampart), "
        "Durgantara (inner fort), Sthamba (central pillar). Reports which grahas "
        "have reached which enclosure (malefics pressure the fort, benefics defend "
        "it) plus the Kota Swami (defender) and Kota Paala (guard). Use for "
        "PROTECTION, safety and health-anxiety questions — the deeper a malefic "
        "has reached, the more personal the pressure.",
        {"type": "object", "properties": {
            "current_date": {"type": "string",
                             "description": "YYYY-MM-DD; defaults to today."}},
         "required": []},
        _kota_chakra,
    ),
    _Tool(
        "get_kaala_chakra",
        "Kaala Chakra (the wheel of directions): the 28 stars as eight spokes "
        "counted from the Sun's star, where EACH SPOKE IS A COMPASS DIRECTION. "
        "Reports which grahas colour which direction and a verdict per direction "
        "(supportive / best-avoided / mixed / neutral). Use for DIRECTION questions "
        "— which way to travel, which way to face for important work, which "
        "direction to push a matter. Nothing else in this toolset answers that.",
        {"type": "object", "properties": {
            "current_date": {"type": "string",
                             "description": "YYYY-MM-DD; defaults to today."}},
         "required": []},
        _kaala_chakra,
    ),
    _Tool(
        "get_tripataki_chakra",
        "Tripataki Chakra: vedha (mutual obstruction between signs) on the Moon "
        "and the Lagna — a broad overview of the NATURE of what dominates a period, "
        "not specific events. Set basis='annual' (optionally with a `year`) to read "
        "it on the Varshaphal/solar-return chart, which is its classical home; "
        "basis='transit' (default) reads the current moment.",
        {"type": "object", "properties": {
            "basis": {"type": "string", "enum": ["transit", "annual"],
                      "default": "transit",
                      "description": "'annual' = the Varshaphal solar-return chart."},
            "year": {"type": "integer",
                     "description": "Target year when basis='annual'; defaults to now."},
            "current_date": {"type": "string",
                             "description": "YYYY-MM-DD when basis='transit'."}},
         "required": []},
        _tripataki_chakra,
    ),
    _Tool(
        "get_dasha_periods",
        "Maha-period timeline for a NON-Vimsottari dasha system (for Vimsottari use "
        "get_dasha_chain). Pass `dhasa_type` — one of: " + _DASHA_KEYS + ". Graha "
        "systems return planet lords, raasi systems return signs, and "
        "sudharsana_chakra returns a triple (the active rasi on the Lagna, Moon and "
        "Sun wheels at once). Returns the current period plus the timeline. Use when "
        "a question calls for a second opinion on timing, or names a system.",
        {"type": "object", "properties": {
            "dhasa_type": {"type": "string",
                           "description": "Dasha system key, e.g. 'chara', 'yogini', "
                                          "'sudharsana_chakra'."}},
         "required": ["dhasa_type"]},
        _dasha_periods,
    ),
    _Tool(
        "get_applicable_dashas",
        "Which CONDITIONAL nakshatra dashas classically apply to this chart. The "
        "texts gate systems like Shashtihayani (Sun in the Lagna), Chaturaaseeti "
        "Sama (10th lord in the 10th) or Ashtottari behind a precondition; this "
        "tests the chart against those rules and returns the ones that pass, each "
        "with the `dhasa_type` to pass to get_dasha_periods. Call it before "
        "offering a second opinion on timing, so the cross-check uses a system "
        "tradition would actually read for this nativity.",
        _EMPTY_PARAMS,
        _applicable_dashas,
    ),
    _Tool(
        "get_compatibility",
        "Marriage / partnership compatibility between this profile and ANOTHER "
        "saved profile: Ashtakoota (guna milan, 36 points, each koota scored), "
        "Dashakoota (10 poruthams), Mangal dosha on both sides with cancellations, "
        "and each person's 7th house (lord, occupants, karakas, Upapada). Use for "
        "'are we compatible', 'match my chart with X', partnership questions. "
        "Call without partner_profile_id to list the profiles you can pair with.",
        {"type": "object", "properties": {
            "partner_profile_id": {"type": "string",
                                   "description": "The other person's profile_id; "
                                                  "omit to get the list."},
            "this_person": {"type": "string", "enum": ["male", "female"],
                            "description": "Gender of the profile being read — "
                                           "Ashtakoota is directional."}},
         "required": []},
        _compatibility,
    ),
    _Tool(
        "get_bhava_chalit",
        "Bhava Chalit / cuspal houses (Sripati by default; also Placidus, KP, "
        "Equal): each bhava's cusp, and for every graha its whole-sign house next "
        "to the bhava it falls in by cusp, with the planets that SHIFT listed. Use "
        "when a graha sits near a sign edge, the birth time is uncertain by a few "
        "minutes, or a question hinges on whether a planet is 'really' in a house.",
        {"type": "object", "properties": {
            "method": {"type": "string",
                       "enum": ["SRIPATI", "PLACIDUS", "KP", "EQUAL"],
                       "default": "SRIPATI"}},
         "required": []},
        _bhava_chalit,
    ),
    _Tool(
        "get_activation_windows",
        "WHEN a house or natal graha is activated, by Vedic transit rules: "
        "(1) DOUBLE TRANSIT — dated windows when Jupiter and Saturn BOTH occupy "
        "or aspect (graha drishti) a house or its lord, the classical trigger for "
        "that house's events; (2) transit ACTIVATIONS — Jupiter, Saturn, Rahu, "
        "Ketu and Mars occupying or aspecting each natal graha's sign, with "
        "retrograde re-entries; (3) DASHA HANDOVERS — Mahadasha/Antardasha change "
        "dates with what is active on that day. Every window is flagged where it "
        "involves a running dasha lord. Use for 'when will I marry / change job / "
        "buy property', timing a house, or 'what does this transit touch'. Read "
        "the natal promise first (get_reading_context). Pass `from_date` to look "
        "at a past stretch.",
        {"type": "object", "properties": {
            "months": {"type": "integer", "default": 12,
                       "description": "Window length in months (1-60)."},
            "from_date": {"type": "string",
                          "description": "YYYY-MM-DD the window starts; omit for today."}},
         "required": []},
        _activation_windows,
    ),
    _Tool(
        "get_transit_natal_windows",
        "Transit-to-natal window finder: the exact date ranges when a transiting "
        "slow graha (Jupiter, Saturn, Rahu, Ketu or Mars) CONJOINS (occupies the "
        "sign of) or ASPECTS by Vedic graha drishti a chosen natal point — a natal "
        "planet, the Lagna, or a house lord ('lord_of_7') — including retrograde "
        "re-entries. Use for 'when does Saturn hit my Moon', 'when does Jupiter "
        "aspect my 7th lord', 'when is Rahu over my Lagna'. Both filters are "
        "optional; omit both for every touch in the window.",
        {"type": "object", "properties": {
            "transit_planet": {"type": "string",
                               "enum": ["Jupiter", "Saturn", "Rahu", "Ketu", "Mars"]},
            "natal_point": {"type": "string",
                            "description": "A graha ('Venus'), 'Lagna', or a house "
                                           "lord as 'lord_of_N' (N = 1-12)."},
            "months": {"type": "integer", "default": 24,
                       "description": "Window length in months (1-60)."},
            "from_date": {"type": "string",
                          "description": "YYYY-MM-DD the window starts; omit for today."}},
         "required": []},
        _transit_natal_windows,
    ),
    _Tool(
        "get_dasha_sandhi",
        "Dasha sandhi radar: every Vimsottari handover (junction between two "
        "periods) in a window — Mahadasha, Antardasha and Pratyantardasha changes — "
        "each with the outgoing and incoming lord, the houses each rules and "
        "occupies, and the double transits and slow-planet activations live on that "
        "exact date. Use for 'when does my period change and what shifts', 'what "
        "happens at the end of my Rahu dasha', or to time a transition.",
        {"type": "object", "properties": {
            "months": {"type": "integer", "default": 24,
                       "description": "Window length in months (1-60)."},
            "depth": {"type": "integer", "enum": [1, 2, 3], "default": 3,
                      "description": "1 = Mahadasha only, 2 = + Antardasha, "
                                     "3 = + Pratyantardasha."},
            "from_date": {"type": "string",
                          "description": "YYYY-MM-DD the window starts; omit for today."}},
         "required": []},
        _dasha_sandhi,
    ),
    _Tool(
        "get_journal_patterns",
        "Patterns in the user's OWN logged life: groups their Astro-journal events "
        "by the Vimsottari Maha/Antar lords running on each date and the houses "
        "Jupiter (from the Lagna) and Saturn (from the Moon) were transiting, plus "
        "how their past readings landed grouped by the dasha then running. Use for "
        "'which periods brought my career moves', 'does Saturn in my 10th show "
        "up', or to check which chart mechanics have actually shown in their life. "
        "It is testimony, not statistics — say so.",
        _EMPTY_PARAMS,
        _journal_patterns,
    ),
    _Tool(
        "search_classical_texts",
        "Search the local corpus of classical Jyotish texts (BPHS, Saravali, "
        "Phaladeepika, …) for passages relevant to a topic, so you can GROUND and "
        "CITE a point in the shastra (e.g. quote the source + reference) instead of "
        "asserting on your own authority. Pass a `query` describing the principle "
        "(e.g. 'results of exalted Jupiter in the 5th', 'Sade Sati effects'). If it "
        "returns available=false, no corpus is indexed — answer without citations.",
        {"type": "object", "properties": {
            "query": {"type": "string",
                      "description": "Topic/principle to look up in the classics."}},
         "required": ["query"]},
        _classical_texts,
    ),
]}


# --------------------------------------------------------------------------- #
# Public API
# --------------------------------------------------------------------------- #
# Map each toggleable context section to the tool that fetches it on demand.
# Used by the tri-state (seed / tool / off) control in "Smart lookup" mode: a
# section set to "tool" exposes its tool; "seed" or "off" do not (seeded data is
# already in the prompt, off means excluded entirely).
SECTION_TOOL: Dict[str, str] = {
    "dasha_tree": "get_dasha_chain",
    "yogas": "get_yogas",
    "doshas": "get_doshas",
    "transits": "get_transits",
    "ashtakavarga": "get_ashtakavarga",
    "shadbala": "get_shadbala",
    "aspects": "get_aspects",
    "arudhas": "get_arudha_padas",
    "conditions": "get_planet_conditions",
    "avasthas": "get_avasthas",
    "friendships": "get_friendships",
    "nakshatra": "get_nakshatra_profile",
    "gochara_phala": "get_gochara_phala",
    "nakshatra_gochara": "get_nakshatra_gochara",
    "sarvatobhadra": "get_sarvatobhadra_chakra",
    "kota": "get_kota_chakra",
    "kaala": "get_kaala_chakra",
    "tripataki": "get_tripataki_chakra",
    # Seeded by default (chart_context renders only the rule-bearing subset), but
    # section-toggled so the tool can still fetch the FULL table — every special
    # lagna, all eleven upagrahas, V1..V12 and the sphutas — on demand.
    "special_points": "get_special_points",
}

# Tools with no section toggle — always available in tool mode so the model can
# fetch the natal base, drill dashas, pull a varga, or read the panchanga.
ALWAYS_TOOLS: List[str] = [
    "get_natal_chart", "get_chart_details", "get_dasha_children",
    "get_divisional_chart", "get_panchanga", "get_varshaphal",
    "get_fortnightly_digest", "get_monthly_digest", "get_tithi_pravesha",
    "get_raja_yogas", "get_nadi", "get_longevity", "get_pancha_pakshi",
    "get_sphuta", "get_sahams", "get_argala",
    "get_vedic_clock", "get_retrograde", "get_muhurta", "get_now_chart",
    "get_kp", "get_jaimini", "get_life_timeline", "get_strength",
    "get_dasha_periods", "get_applicable_dashas",
    "get_sarvatobhadra_chakra", "get_kota_chakra",
    "get_kaala_chakra", "get_tripataki_chakra",
    "get_saturn_transits", "get_upcoming_events", "get_reading_context",
    "get_activation_windows", "get_bhava_chalit", "get_compatibility",
    "get_transit_natal_windows", "get_dasha_sandhi",
    # get_nakshatra_profile / get_gochara_phala are section-toggled (SECTION_TOOL),
    # not always-on, so their Ask context chips can turn them off.
    "get_journal_entries", "get_reading_outcomes", "get_journal_patterns",
    "search_classical_texts",
]


def tool_names_for_sections(sections: Optional[Dict[str, Any]]) -> Optional[List[str]]:
    """Resolve which tools to expose in Smart-lookup mode from the tri-state
    `sections` map (values "seed" | "tool" | "off", or legacy bools).

    Returns None when `sections` is None (legacy/unspecified → expose every tool,
    the original behaviour). Otherwise: the always-on tools, plus the tool for any
    section explicitly set to "tool" (a section unspecified in the map also gets
    its tool, so the model is never blind to data the user didn't pin)."""
    if sections is None:
        return None
    names = list(ALWAYS_TOOLS)
    for sec, tool in SECTION_TOOL.items():
        v = sections.get(sec, "tool")
        if v is True:
            state = "seed"
        elif v is False:
            state = "off"
        else:
            state = v if v in ("seed", "tool", "off") else "tool"
        if state == "tool" and tool not in names:
            names.append(tool)
    return names


def tool_specs(names: Optional[List[str]] = None) -> List[Dict[str, Any]]:
    """Provider-neutral specs. `names` optionally restricts/orders the set (e.g.
    to expose only the sections not already seeded into the prompt)."""
    selected = names if names is not None else list(TOOLS)
    return [{
        "name": TOOLS[n].name,
        "description": TOOLS[n].description,
        "parameters": TOOLS[n].parameters,
    } for n in selected if n in TOOLS]


# Friendly display metadata for the human-facing "AI capabilities" page. The
# model never sees `label`/`category`; they only shape how the catalog reads to
# a person. Tools are listed here in the order they should appear.
_DISPLAY: Dict[str, Dict[str, str]] = {
    "get_reading_context":  {"label": "Reading foundation (chart + topic houses + dasha + transits)", "category": "Core chart"},
    "get_natal_chart":      {"label": "Natal chart",            "category": "Core chart"},
    "get_chart_details":    {"label": "House-by-house detail",  "category": "Core chart"},
    "get_aspects":          {"label": "Graha drishti (aspects)", "category": "Core chart"},
    "get_arudha_padas":     {"label": "Arudha padas (AL/UL)",    "category": "Core chart"},
    "get_planet_conditions": {"label": "Planet conditions (combustion, vargottama…)", "category": "Core chart"},
    "get_avasthas":         {"label": "Avasthas (planetary states)", "category": "Core chart"},
    "get_friendships":      {"label": "Planetary friendships & house lords", "category": "Core chart"},
    "get_nakshatra_profile": {"label": "Nakshatra (birth star) profile + tarabala", "category": "Core chart"},
    "get_divisional_chart": {"label": "Divisional (varga) charts", "category": "Core chart"},
    "get_bhava_chalit":     {"label": "Bhava Chalit (cuspal houses, shifted planets)", "category": "Core chart"},
    "get_life_timeline":    {"label": "Life timeline (dasha + transits)", "category": "Timing"},
    "get_upcoming_events":  {"label": "What's coming (forward calendar)", "category": "Timing"},
    "get_activation_windows": {"label": "Activation windows (double transit + dasha handovers)", "category": "Timing"},
    "get_transit_natal_windows": {"label": "Transit-to-natal windows (conjunction & aspect dates)", "category": "Timing"},
    "get_dasha_sandhi":     {"label": "Dasha sandhi (period handovers to Pratyantardasha)", "category": "Timing"},
    "get_saturn_transits":  {"label": "Sade Sati & Saturn transits", "category": "Timing"},
    "get_dasha_chain":      {"label": "Running dasha periods",  "category": "Timing"},
    "get_dasha_children":   {"label": "Dasha sub-periods",      "category": "Timing"},
    "get_transits":         {"label": "Current transits (Gochara)", "category": "Timing"},
    "get_now_chart":        {"label": "Chart of the moment (the sky right now)", "category": "Timing"},
    "get_gochara_phala":    {"label": "Gochara-phala with vedha (Moon-referenced)", "category": "Timing"},
    "get_nakshatra_gochara": {"label": "Nakshatra gochara (transit stars, dated windows)", "category": "Timing"},
    "get_panchanga":        {"label": "Panchanga almanac",      "category": "Timing"},
    "get_varshaphal":       {"label": "Varshaphal (annual chart)", "category": "Timing"},
    "get_fortnightly_digest": {"label": "Fortnightly digest (Paksha Pravesha)", "category": "Timing"},
    "get_monthly_digest":   {"label": "Monthly digest (Maasa Pravesha / lunar month)", "category": "Timing"},
    "get_tithi_pravesha":   {"label": "Tithi Pravesha (annual lunar return)", "category": "Timing"},
    "get_pancha_pakshi":    {"label": "Pancha Pakshi timing",  "category": "Timing"},
    "get_vedic_clock":      {"label": "Vedic clock (ghati/hora)", "category": "Timing"},
    "get_retrograde":       {"label": "Retrograde (Vakra) status", "category": "Timing"},
    "get_muhurta":          {"label": "Muhurta (auspicious times)", "category": "Timing"},
    "get_yogas":            {"label": "Yogas",                  "category": "Strengths & afflictions"},
    "get_raja_yogas":       {"label": "Raja Yogas",             "category": "Strengths & afflictions"},
    "get_doshas":           {"label": "Doshas",                 "category": "Strengths & afflictions"},
    "get_ashtakavarga":     {"label": "Ashtakavarga",          "category": "Strengths & afflictions"},
    "get_shadbala":         {"label": "Shadbala strength",      "category": "Strengths & afflictions"},
    "get_strength":         {"label": "Strength (Shadbala + Bhava + Vimsopaka)", "category": "Strengths & afflictions"},
    "get_longevity":        {"label": "Ayu (longevity)",        "category": "Strengths & afflictions"},
    "get_nadi":             {"label": "Nadi karaka reading (significators + timing)", "category": "Systems"},
    "get_sphuta":           {"label": "Sphutas (sensitive points)", "category": "Sensitive points"},
    "get_special_points":   {"label": "Special lagnas & upagrahas (Hora/Ghati/Varnada, Gulika…)",
                             "category": "Sensitive points"},
    "get_sahams":           {"label": "Sahams (36 points)",     "category": "Sensitive points"},
    "get_argala":           {"label": "Argala (intervention)",  "category": "Sensitive points"},
    "get_dasha_periods":    {"label": "Other dasha systems (Chara, Yogini, Sudarshana Chakra…)", "category": "Timing"},
    "get_applicable_dashas": {"label": "Which conditional dashas apply to this chart", "category": "Timing"},
    "get_sarvatobhadra_chakra": {"label": "Sarvatobhadra Chakra (transits + vedha)", "category": "Chakras"},
    "get_kota_chakra":      {"label": "Kota Chakra (the fort — protection)", "category": "Chakras"},
    "get_kaala_chakra":     {"label": "Kaala Chakra (wheel of directions)", "category": "Chakras"},
    "get_tripataki_chakra": {"label": "Tripataki Chakra (vedha on Moon + Lagna)", "category": "Chakras"},
    "get_kp":               {"label": "KP sub-lords & significators", "category": "Systems"},
    "get_jaimini":          {"label": "Jaimini (Karakamsa)",     "category": "Systems"},
    "get_journal_entries":  {"label": "Astro-journal (your logged life events)", "category": "Your data"},
    "get_reading_outcomes": {"label": "Did this land? (how past readings turned out)", "category": "Your data"},
    "get_journal_patterns": {"label": "Journal patterns (your events by dasha + transit)", "category": "Your data"},
    "get_compatibility":    {"label": "Compatibility with another profile (Ashtakoota, Dashakoota, Mangal, 7th house)", "category": "Systems"},
    "search_classical_texts": {"label": "Classical texts (cited shlokas)", "category": "Sources"},
}


def tool_catalog() -> List[Dict[str, Any]]:
    """Human-facing catalog of every tool the model may call, each with a
    friendly label, a category for grouping, the model-facing description, and
    its raw JSON-schema parameters. Backs the read-only /api/ai/tools endpoint.
    Ordered by `_DISPLAY`, with any tool missing from it appended at the end."""
    ordered = list(_DISPLAY) + [n for n in TOOLS if n not in _DISPLAY]
    out: List[Dict[str, Any]] = []
    for n in ordered:
        t = TOOLS.get(n)
        if t is None:
            continue
        meta = _DISPLAY.get(n, {})
        out.append({
            "name": t.name,
            "label": meta.get("label", n.replace("get_", "").replace("_", " ").title()),
            "category": meta.get("category", "Other"),
            "description": t.description,
            "parameters": t.parameters,
        })
    return out


def dispatch(name: str, model_args: Optional[Dict[str, Any]],
             birth_details: Dict[str, Any],
             ayanamsa: str = DEFAULT_AYANAMSA,
             current_tz: Optional[float] = None,
             viewer: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    """Execute one tool call. Raises ToolError for an unknown name; other handler
    failures are returned as `{"error": ...}` so the loop can feed them back to
    the model rather than crashing.

    Where the reader is, is injected into every handler's kwargs rather than
    declared per tool: the handlers that care name the arguments, the rest absorb
    them in `**_`. It deliberately overrides anything the model supplied — where
    the user is standing is a fact of the request, not something for the model to
    infer (and not something it can know).

    `current_tz` is the offset alone (see `deps.viewer_tz`) — enough to date
    "today". `viewer` is the full place from `deps.viewer_place` — needed by
    anything sunrise-based, which divides the day between *their* sunrise and
    sunset. When both are given, `viewer`'s offset wins, since it came with the
    coordinates it belongs to.
    """
    tool = TOOLS.get(name)
    if tool is None:
        raise ToolError(f"Unknown tool '{name}'. Available: {', '.join(TOOLS)}.")
    kwargs = {k: v for k, v in (model_args or {}).items()}
    if current_tz is not None:
        kwargs["current_tz"] = current_tz
    if viewer:
        kwargs["current_place"] = viewer.get("place")
        kwargs["current_lat"] = viewer.get("latitude")
        kwargs["current_lon"] = viewer.get("longitude")
        if viewer.get("timezone") is not None:
            kwargs["current_tz"] = viewer["timezone"]
    try:
        # Every result is sanitized on the way out, not per handler: a sign index
        # (`rasi`, or a bare integer `sign` beside its own name) reads as a house
        # number to the model and outranks the truth (§63). Doing it here makes
        # the safe shape the default for tools that don't exist yet.
        return sanitize(tool.handler(birth_details, ayanamsa, **kwargs))
    except ToolError:
        raise
    except TypeError as e:
        # Almost always an unexpected/missing model-supplied argument.
        raise ToolError(f"Invalid arguments for '{name}': {e}")
    except Exception as e:
        return {"error": f"{name} failed: {e}"}
