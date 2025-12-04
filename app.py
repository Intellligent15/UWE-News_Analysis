from __future__ import annotations

import os
from dataclasses import dataclass
from typing import List, Dict, Any, Optional

from flask import Flask, render_template, request, redirect, url_for, flash

from uwe_news.geo_lookup import FipsCityLookup
from uwe_news.pipeline import run_for_city, run_for_fips, PipelineResult

# ----------------- Config ----------------- #

CSV_PATH = "cleaned.csv"
KEYWORDS_CONFIG_PATH = "config/keywords.yml"
DEFAULT_YEARS = 1            # conceptual years for builder
DEFAULT_MAX_DAYS_BACK = 28  # clamp to last 12 months
DEFAULT_MAX_CITIES_IN_QUERY = 10

NEWSAPI_KEY_ENV = "NEWSAPI_KEY"

app = Flask(__name__)
app.secret_key = os.getenv("FLASK_SECRET_KEY", "dev-secret-change-me")


@dataclass
class CityOption:
    city: str
    state: str
    county: str
    fips: str


# ----------------- Helpers ----------------- #

def _ensure_newsapi_key():
    if NEWSAPI_KEY_ENV not in os.environ:
        raise RuntimeError(
            f"{NEWSAPI_KEY_ENV} environment variable is not set. "
            f"Export NEWSAPI_KEY='your_api_key_here' before running the app."
        )


def _get_city_options(city_name: str) -> List[CityOption]:
    """
    Use FipsCityLookup to get all options for a city name.

    Assumes you have a CitytoFIPOptions(city) method that returns
    rows with at least: city, state, fips, and optionally county.
    If county is not present, we'll synthesize a generic label.
    """
    lookup = FipsCityLookup(CSV_PATH)
    raw_options = lookup.CitytoFIPOptions(city_name)

    options: List[CityOption] = []
    for row in raw_options:
        city = row.get("city", "").strip()
        state = row.get("state", "").strip()
        fips = str(row.get("fips", "")).strip()
        county = row.get("county", "").strip() if "county" in row else f"FIPS {fips}"

        if city and state and fips:
            options.append(CityOption(city=city, state=state, county=county, fips=fips))

    return options


def _summarize_pipeline_result(result: PipelineResult) -> Dict[str, Any]:
    """
    Convert PipelineResult into a dict the template can easily consume.
    This is also where you can compute simple 'interest' metrics.
    """
    # Basic counts
    total = result.total_articles_from_api
    relevant = len(result.relevant_articles)
    irrelevant = result.irrelevant_count

    # Simple "interest score": normalize relevant count into 0–10 cap.
    # (You can refine this later.)
    raw_score = min(relevant, 20)  # cap at 20 for scoring
    interest_score = round((raw_score / 20.0) * 10.0, 1) if total > 0 else 0.0

    # Source diversity
    source_counts: Dict[str, int] = {}
    for art in result.relevant_articles:
        src = (art.source_name or "").strip() or "Unknown source"
        source_counts[src] = source_counts.get(src, 0) + 1

    # Sort sources by article count desc
    sorted_sources = sorted(source_counts.items(), key=lambda kv: kv[1], reverse=True)

    # Article highlights: just take first few relevant ones
    highlights = result.relevant_articles[:10]

    return {
        "location_display_name": result.location_display_name,
        "fips": result.fips,
        "state_name": result.state_name,
        "cities": result.cities,
        "interest_score": interest_score,
        "total_articles": total,
        "relevant_articles_count": relevant,
        "irrelevant_articles_count": irrelevant,
        "used_cache": result.used_cache,
        "cache_last_refreshed_at": result.cache_last_refreshed_at,
        "sources": sorted_sources,
        "highlights": highlights,
        "search_request": result.search_request,
    }


# ----------------- Routes ----------------- #

@app.route("/", methods=["GET"])
def index():
    """
    Show the main search form.
    """
    return render_template("index.html")


