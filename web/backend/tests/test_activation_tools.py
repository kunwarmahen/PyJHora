"""§93 — two-chart, cuspal, activation and journal-pattern tools.

Pins, by class rather than instance:
  * every double-transit window really has Jupiter AND Saturn influencing the
    house or its lord at its midpoint (recomputed independently from the
    ephemeris, via the engine's own drishti table);
  * every dasha handover falls on a real Vimsottari boundary;
  * get_bhava_chalit's whole-sign house agrees with the natal chart for every
    graha (the bhava payload's `lagna.sign_name` is bhava 1's sign, which a cusp
    can put a sign behind the ascendant — that bug shipped in the first draft);
  * compatibility needs a partner and a direction, never leaks birth data, and
    scores the same pair the same whichever profile is read;
  * the profile directory honours an API token's scope.
"""
import asyncio
import json
from datetime import date

import pytest

import tools as tool_registry
from astrology import AstrologyCompute, RASI_LORDS, ZODIAC_NAMES
from tests.conftest import CHART1, CHART2

FROM = "2026-12-04"


def _with_partner(me, partner, pid="p2"):
    bd = dict(me)
    bd["_profiles"] = [{"id": pid, "profile_name": "P-two",
                        "birth_details": dict(partner)}]
    return bd


@pytest.fixture(scope="module")
def windows():
    r = AstrologyCompute.get_activation_windows(
        CHART1["dob"], CHART1["tob"], CHART1["place"], lat=CHART1["latitude"],
        lon=CHART1["longitude"], tz=CHART1["timezone"], months=24, from_date=FROM)
    assert r["status"] == "success", r
    return r


def _signs_on(iso):
    from astrology.engine import charts, drik, swe
    y, m, d = map(int, iso.split("-"))
    place = drik.Place(CHART1["place"], CHART1["latitude"], CHART1["longitude"], 5.5)
    c = charts.rasi_chart(swe.julday(y, m, d, 12.0), place)
    return {p: s for p, (s, _deg) in c[1:]}


def _mid(a, b):
    da, db = date.fromisoformat(a), date.fromisoformat(b)
    return (da + (db - da) / 2).isoformat()


def test_double_transit_windows_hold_at_their_midpoint(windows):
    assert windows["double_transit"], "two years with no double transit at all"
    lagna = ZODIAC_NAMES.index(windows["lagna_sign"])
    nat = AstrologyCompute.calculate_birth_chart(
        dob=CHART1["dob"], tob=CHART1["tob"], place=CHART1["place"],
        lat=CHART1["latitude"], lon=CHART1["longitude"], tz=CHART1["timezone"])
    for d in windows["double_transit"]:
        assert d["start"] <= d["end"]
        assert d["jupiter"] and d["saturn"], d
        hs = (lagna + d["house_from_lagna"] - 1) % 12
        assert RASI_LORDS[hs] == d["house_lord"]
        targets = {hs}
        lord_planet = nat["planets"].get(d["house_lord"])
        if lord_planet:
            targets.add(ZODIAC_NAMES.index(lord_planet["sign_name"]))
        sky = _signs_on(_mid(d["start"], d["end"]))
        for p in (4, 6):
            inf = AstrologyCompute._influenced_signs(p, sky[p])
            assert targets & set(inf), (d, p, sky[p])


def test_handovers_are_real_vimsottari_boundaries(windows):
    mahas, antars = AstrologyCompute._vimsottari_periods(
        CHART1["dob"], CHART1["tob"], CHART1["place"], CHART1["latitude"],
        CHART1["longitude"], CHART1["timezone"], "TRUE_CITRA")
    starts = {r["start"] for r in mahas + antars}
    assert windows["dasha_handovers"], "24 months and no Antardasha change?"
    for h in windows["dasha_handovers"]:
        assert h["date"] in starts
        assert FROM <= h["date"] <= windows["window"]["to"]


def test_activations_name_real_drishti_and_link_running_lords(windows):
    acts = windows["activations"]
    assert acts
    allowed = {"occupies", "return", "3rd aspect", "4th aspect", "5th aspect",
               "7th aspect", "8th aspect", "9th aspect", "10th aspect"}
    assert {a["how"] for a in acts} <= allowed
    assert any(a["dasha_links"] for a in acts)
    # Ranked: every dasha-linked row precedes every unlinked one.
    flags = [bool(a["dasha_links"]) for a in acts]
    assert flags == sorted(flags, reverse=True)


