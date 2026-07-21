"""Renders the weekly report in the exact fixed format.

The section order, headings, separators and default "None ..." lines must not
be reordered or reworded - the report consumer expects this precise layout.
"""

SEPARATOR = "⸻"  # ⸻

# (section key, heading, default line when the section is empty)
SECTIONS = [
    ("demo", "Demo", "None conducted during this period."),
    ("pocs", "POCs", "None conducted during this period."),
    ("hol", "Hands-On Labs (HOL)", "None conducted during this period."),
    ("tech_wins", "Tech Wins", "None during this period."),
    ("ps_attachment", "Professional Services Attachment", "None during this period."),
    ("support", "Customer Support Efforts", "None during this period."),
    ("product_gaps", "Product Gaps / Escalations", "None during this period."),
]


def render_account(name, account):
    header = f"{name} – {account['customer']} | Pre-Sales Stage: {account['stage']}"
    if account.get("stage_note", "").strip():
        header += f" | {account['stage_note'].strip()}"

    lines = [header, ""]
    fields = [
        ("Use Case & Infra", account.get("use_case", "")),
        ("Key Summary & Next Steps", account.get("summary", "")),
        ("Next step ", account.get("next_step", "")),
        ("Rank & Risk", account.get("rank_risk", "")),
    ]
    for label, value in fields:
        value = value.strip()
        if not value:
            continue
        lines.append(f"* {label}: {value}")
        lines.append("")
    return "\n".join(lines).rstrip("\n")


def render_report(data):
    parts = [
        f"Name: {data.get('name', '').strip()}",
        "",
        f"Location: {data.get('location', '').strip()}",
        "",
        f"Report Date: {data.get('date_range', '').strip()}",
        "",
        SEPARATOR,
        "",
        "Customer Meetings",
        "",
        "Number of 1:1 or group interactions with customers: "
        f"{data.get('meeting_count', 0)}",
        "",
    ]

    for account in data.get("accounts", []):
        if not account.get("customer", "").strip():
            continue
        parts.append(render_account(data.get("name", "").strip(), account))
        parts.append("")

    for key, heading, default in SECTIONS:
        parts.append(heading)
        parts.append("")
        entries = [e.strip() for e in data.get(key, []) if e.strip()]
        if entries:
            for entry in entries:
                parts.append(f"• {entry}")
        else:
            parts.append(f"• {default}")
        parts.append("")

    return "\n".join(parts).rstrip("\n") + "\n"
