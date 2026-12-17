"""Countries whose annual World Bank panel is nearly complete: the Data Foundry "Well covered" preset."""

from collections import Counter

from packages.data.quality import annotate, is_usable

THRESHOLD = 0.9


def well_covered(bundles, countries, threshold=THRESHOLD):
    """Countries with at least ``threshold`` of their indicator-years observed.

    ``bundles`` maps each annual indicator id to its observations. The window starts in the first year every
    indicator has begun (1991, when unemployment starts) and ends the year before the newest one, which is
    still filling in. Flagged values count as missing, as they do in calculations.
    """
    observed = {
        indicator: [r for r in annotate(rows, indicator) if r["value"] is not None and is_usable(r)]
        for indicator, rows in bundles.items()
    }
    start = max(min(int(r["period"]) for r in rows) for rows in observed.values())
    end = max(int(r["period"]) for rows in observed.values() for r in rows) - 1
    filled = Counter(
        r["country"] for rows in observed.values() for r in rows if start <= int(r["period"]) <= end
    )
    cells = (end - start + 1) * len(bundles)
    return {
        "start": start,
        "end": end,
        "threshold": threshold,
        "countries": [code for code in countries if filled[code] >= threshold * cells],
    }