def test_activation_tool_accepts_a_past_window():
    r = tool_registry.dispatch("get_activation_windows",
                               {"from_date": "2020-01-01", "months": 12},
                               dict(CHART1), current_tz=5.5)
    assert "error" not in r, r
    assert r["window"]["from"] == "2020-01-01"
    with pytest.raises(tool_registry.ToolError):
        tool_registry.dispatch("get_activation_windows", {"from_date": "Jan 2020"},
                               dict(CHART1), current_tz=5.5)


@pytest.mark.parametrize("method", ["SRIPATI", "PLACIDUS", "KP", "EQUAL"])
def test_bhava_chalit_whole_sign_house_matches_the_natal_chart(method):
    r = tool_registry.dispatch("get_bhava_chalit", {"method": method}, dict(CHART1))
    assert "error" not in r, r
    natal = tool_registry.dispatch("get_natal_chart", {}, dict(CHART1))
    natal_house = {n: p["house"] for n, p in natal["planetary_positions"].items()}
    assert r["lagna"]["sign_name"] == natal["lagna"]["sign_name"]
    assert len(r["planets"]) == 9
    for p in r["planets"]:
        assert p["house_whole_sign"] == natal_house[p["planet"]], (method, p)
        assert p["shifted"] == (p["house_whole_sign"] != p["bhava_by_cusp"])


def test_compatibility_asks_for_partner_then_direction():
    r = tool_registry.dispatch("get_compatibility", {}, _with_partner(CHART1, CHART2))
    assert r["needs"] == "partner_profile_id"
    assert r["available_profiles"] == [{"profile_id": "p2",
                                        "profile_name": "P-two"}]
    r = tool_registry.dispatch("get_compatibility", {"partner_profile_id": "p2"},
                               _with_partner(CHART1, CHART2))
    assert r["needs"] == "this_person"
    # The chart being read is never offered as its own partner.
    r = tool_registry.dispatch("get_compatibility", {}, _with_partner(CHART1, CHART1))
    assert r["available_profiles"] == []


def test_compatibility_is_the_same_pair_from_either_side():
    a = tool_registry.dispatch("get_compatibility",
                               {"partner_profile_id": "p2", "this_person": "male"},
                               _with_partner(CHART1, CHART2))
    b = tool_registry.dispatch("get_compatibility",
                               {"partner_profile_id": "p2", "this_person": "female"},
                               _with_partner(CHART2, CHART1))
    assert "error" not in a, a
    assert a["ashtakoota"]["total"] == b["ashtakoota"]["total"]
    assert len(a["ashtakoota"]["kootas"]) == 8
    assert a["moon_star"]["this_profile"] == b["moon_star"]["partner"]
    assert a["seventh_house"]["this_profile"] and a["seventh_house"]["partner"]
    assert a["mangal_dosha"]["this_profile"] is not None
    blob = json.dumps(a)
    for secret in (CHART2["dob"], CHART2["tob"], CHART2["place"], CHART2["name"]):
        assert secret not in blob


def test_journal_patterns_group_every_entry():
    bd = dict(CHART1)
    bd["_journal"] = [{"date": "2010-05-01", "category": "career", "title": "a"},
                      {"date": "2012-08-20", "category": "career", "title": "b"},
                      {"date": "2018-02-11", "category": "family", "title": "c"}]
    bd["_outcomes"] = [{"running_then": "Venus/Sun", "user_reported": "it landed"}]
    r = tool_registry.dispatch("get_journal_patterns", {}, bd)
    j = r["journal"]
    assert j["entries_used"] == 3
    for key in ("by_mahadasha", "by_saturn_house_from_moon", "by_jupiter_house_from_lagna"):
        assert sum(g["count"] for g in j[key]) == 3, key
    assert "Too few" in j["note"]
    assert r["reading_outcomes_by_dasha"] == [
        {"dasha_period": "Venus/Sun", "verdicts": {"it landed": 1}}]
    empty = tool_registry.dispatch("get_journal_patterns", {}, dict(CHART1))
    assert empty["journal"]["entries_used"] == 0 and "note" in empty


class _Cursor:
    def __init__(self, docs):
        self.docs = docs

    def sort(self, *_a):
        return self

    async def to_list(self, _n):
        return self.docs


class _DB:
    def __init__(self, docs):
        self.docs = docs

    def __getitem__(self, _name):
        return self

    def find(self, _q):
        return _Cursor(self.docs)


