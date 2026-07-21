"""Local weekly report builder.

Run `python app.py` and open http://localhost:5001 - fill in the sections,
optionally pull the week's meetings from Google Calendar, and generate the
formatted report. Drafts are saved as JSON under reports/ so a half-finished
report survives a restart.
"""

import json
import os

from flask import Flask, jsonify, render_template, request

import report_template

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
REPORTS_DIR = os.path.join(BASE_DIR, "reports")

app = Flask(__name__)


def _draft_path(start, end):
    safe = f"{start}_{end}".replace("/", "-")
    return os.path.join(REPORTS_DIR, f"draft_{safe}.json")


@app.route("/")
def index():
    return render_template("index.html")


@app.route("/api/events")
def events():
    start = request.args.get("start", "")
    end = request.args.get("end", "")
    if not start or not end:
        return jsonify({"error": "start and end dates are required"}), 400
    try:
        import calendar_client
    except ImportError:
        return (
            jsonify(
                {
                    "error": "Google API libraries not installed. Run: "
                    "pip install -r requirements.txt",
                    "not_configured": True,
                }
            ),
            400,
        )
    try:
        return jsonify({"events": calendar_client.fetch_events(start, end)})
    except calendar_client.CalendarNotConfigured as exc:
        return jsonify({"error": str(exc), "not_configured": True}), 400
    except Exception as exc:  # surface API/auth errors to the UI
        return jsonify({"error": f"Calendar fetch failed: {exc}"}), 500


@app.route("/api/draft", methods=["GET", "POST"])
def draft():
    if request.method == "POST":
        data = request.get_json(force=True)
        start = data.get("week_start", "")
        end = data.get("week_end", "")
        if not start or not end:
            return jsonify({"error": "week_start and week_end required"}), 400
        os.makedirs(REPORTS_DIR, exist_ok=True)
        with open(_draft_path(start, end), "w") as fh:
            json.dump(data, fh, indent=2)
        return jsonify({"saved": True})

    start = request.args.get("start", "")
    end = request.args.get("end", "")
    path = _draft_path(start, end)
    if not os.path.exists(path):
        return jsonify({"draft": None})
    with open(path) as fh:
        return jsonify({"draft": json.load(fh)})


@app.route("/api/render", methods=["POST"])
def render():
    data = request.get_json(force=True)
    text = report_template.render_report(data)

    start = data.get("week_start", "")
    end = data.get("week_end", "")
    if start and end:
        os.makedirs(REPORTS_DIR, exist_ok=True)
        out = os.path.join(REPORTS_DIR, f"report_{start}_{end}.txt")
        with open(out, "w") as fh:
            fh.write(text)

    return jsonify({"report": text})


if __name__ == "__main__":
    app.run(host="127.0.0.1", port=5001, debug=True)
