import csv
import io
import time
import requests

# ─── CONFIG ───────────────────────────────────────────────────────────────────
INPUT_FILE  = "Connections.csv"            # Your LinkedIn export CSV
OUTPUT_FILE = "connections_with_emails.csv"
API_KEY     = "YOUR_API_KEY"     # Replace with your Hunter.io key

# Hunter.io free plan: 25 searches/month | Starter: 500 | Growth: 2,500+
DELAY_BETWEEN_REQUESTS = 1.2  # seconds — stay within rate limits
# ──────────────────────────────────────────────────────────────────────────────


def find_email(first_name: str, last_name: str, company: str) -> dict:
    """Call Hunter.io Email Finder API for a single person."""
    url = "https://api.hunter.io/v2/email-finder"
    params = {
        "first_name": first_name,
        "last_name":  last_name,
        "company":    company,
        "api_key":    API_KEY,
    }
    try:
        response = requests.get(url, params=params, timeout=10)
        data = response.json()

        if response.status_code == 200 and data.get("data", {}).get("email"):
            d = data["data"]
            return {
                "Final Email":  d.get("email", ""),
                "Hunter Score": d.get("score", ""),  # confidence 0-100
                "Email Source": "hunter",
            }
        else:
            errors = data.get("errors", [{}])
            msg = errors[0].get("details", "not found") if errors else "not found"
            return {"Final Email": "", "Hunter Score": "", "Email Source": f"hunter: {msg}"}

    except requests.exceptions.RequestException as e:
        return {"Final Email": "", "Hunter Score": "", "Email Source": f"request error: {e}"}


def load_csv(filepath: str) -> list:
    """
    Load the CSV, automatically skipping any LinkedIn preamble lines
    before the real header row (the one containing 'First Name').
    Also strips out any columns with blank/None keys.
    """
    with open(filepath, newline="", encoding="utf-8-sig") as f:
        raw_lines = f.readlines()

    # Find the actual header row
    header_index = None
    for i, line in enumerate(raw_lines):
        if "First Name" in line:
            header_index = i
            break

    if header_index is None:
        print("ERROR: Could not find a 'First Name' column in your CSV.")
        print("First 5 lines of the file:")
        for line in raw_lines[:5]:
            print("  ", repr(line))
        raise SystemExit(1)

    if header_index > 0:
        print(f"Note: Skipped {header_index} preamble line(s) before the header row.\n")

    trimmed = "".join(raw_lines[header_index:])
    reader = csv.DictReader(io.StringIO(trimmed))
    rows = list(reader)

    # Strip columns with None or blank keys (trailing commas in LinkedIn exports)
    cleaned = [
        {k: v for k, v in row.items() if k and str(k).strip()}
        for row in rows
    ]
    return cleaned


def main():
    rows = load_csv(INPUT_FILE)
    total         = len(rows)
    already_had   = 0
    hunter_found  = 0
    hunter_missed = 0
    results       = []

    print(f"Loaded {total} connections from '{INPUT_FILE}'\n")

    for i, row in enumerate(rows, 1):
        first          = row.get("First Name",    "").strip()
        last           = row.get("Last Name",     "").strip()
        company        = row.get("Company",       "").strip()
        existing_email = row.get("Email Address", "").strip()

        if existing_email:
            enriched = {
                "Final Email":  existing_email,
                "Hunter Score": "",
                "Email Source": "linkedin",
            }
            already_had += 1
            status_label = f"(already had)  {existing_email}"

        elif not first or not last or not company:
            enriched = {"Final Email": "", "Hunter Score": "", "Email Source": "missing data"}
            hunter_missed += 1
            status_label = "(skipped - missing name/company)"

        else:
            enriched = find_email(first, last, company)
            time.sleep(DELAY_BETWEEN_REQUESTS)

            if enriched["Final Email"]:
                hunter_found += 1
                status_label = f"(hunter)  {enriched['Final Email']}  score={enriched['Hunter Score']}"
            else:
                hunter_missed += 1
                status_label = f"(hunter)  not found - {enriched['Email Source']}"

        results.append({**row, **enriched})
        icon = "v" if enriched["Final Email"] else "x"
        print(f"[{i}/{total}] {icon}  {first} {last} @ {company} -> {status_label}")

    # Write output
    if results:
        fieldnames = [k for k in results[0].keys() if k and str(k).strip()]
        with open(OUTPUT_FILE, "w", newline="", encoding="utf-8") as f:
            writer = csv.DictWriter(f, fieldnames=fieldnames, extrasaction="ignore")
            writer.writeheader()
            writer.writerows(results)

    # Summary
    total_found = already_had + hunter_found
    print(f"\n{'_'*50}")
    print(f"Total emails collected : {total_found}/{total} ({total_found/total*100:.1f}%)")
    print(f"  From LinkedIn export : {already_had}")
    print(f"  Found via Hunter.io  : {hunter_found}")
    print(f"  Not found            : {hunter_missed}")
    print(f"\nResults saved to '{OUTPUT_FILE}'")
    print(f"Hunter API calls used  : {hunter_found + hunter_missed} "
          f"(saved {already_had} by reusing LinkedIn emails)")


if __name__ == "__main__":
    main()