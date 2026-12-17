from packages.data.catalog import ALL_COUNTRIES, catalog
from packages.data.coverage import well_covered


def rows(country, years, missing=()):
    return [{"country": country, "period": str(y), "value": None if y in missing else 1.0} for y in years]


def test_window_starts_when_every_indicator_has_begun_and_skips_the_newest_year():
    bundles = {
        "gdp_growth": rows("AAA", range(1960, 2026)) + rows("BBB", range(1960, 2026)),
        "unemployment": rows("AAA", range(1991, 2026)) + rows("BBB", range(1991, 2026), missing=range(1991, 2001)),
    }
    result = well_covered(bundles, ["AAA", "BBB", "CCC"])
    assert (result["start"], result["end"]) == (1991, 2024)
    # BBB: 34 + 24 of 68 indicator-years = 85%, under the 90% bar; CCC has no data at all.
    assert result["countries"] == ["AAA"]


def test_flagged_placeholder_counts_as_missing():
    # Venezuela's exports are zero placeholders for 1991-2011, so they cannot make it well covered.
    bundles = {
        "gdp_growth": rows("VEN", range(1991, 2026)),
        # Another country's exports start in 1991, so the window does too.
        "exports_pct_gdp": rows("AAA", range(1991, 2026)) + [
            {"country": "VEN", "period": str(y), "value": 0.0 if y <= 2011 else 20.0} for y in range(1991, 2026)
        ],
    }
    assert well_covered(bundles, ["VEN"])["countries"] == []


def test_catalog_publishes_the_preset_from_the_snapshot_manifest():
    preset = catalog()["well_covered"]
    assert preset["start"] == 1991 and preset["threshold"] == 0.9
    assert 100 < len(preset["countries"]) < len(ALL_COUNTRIES)
    assert set(preset["countries"]) <= set(ALL_COUNTRIES)
    assert {"FRA", "USA", "PSE"} <= set(preset["countries"]) and "GIB" not in preset["countries"]