@app.route("/search", methods=["POST"])
def search():
    """
    Handle search requests from the form.
    Supports:
      - search by city name (with disambiguation)
      - search by FIPS
    """
    _ensure_newsapi_key()

    mode = request.form.get("mode", "city")  # "city" or "fips"
    years = DEFAULT_YEARS
    max_days_back = DEFAULT_MAX_DAYS_BACK

    if mode == "city":
        city_input = (request.form.get("city_name") or "").strip()
        if not city_input:
            flash("Please enter a city or town name.", "error")
            return redirect(url_for("index"))

        # Look up city options
        options = _get_city_options(city_input)

        if not options:
            flash(f"No matches found for city '{city_input}'.", "error")
            return redirect(url_for("index"))

        if len(options) == 1:
            # Single match: go directly to analysis
            chosen_fips = options[0].fips
            return redirect(
                url_for(
                    "results_for_fips",
                    fips=chosen_fips,
                    years=years,
                    max_days_back=max_days_back,
                )
            )

        # Multiple matches: show disambiguation screen
        # We'll pass options + original input
        return render_template(
            "index.html",
            mode="city",
            city_name=city_input,
            city_options=options,
            show_city_disambiguation=True,
        )

    elif mode == "fips":
        fips_input = (request.form.get("fips_code") or "").strip()
        if not fips_input:
            flash("Please enter a FIPS code.", "error")
            return redirect(url_for("index"))
        if not (len(fips_input) == 5 and fips_input.isdigit()):
            flash("FIPS code must be a 5-digit number.", "error")
            return redirect(url_for("index"))

        return redirect(
            url_for(
                "results_for_fips",
                fips=fips_input,
                years=years,
                max_days_back=max_days_back,
            )
        )

    else:
        flash("Invalid search mode.", "error")
        return redirect(url_for("index"))


@app.route("/choose_city", methods=["POST"])
def choose_city():
    """
    Handle city disambiguation selection.
    The form submits a chosen FIPS from the list of options.
    """
    _ensure_newsapi_key()

    chosen_fips = (request.form.get("chosen_fips") or "").strip()
    city_name = (request.form.get("city_name") or "").strip()

    if not chosen_fips:
        flash("Please select a city / county option.", "error")
        # Reconstruct options for this city name
        options = _get_city_options(city_name) if city_name else []
        return render_template(
            "index.html",
            mode="city",
            city_name=city_name,
            city_options=options,
            show_city_disambiguation=True,
        )

    years = DEFAULT_YEARS
    max_days_back = DEFAULT_MAX_DAYS_BACK

    return redirect(
        url_for(
            "results_for_fips",
            fips=chosen_fips,
            years=years,
            max_days_back=max_days_back,
        )
    )


@app.route("/results/fips/<fips>")
def results_for_fips(fips: str):
    """
    Run the pipeline for a given FIPS and show results.
    """
    _ensure_newsapi_key()

    years = int(request.args.get("years", DEFAULT_YEARS))
    max_days_back = int(request.args.get("max_days_back", DEFAULT_MAX_DAYS_BACK))

    try:
        result = run_for_fips(
            fips=fips,
            csv_path=CSV_PATH,
            wood_keywords_config_path=KEYWORDS_CONFIG_PATH,
            years=years,
            max_cities_in_query=DEFAULT_MAX_CITIES_IN_QUERY,
            max_days_back=max_days_back,
            use_cache=True,
            cache_freshness_days=7,
            cache_db_path="uwe_cache.db",
        )
    except Exception as e:
        flash(f"Error while running analysis: {e}", "error")
        return redirect(url_for("index"))

    summary = _summarize_pipeline_result(result)

    return render_template(
        "results.html",
        summary=summary,
    )


if __name__ == "__main__":
    # Run dev server
    app.run(host="0.0.0.0", port=5000, debug=True)