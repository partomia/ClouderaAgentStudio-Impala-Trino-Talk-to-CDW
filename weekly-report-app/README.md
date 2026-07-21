# Weekly Report Builder

A small local web app that builds your weekly pre-sales report in the exact
required format. It can pull the week's meetings from your Google Calendar to
count customer interactions, and gives you a form for the section-wise details
(accounts, Demo, POCs, HOL, Tech Wins, PS Attachment, Support, Product Gaps).

## Quick start

```bash
cd weekly-report-app
python3 -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install -r requirements.txt
python app.py
```

Open http://localhost:5001 in your browser.

1. Pick the week (defaults to the current Mon–Fri). The printed
   "Report Date" line is auto-filled but editable.
2. Click **Fetch from Google Calendar** (one-time setup below). Tick the
   events that count as customer interactions — the count updates live, and
   you can always type the number manually instead.
3. Add one account card per customer (IndianBank, Federal Bank, HPCL, …) and
   fill Use Case & Infra, Key Summary, Next step, Rank & Risk.
4. Fill the other sections (one entry per line). Anything left blank prints
   the standard "None … during this period." line.
5. **Generate Report** → copy to clipboard or download as `.txt`. Reports are
   also written to `reports/`. **Save Draft** keeps a work-in-progress copy
   per week, reloaded automatically when you pick the same dates again.

## One-time Google Calendar setup

The app reads your calendar locally (read-only scope); nothing leaves your
laptop.

1. Go to https://console.cloud.google.com/ and create (or pick) a project.
2. **APIs & Services → Library** → enable **Google Calendar API**.
3. **APIs & Services → OAuth consent screen** → External → fill the minimal
   fields → add your own Google account as a **Test user**.
4. **APIs & Services → Credentials → Create Credentials → OAuth client ID**
   → Application type **Desktop app** → download the JSON.
5. Save the downloaded file as `credentials.json` inside `weekly-report-app/`.

The first fetch opens a Google sign-in window; the token is cached in
`token.json` afterwards. Both files are git-ignored — never commit them.

## Files

| File | Purpose |
|---|---|
| `app.py` | Flask server (UI + API) |
| `calendar_client.py` | Google Calendar OAuth + event fetch |
| `report_template.py` | Renders the fixed report format |
| `templates/index.html` | The single-page form UI |
| `reports/` | Saved drafts and generated reports (git-ignored) |

## Moving this into the weekly-report-CLDR repo

This app is self-contained. To move it into
https://github.com/partomia/weekly-report-CLDR:

```bash
git clone https://github.com/partomia/weekly-report-CLDR.git
cp -r weekly-report-app/* weekly-report-app/.gitignore weekly-report-CLDR/
cd weekly-report-CLDR
git add -A && git commit -m "Add weekly report builder app" && git push
```