def test_profile_directory_honours_token_scope(monkeypatch):
    import database
    import deps
    from bson import ObjectId
    a, b = ObjectId(), ObjectId()
    docs = [{"_id": a, "profile_name": "A", "birth_details": dict(CHART1)},
            {"_id": b, "profile_name": "B", "birth_details": dict(CHART2)},
            {"_id": ObjectId(), "profile_name": "no time",
             "birth_details": {"dob": "2000-01-01"}}]
    monkeypatch.setattr(database, "database", _DB(docs))
    bd = {}
    asyncio.run(deps.attach_profile_directory("u", bd, None))
    assert [p["profile_name"] for p in bd["_profiles"]] == ["A", "B"]
    asyncio.run(deps.attach_profile_directory("u", bd, [str(b)]))
    assert [p["profile_name"] for p in bd["_profiles"]] == ["B"]


def test_new_tools_are_reachable():
    for n in ("get_compatibility", "get_bhava_chalit", "get_activation_windows",
              "get_journal_patterns", "get_transit_natal_windows", "get_dasha_sandhi"):
        assert n in tool_registry.TOOLS
        assert n in tool_registry.ALWAYS_TOOLS
        assert n in tool_registry._DISPLAY


# ── §93b: the focused lenses hosted clients look for by name ──────────────────
def test_transit_natal_windows_filters_and_resolves_house_lords():
    lord7 = tool_registry.dispatch(
        "get_transit_natal_windows", {"natal_point": "lord_of_7", "months": 36},
        dict(CHART1), current_tz=5.5)
    # Taurus Lagna → 7th is Scorpio → Mars; both spellings resolve the same.
    assert lord7["natal_point"] == "Mars" and lord7["natal_point_asked"] == "lord of house 7"
    same = tool_registry.dispatch(
        "get_transit_natal_windows", {"natal_point": "7th lord", "months": 36},
        dict(CHART1), current_tz=5.5)
    assert same["windows"] == lord7["windows"]
    assert lord7["windows"] and all(w["natal"] == "Mars" for w in lord7["windows"])

    sat = tool_registry.dispatch(
        "get_transit_natal_windows", {"transit_planet": "Saturn", "natal_point": "Lagna",
                                      "months": 36}, dict(CHART1), current_tz=5.5)
    assert sat["windows"], sat
    assert all(w["transit"] == "Saturn" and w["natal"] == "Lagna" for w in sat["windows"])
    starts = [w["start"] for w in sat["windows"]]
    assert starts == sorted(starts)


def test_transit_natal_windows_reject_bad_input_and_explain_empty():
    for bad in ({"transit_planet": "Sun"}, {"natal_point": "lord_of_13"},
                {"natal_point": "Pluto"}):
        with pytest.raises(tool_registry.ToolError):
            tool_registry.dispatch("get_transit_natal_windows", bad, dict(CHART1),
                                   current_tz=5.5)
    # Saturn neither enters nor aspects Leo (natal Moon) before 2031.
    r = tool_registry.dispatch(
        "get_transit_natal_windows",
        {"transit_planet": "Saturn", "natal_point": "Moon", "from_date": "2026-12-05",
         "months": 48}, dict(CHART1), current_tz=5.5)
    assert r["count"] == 0 and "empty_because" in r


def test_dasha_sandhi_dates_are_real_boundaries_at_every_depth():
    r = tool_registry.dispatch("get_dasha_sandhi",
                               {"from_date": "2026-12-05", "months": 60, "depth": 3},
                               dict(CHART1), current_tz=5.5)
    assert "error" not in r, r
    levels = {s["level"] for s in r["sandhis"]}
    assert {"Antardasha", "Pratyantardasha"} <= levels
    for s in r["sandhis"]:
        assert s["from"]["lord"] != s["to"]["lord"] or s["level"] != "Mahadasha"
        parent = s["running_above"]
        kids = AstrologyCompute.get_dasha_children(
            CHART1["dob"], CHART1["tob"], CHART1["place"], parent,
            lat=CHART1["latitude"], lon=CHART1["longitude"],
            tz=CHART1["timezone"])["children"] if parent else None
        if kids:
            assert s["date"] in {k["start_date"] for k in kids}, s
    # depth=1 keeps only Mahadasha changes.
    top = tool_registry.dispatch("get_dasha_sandhi", {"months": 60, "depth": 1},
                                 dict(CHART1), current_tz=5.5)
    assert all(s["level"] == "Mahadasha" for s in top["sandhis"])
