"""
Skills dashboard for Indian job postings - a Flask prototype modelled on
Cedefop's Skills OVATE.

Run:  python dashboard/app.py      then open http://127.0.0.1:5000

Pages
    /             Overview: headline numbers, top skills, trends
    /skills       One skill: trend, where it is asked for, related skills
    /occupations  One occupation: the skills it needs, by skill type
    /regions      One state compared with all of India
    /data         The open dataset: preview and CSV download
"""

from flask import Flask, Response, render_template, request
from plotly.offline import get_plotlyjs

import charts
import queries

app = Flask(__name__)


def get_filtered_data(ignore=()):
    """Read the filters from the URL and return (filters, jobs, skills).

    queries.load_data() re-reads the CSVs whenever the pipeline has written
    new ones, so freshly scraped jobs appear on the next page refresh."""
    all_jobs, all_skills = queries.load_data()
    filters = queries.read_filters(request.args)
    jobs, skills = queries.apply_filters(all_jobs, all_skills, filters, ignore)
    return filters, jobs, skills


def show_page(template, filters, **page_data):
    """Render a page. Every page gets the filter bar's options and values."""
    all_jobs, _ = queries.load_data()
    return render_template(
        template,
        filters=filters,
        options=queries.filter_options(all_jobs),
        data_summary=queries.data_summary(all_jobs),
        **page_data,
    )


def choose(requested, available):
    """Use the value from the URL if it is valid, otherwise the first option."""
    available = list(available)
    if requested in available:
        return requested
    return available[0] if available else ""


# ---------------------------------------------------------------------------
# Pages
# ---------------------------------------------------------------------------

@app.route("/")
def overview():
    filters, jobs, skills = get_filtered_data()

    top = queries.top_skills(jobs, skills, n=15)
    weekly = queries.postings_per_week(jobs)
    by_state = queries.postings_by(jobs, "state")
    by_employer = queries.postings_by(jobs, "company")

    return show_page(
        "overview.html",
        filters,
        numbers=queries.headline_numbers(jobs, skills),
        charts={
            "top_skills": charts.ranked_bars(top["skill"], top["share"], "of postings", is_percent=True),
            "per_week": charts.line_over_time(weekly["week"], weekly["postings"]),
            "by_state": charts.ranked_bars(by_state["state"], by_state["postings"]),
            "by_employer": charts.ranked_bars(by_employer["company"], by_employer["postings"]),
        },
    )


@app.route("/skills")
def skills_page():
    filters, jobs, skills = get_filtered_data()

    skill_list = queries.top_skills(jobs, skills, n=1000)["skill"]
    skill = choose(request.args.get("skill"), sorted(skill_list))

    trend = queries.skill_trend(jobs, skills, skill)
    occupations = queries.skill_breakdown(jobs, skills, skill, "occupation")
    states = queries.skill_breakdown(jobs, skills, skill, "state")
    related = queries.skills_asked_together(skills, skill)

    return show_page(
        "skills.html",
        filters,
        skill=skill,
        skill_list=sorted(skill_list),
        charts={
            "trend": charts.line_over_time(
                trend["week"], trend["share"], "of postings", is_percent=True,
                details=[f"{found:,} of {total:,} ads" for found, total in zip(trend["with_skill"], trend["total"])],
            ),
            "occupations": charts.ranked_bars(occupations["occupation"], occupations["postings"]),
            "states": charts.ranked_bars(states["state"], states["postings"]),
            "related": charts.ranked_bars(related["skill"], related["share"], f"of {skill} postings", is_percent=True),
        },
    )


@app.route("/occupations")
def occupations_page():
    filters, jobs, skills = get_filtered_data()

    occupation_list = sorted(jobs["occupation"].unique())
    occupation = choose(request.args.get("occupation"), occupation_list)

    occupation_jobs = jobs[jobs["occupation"] == occupation]
    occupation_skills = skills[skills["job_id"].isin(occupation_jobs["job_id"])]

    page_charts = {}
    for skill_type in queries.SKILL_TYPES:
        top = queries.top_skills(occupation_jobs, occupation_skills, n=8, skill_type=skill_type)
        page_charts[skill_type] = charts.ranked_bars(top["skill"], top["share"], "of postings", is_percent=True)
    by_state = queries.postings_by(occupation_jobs, "state", n=10)
    page_charts["states"] = charts.ranked_bars(by_state["state"], by_state["postings"])

    return show_page(
        "occupations.html",
        filters,
        occupation=occupation,
        occupation_list=occupation_list,
        skill_types=queries.SKILL_TYPES,
        postings=len(occupation_jobs),
        # Many ads don't show a salary - median() skips those, and is NaN if none do.
        median_salary=occupation_jobs["salary_min_lpa"].median(),
        ads_with_salary=int(occupation_jobs["salary_min_lpa"].notna().sum()),
        median_experience=occupation_jobs["experience_years"].median(),
        charts=page_charts,
    )


@app.route("/regions")
def regions_page():
    # This page has its own state picker, so the global state filter is ignored.
    filters, jobs, skills = get_filtered_data(ignore=["state"])

    state_list = sorted(jobs["state"].unique())
    state = choose(request.args.get("region"), state_list)

    state_jobs = jobs[jobs["state"] == state]
    state_skills = skills[skills["job_id"].isin(state_jobs["job_id"])]
    comparison = queries.compare_skills(state_jobs, state_skills, jobs, skills)
    grid = queries.skill_share_by_state(jobs, skills)

    return show_page(
        "regions.html",
        filters,
        state=state,
        state_list=state_list,
        hide_state_filter=True,
        postings=len(state_jobs),
        charts={
            "comparison": charts.compare_bars(
                comparison["skill"], comparison["share"], comparison["india_share"], state, "All India"
            ),
            "heatmap": charts.heatmap(grid),
        },
    )


@app.route("/data")
def data_page():
    filters, jobs, skills = get_filtered_data()
    preview = jobs.drop(columns="week").head(50)
    return show_page(
        "data.html",
        filters,
        postings=len(jobs),
        skill_rows=len(skills),
        columns=[c for c in preview.columns if c != "url"],   # the title links to it instead
        rows=preview.to_dict("records"),
        query_string=request.query_string.decode(),
    )


# ---------------------------------------------------------------------------
# Downloads and static helpers
# ---------------------------------------------------------------------------

@app.route("/download/<table>.csv")
def download(table):
    """Download the (filtered) data as CSV - this is the public dataset."""
    filters, jobs, skills = get_filtered_data()
    if table == "jobs":
        frame = jobs.drop(columns="week")
    elif table == "job_skills":
        frame = skills
    else:
        return "Unknown table", 404
    return Response(
        frame.to_csv(index=False),
        mimetype="text/csv",
        headers={"Content-Disposition": f"attachment; filename={table}.csv"},
    )


@app.route("/plotly.js")
def plotly_js():
    """Serve the Plotly.js library that ships with the Python package,
    so the dashboard works offline and always matches the Python version."""
    return Response(get_plotlyjs(), mimetype="application/javascript")


if __name__ == "__main__":
    app.run(debug=True)
