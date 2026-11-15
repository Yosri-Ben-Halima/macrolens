import json
from pathlib import Path

import pytest

from packages.data.estimates import (
    EstimateInconsistentError,
    check_consistency,
    estimates_for_periods,
    parse_fred_csv,
    parse_imf_datamapper,
)

FIXTURES = Path(__file__).parents[1] / "fixtures"
IMF = json.loads((FIXTURES / "imf_datamapper_pcpipch.json").read_text())
FRED = (FIXTURES / "fred_b020re1a156nbea.csv").read_text()

# World Bank values recorded on 2026-11-15 for the same series.
WB_USA_CPI = {
    "2019": 1.812,
    "2020": 1.234,
    "2021": 4.698,
    "2022": 8.003,
    "2023": 4.116,
    "2024": 2.95,
    "2025": None,
}
WB_USA_EXPORTS = {
    "2019": 11.789,
    "2020": 10.123,
    "2021": 10.827,
    "2022": 11.654,
    "2023": 11.051,
    "2024": 10.975,
}


def test_parse_imf_selects_country_from_multi_country_payload():
    values = parse_imf_datamapper(IMF, "PCPIPCH", "USA")
    assert values["2025"] == 2.7
    assert values["2026"] == 3.6
    assert parse_imf_datamapper(IMF, "PCPIPCH", "FRA")["2025"] == 0.9


def test_parse_imf_unknown_country_raises():
    with pytest.raises(KeyError):
        parse_imf_datamapper(IMF, "PCPIPCH", "ITA")


def test_parse_fred_annual_csv():
    values = parse_fred_csv(FRED, "B020RE1A156NBEA")
    assert values["2025"] == 10.8
    assert values["2015"] == 12.4


def test_parse_fred_skips_missing_dot_and_rejects_wrong_series():
    text = "observation_date,X\n2024-01-01,.\n2025-01-01,1.5\n"
    assert parse_fred_csv(text, "X") == {"2025": 1.5}
    with pytest.raises(ValueError, match="column"):
        parse_fred_csv(text, "Y")


def test_imf_cpi_matches_world_bank_within_rounding():
    diff = check_consistency(WB_USA_CPI, parse_imf_datamapper(IMF, "PCPIPCH", "USA"), tolerance=0.1)
    assert diff <= 0.07


def test_bea_exports_match_world_bank_within_rounding():
    diff = check_consistency(WB_USA_EXPORTS, parse_fred_csv(FRED, "B020RE1A156NBEA"), tolerance=0.1)
    assert diff <= 0.05


def test_inconsistent_source_is_rejected():
    shifted = {year: value + 1.0 for year, value in parse_fred_csv(FRED, "B020RE1A156NBEA").items()}
    with pytest.raises(EstimateInconsistentError, match="differs"):
        check_consistency(WB_USA_EXPORTS, shifted, tolerance=0.1)


def test_consistency_can_be_limited_to_the_panel_window():
    primary = {"1984": 4.3, **WB_USA_CPI}
    secondary = {"1984": 5.0, **parse_imf_datamapper(IMF, "PCPIPCH", "USA")}
    with pytest.raises(EstimateInconsistentError):
        check_consistency(primary, secondary, tolerance=0.1)
    window = [str(y) for y in range(1991, 2026)]
    assert check_consistency(primary, secondary, tolerance=0.1, periods=window) <= 0.07


def test_too_little_overlap_is_rejected():
    with pytest.raises(EstimateInconsistentError, match="overlap"):
        check_consistency({"2024": 1.0}, {"2024": 1.0, "2025": 2.0}, tolerance=0.1)


def test_estimates_only_cover_requested_missing_periods():
    imf = parse_imf_datamapper(IMF, "PCPIPCH", "USA")
    result = estimates_for_periods(
        imf,
        ["2025"],
        provider="imf_weo",
        code="PCPIPCH",
        url="https://www.imf.org/external/datamapper/api/v1/PCPIPCH/USA",
    )
    assert list(result) == ["2025"]  # 2026 projection is not used
    assert result["2025"].value == 2.7
    assert result["2025"].provider == "imf_weo"
