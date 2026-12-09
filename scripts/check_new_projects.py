"""
Checks the Karnataka RERA dataset for newly registered projects in the
districts you care about (default: Bengaluru Urban + Bengaluru Rural)
and emails you a summary of any project it has not seen before.

State (the list of project IDs already seen) is kept in
state/seen_project_ids.json, which the GitHub Action commits back to the repo.

Environment variables
---------------------
SMTP_USER        Gmail address that sends the alert (e.g. you@gmail.com)
SMTP_PASS        Gmail *App Password* (16 chars, not your normal password)
ALERT_TO         Comma-separated recipient list (defaults to SMTP_USER)
SMTP_HOST        Optional, default smtp.gmail.com
SMTP_PORT        Optional, default 465 (SSL)
ALERT_DISTRICTS  Optional, default "Bengaluru Urban,Bengaluru Rural"
DATA_URL         Optional, override the parquet source
DRY_RUN          "1" = print what would be sent, don't email
"""

import html
import io
import json
import os
import smtplib
import sys
from datetime import datetime, timezone, timedelta
from email.message import EmailMessage
from pathlib import Path

import pandas as pd
import requests

DATA_URL = os.environ.get(
    "DATA_URL",
    "https://raw.githubusercontent.com/Vonter/karnataka-rera-projects/main/data/rera-projects.parquet",
)
DISTRICTS = [
    d.strip()
    for d in os.environ.get("ALERT_DISTRICTS", "Bengaluru Urban,Bengaluru Rural").split(",")
    if d.strip()
]
ROOT = Path(__file__).resolve().parent.parent
STATE_FILE = ROOT / "state" / "seen_project_ids.json"
IST = timezone(timedelta(hours=5, minutes=30))

COLUMNS = [
    "project_id", "reg_number", "project_name", "promoter_name", "status",
    "district", "taluk", "project_type", "registration_date",
    "proposed_completion_date", "total_units", "total_project_cost",
    "land_area_sqm", "project_address", "project_pin_code",
    "promoter_type", "promoter_address", "promoter_website",
    "signatory_name", "latitude", "longitude", "certificate_link",
]


def load_data() -> pd.DataFrame:
    r = requests.get(DATA_URL, timeout=120)
    r.raise_for_status()
    df = pd.read_parquet(io.BytesIO(r.content))
    cols = [c for c in COLUMNS if c in df.columns]
    df = df[cols].copy()
    df["project_id"] = df["project_id"].astype(str)
    return df[df["district"].isin(DISTRICTS)]


def load_state():
    if STATE_FILE.exists():
        return set(json.loads(STATE_FILE.read_text())["project_ids"])
    return None  # first run


def save_state(ids):
    STATE_FILE.parent.mkdir(parents=True, exist_ok=True)
    STATE_FILE.write_text(json.dumps({
        "updated_at": datetime.now(IST).isoformat(timespec="seconds"),
        "districts": DISTRICTS,
        "count": len(ids),
        "project_ids": sorted(ids, key=lambda x: (len(x), x)),
    }, indent=1))


def crore(v):
    try:
        return f"₹{float(v) / 1e7:,.1f} Cr"
    except (TypeError, ValueError):
        return "–"


def fmt(v):
    if v is None or (isinstance(v, float) and pd.isna(v)):
        return "–"
    if isinstance(v, float) and v.is_integer():
        return f"{int(v):,}"
    return html.escape(str(v))


