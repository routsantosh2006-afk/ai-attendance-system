"""Show each registered student's attendance count for one month."""

from __future__ import annotations

import argparse
import csv
import os
import sqlite3
import sys
from datetime import date, datetime
from pathlib import Path

from main import require_admin


DATABASE = Path(__file__).with_name("attendance.db")


def month_range(month: str) -> tuple[str, str]:
    """Return the first day of a month and the first day of the next month."""
    try:
        first_day = datetime.strptime(month, "%Y-%m").date().replace(day=1)
    except ValueError as error:
        raise argparse.ArgumentTypeError("month must use YYYY-MM format, for example 2026-12") from error

    if first_day.month == 12:
        next_month = date(first_day.year + 1, 1, 1)
    else:
        next_month = date(first_day.year, first_day.month + 1, 1)

    return first_day.isoformat(), next_month.isoformat()


def show_monthly_report(month: str, csv_path: str | None) -> None:
    first_day, next_month = month_range(month)
    if not DATABASE.exists():
        print("No attendance database found. Register students with main.py first.")
        return

    with sqlite3.connect(DATABASE) as connection:
        rows = connection.execute(
            """SELECT p.person_id, p.name, COUNT(a.record_id) AS days_present
               FROM people AS p
               LEFT JOIN attendance AS a
                   ON a.person_id = p.person_id
                   AND a.attendance_date >= ?
                   AND a.attendance_date < ?
               WHERE p.created_at < ?
               GROUP BY p.person_id, p.name
               ORDER BY p.name""",
            (first_day, next_month, next_month),
        ).fetchall()

    headers = ("person_id", "name", "days_present")
    if csv_path:
        with open(csv_path, "w", newline="", encoding="utf-8") as output:
            writer = csv.writer(output)
            writer.writerow(headers)
            writer.writerows(rows)
        print(f"Exported {len(rows)} students to {csv_path}.")
        return

    print(f"Monthly attendance summary for {month}")
    if not rows:
        print("No registered students.")
        return

    print(f"{'Student ID':<15} {'Name':<30} Days present")
    for person_id, name, days_present in rows:
        print(f"{person_id:<15} {name:<30} {days_present}")


def main() -> None:
    parser = argparse.ArgumentParser(description="Show monthly attendance counts")
    parser.add_argument("--month", default=date.today().strftime("%Y-%m"), help="month in YYYY-MM format")
    parser.add_argument("--csv", dest="csv_path", help="optional CSV output file")
    args = parser.parse_args()

    try:
        month_range(args.month)
    except argparse.ArgumentTypeError as error:
        parser.error(str(error))

    if not require_admin():
        return
    show_monthly_report(args.month, args.csv_path)


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print("\nCancelled.")
        sys.exit(130)
    finally:
        if os.environ.get("ATTENDANCE_PAUSE") == "1":
            try:
                input("Press Enter to close this window...")
            except EOFError:
                pass
