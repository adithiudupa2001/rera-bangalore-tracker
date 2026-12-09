# Bengaluru RERA Tracker

This kit does two things, using only free tools (GitHub and Gmail):

1. **A live dashboard** (`docs/index.html`, hosted on GitHub Pages). Each time you open it, it downloads the latest Karnataka RERA dataset and shows Bengaluru Urban and Bengaluru Rural projects. It has filters, charts, a project list, a builder lead list and a CSV export.
2. **Email alerts** (`.github/workflows/rera-alerts.yml`). This runs on a schedule you choose. When a project appears in Bengaluru Urban or Rural that it hasn't seen before, it emails you the details with a CSV attached.

Data source: [Vonter/karnataka-rera-projects](https://github.com/Vonter/karnataka-rera-projects), which is scraped from rera.karnataka.gov.in and licensed ODbL-1.0.

---

## Setup (about 15 minutes, one time)

### 1. Create the GitHub repo
1. Sign up at github.com (free) and click **New repository**.
2. Name it something like `rera-bangalore-tracker` and set it to **Public**. Public repos get free GitHub Pages and unlimited Action minutes. Click **Create**.
3. Click **uploading an existing file** and drag in **everything** from this folder, including the hidden `.github` folder. Then click **Commit changes**.
   - On a Mac, press `Cmd + Shift + .` in Finder to show hidden folders.
   - If `.github` doesn't upload: click **Add file → Create new file**, type `.github/workflows/rera-alerts.yml` as the name, and paste in that file's contents.

### 2. Get a Gmail App Password (used to send the alert email)
1. Turn on 2-Step Verification for your Google account at myaccount.google.com/security.
2. Go to **myaccount.google.com/apppasswords**, create one called "RERA alerts", and copy the 16-character password.

### 3. Add the secrets to GitHub
In your repo, go to **Settings → Secrets and variables → Actions → New repository secret** and add:

| Name | Value |
|---|---|
| `SMTP_USER` | your Gmail address, e.g. `you@gmail.com` |
| `SMTP_PASS` | the 16-character App Password |
| `ALERT_TO` | who should receive alerts (comma-separate several addresses). Optional; defaults to `SMTP_USER` |

### 4. Allow the workflow to save its state
Go to **Settings → Actions → General → Workflow permissions**, choose **Read and write permissions**, and click Save.

### 5. Turn on the dashboard
Go to **Settings → Pages**. Under Source pick **Deploy from a branch**, then choose Branch **main** and folder **/docs**, and click Save.
After about a minute, your dashboard is live at `https://<your-username>.github.io/rera-bangalore-tracker/`. Bookmark it.

### 6. Test the email
1. Open `state/seen_project_ids.json` in GitHub, click the pencil icon, and delete 2–3 ID lines from the end of the list (make sure the JSON stays valid, with no trailing comma). Commit the change.
2. Go to **Actions → RERA new-project alerts → Run workflow**.
3. You should receive an email listing those projects as "new".

---

## Changing how often it checks
Edit the `cron:` line in `.github/workflows/rera-alerts.yml`. GitHub cron times are in UTC, and IST is UTC + 5:30.

| You want | cron |
|---|---|
| Daily, 8:00 AM IST (default) | `30 2 * * *` |
| Twice a day, 8 AM and 6 PM IST | `30 2,12 * * *` |
| Every 6 hours | `0 */6 * * *` |
| Every Monday, 8 AM IST | `30 2 * * 1` |

The dashboard always loads fresh data when you open or refresh it, so it has no schedule to set.

## Tracking other districts
Go to **Settings → Secrets and variables → Actions → Variables** and add `ALERT_DISTRICTS`, for example `Bengaluru Urban,Bengaluru Rural,Ramanagara`. District names must match the dataset exactly. To change the dashboard's districts, edit the `DISTRICTS` line near the top of the script in `docs/index.html`.

## Good to know
- **How fresh is the data?** It's only as fresh as the upstream dataset, which is re-scraped from the RERA portal every few days. On 9 Dec 2026, the newest project in it was registered on 5 Dec 2026. Checking more often than every 6 hours won't find anything extra.
- **Builder contact details:** the dataset includes the promoter's name, type, registered address, authorised signatory and (sometimes) website, but no phone or email. The RERA certificate link on each row opens the official project page.
- **What counts as new:** a project ID that wasn't in the previous run. The first run only saves a baseline and sends no email. The included `state/seen_project_ids.json` already contains all 4,887 projects as of 9 Dec 2026, so your first alert will cover only projects added after that date.
- **Inactivity rule:** GitHub pauses scheduled workflows in repos with no activity for 60 days. New projects appear every week, and each one causes a commit, so this shouldn't happen. If it does, the Actions tab shows a banner with an **Enable** button.
- **Cost:** ₹0. Public repos get unlimited Actions minutes, Pages is free, and Gmail allows about 500 emails a day.

## Run locally (optional)
```bash
pip install -r requirements.txt
DRY_RUN=1 python scripts/check_new_projects.py   # writes preview-email.html instead of sending
```