def build_email(new: pd.DataFrame):
    new = new.sort_values("registration_date", ascending=False)
    n = len(new)
    subject = f"RERA alert: {n} new project{'s' if n != 1 else ''} in {' / '.join(DISTRICTS)}"

    rows = []
    for _, p in new.iterrows():
        links = []
        if isinstance(p.get("certificate_link"), str):
            links.append(f'<a href="{html.escape(p["certificate_link"])}">RERA certificate</a>')
        if pd.notna(p.get("latitude")) and pd.notna(p.get("longitude")):
            links.append(f'<a href="https://www.google.com/maps?q={p["latitude"]},{p["longitude"]}">Map</a>')
        site = p.get("promoter_website")
        if isinstance(site, str) and site.strip() and site.strip() not in ("0", "-", "NA"):
            url = site.strip() if site.startswith("http") else "https://" + site.strip()
            links.append(f'<a href="{html.escape(url)}">Website</a>')
        rows.append(f"""
        <tr>
          <td><b>{fmt(p.get('project_name'))}</b><br><span style="color:#666">{fmt(p.get('reg_number'))}</span></td>
          <td><b>{fmt(p.get('promoter_name'))}</b><br><span style="color:#666">{fmt(p.get('promoter_type'))}
              {(' · Signatory: ' + fmt(p.get('signatory_name'))) if pd.notna(p.get('signatory_name')) else ''}</span>
              <br><span style="color:#666;font-size:12px">{fmt(p.get('promoter_address'))}</span></td>
          <td>{fmt(p.get('taluk'))}<br><span style="color:#666">{fmt(p.get('district'))}</span></td>
          <td>{fmt(p.get('project_type'))}</td>
          <td>{fmt(p.get('registration_date'))}</td>
          <td style="text-align:right">{fmt(p.get('total_units'))}</td>
          <td style="text-align:right">{crore(p.get('total_project_cost'))}</td>
          <td>{' · '.join(links) or '–'}</td>
        </tr>""")

    body = f"""
    <div style="font-family:Arial,sans-serif;font-size:14px;color:#222">
      <p><b>{n}</b> new RERA project{'s' if n != 1 else ''} registered in
      <b>{html.escape(', '.join(DISTRICTS))}</b> since the last check.</p>
      <table cellpadding="8" cellspacing="0" border="1" style="border-collapse:collapse;border-color:#ddd;font-size:13px">
        <tr style="background:#f3f4f6;text-align:left">
          <th>Project</th><th>Promoter</th><th>Taluk</th><th>Type</th>
          <th>Registered</th><th>Units</th><th>Project cost</th><th>Links</th>
        </tr>
        {''.join(rows)}
      </table>
      <p style="color:#888;font-size:12px">Source: Karnataka RERA via github.com/Vonter/karnataka-rera-projects (ODbL).
      Checked {datetime.now(IST):%d %b %Y %H:%M} IST. Full list attached as CSV.</p>
    </div>"""

    text = "\n".join(
        f"- {r.project_name} | {r.promoter_name} | {r.taluk}, {r.district} | {r.project_type} | reg {r.registration_date}"
        for r in new.itertuples()
    )
    return subject, text, body, new.to_csv(index=False).encode("utf-8")


def send_email(subject, text, body_html, csv_bytes):
    user = os.environ["SMTP_USER"]
    pwd = os.environ["SMTP_PASS"]
    to = [a.strip() for a in os.environ.get("ALERT_TO", user).split(",") if a.strip()]
    msg = EmailMessage()
    msg["Subject"] = subject
    msg["From"] = user
    msg["To"] = ", ".join(to)
    msg.set_content(text)
    msg.add_alternative(body_html, subtype="html")
    msg.add_attachment(csv_bytes, maintype="text", subtype="csv",
                       filename=f"new-rera-projects-{datetime.now(IST):%Y-%m-%d}.csv")
    host = os.environ.get("SMTP_HOST", "smtp.gmail.com")
    port = int(os.environ.get("SMTP_PORT", "465"))
    with smtplib.SMTP_SSL(host, port, timeout=60) as s:
        s.login(user, pwd)
        s.send_message(msg)
    print(f"Email sent to {', '.join(to)}")


def main():
    df = load_data()
    current = set(df["project_id"])
    print(f"{len(current)} projects in {DISTRICTS}")

    seen = load_state()
    if seen is None:
        save_state(current)
        print("First run: saved baseline, no email sent.")
        return

    new = df[~df["project_id"].isin(seen)]
    print(f"{len(new)} new project(s)")
    if len(new):
        subject, text, body, csv_bytes = build_email(new)
        if os.environ.get("DRY_RUN") == "1":
            print(subject)
            print(text)
            Path("preview-email.html").write_text(body)
        else:
            send_email(subject, text, body, csv_bytes)
    # Keep IDs we've seen even if they temporarily disappear upstream,
    # so a flaky scrape never re-triggers old alerts.
    save_state(seen | current)


if __name__ == "__main__":
    try:
        main()
    except Exception as e:
        print(f"ERROR: {e}", file=sys.stderr)
        raise
