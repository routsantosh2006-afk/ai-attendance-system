"""Consent-based, local face attendance demo."""

from __future__ import annotations

import argparse
import csv
import getpass
import hashlib
import json
import os
import secrets
import sqlite3
import sys
import time
from datetime import date, datetime
from pathlib import Path

import cv2
import face_recognition
import numpy as np


DATABASE = Path(__file__).with_name("attendance.db")
MATCH_THRESHOLD = 0.48
PIN_ITERATIONS = 310_000


def connect() -> sqlite3.Connection:
    connection = sqlite3.connect(DATABASE)
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA foreign_keys = ON")
    connection.execute(
        """CREATE TABLE IF NOT EXISTS people (
            person_id TEXT PRIMARY KEY,
            name TEXT NOT NULL,
            face_embedding TEXT NOT NULL,
            created_at TEXT NOT NULL
        )"""
    )
    connection.execute(
        """CREATE TABLE IF NOT EXISTS attendance (
            record_id INTEGER PRIMARY KEY AUTOINCREMENT,
            person_id TEXT NOT NULL REFERENCES people(person_id),
            attendance_date TEXT NOT NULL,
            check_in TEXT NOT NULL,
            status TEXT NOT NULL DEFAULT 'PRESENT',
            method TEXT NOT NULL DEFAULT 'FACE',
            note TEXT NOT NULL DEFAULT '',
            UNIQUE(person_id, attendance_date)
        )"""
    )
    columns = {row[1] for row in connection.execute("PRAGMA table_info(attendance)")}
    if "status" not in columns:
        connection.execute("ALTER TABLE attendance ADD COLUMN status TEXT NOT NULL DEFAULT 'PRESENT'")
    if "method" not in columns:
        connection.execute("ALTER TABLE attendance ADD COLUMN method TEXT NOT NULL DEFAULT 'FACE'")
    if "note" not in columns:
        connection.execute("ALTER TABLE attendance ADD COLUMN note TEXT NOT NULL DEFAULT ''")
    connection.execute(
        """CREATE TABLE IF NOT EXISTS settings (
            setting_key TEXT PRIMARY KEY,
            setting_value TEXT NOT NULL
        )"""
    )
    return connection


def _pin_digest(pin: str, salt: bytes) -> str:
    return hashlib.pbkdf2_hmac("sha256", pin.encode("utf-8"), salt, PIN_ITERATIONS).hex()


def verify_admin_pin(pin: str) -> bool:
    with connect() as connection:
        values = dict(connection.execute(
            "SELECT setting_key, setting_value FROM settings WHERE setting_key IN ('admin_pin_salt', 'admin_pin_hash')"
        ).fetchall())
    if "admin_pin_salt" not in values or "admin_pin_hash" not in values:
        return False
    salt = bytes.fromhex(values["admin_pin_salt"])
    return secrets.compare_digest(_pin_digest(pin, salt), values["admin_pin_hash"])


def require_admin() -> bool:
    pin = os.environ.get("ATTENDANCE_ADMIN_PIN")
    if pin is None:
        pin = getpass.getpass("Admin PIN: ")
    if verify_admin_pin(pin):
        return True
    print("Admin PIN is missing or incorrect. Set it with: py main.py set-admin-pin")
    return False


def set_admin_pin() -> None:
    with connect() as connection:
        is_set = connection.execute(
            "SELECT 1 FROM settings WHERE setting_key = 'admin_pin_hash'"
        ).fetchone() is not None
    if is_set and not require_admin():
        return

    new_pin = getpass.getpass("New admin PIN (at least 4 characters): ")
    if len(new_pin) < 4:
        print("PIN must be at least 4 characters.")
        return
    if new_pin != getpass.getpass("Enter the new PIN again: "):
        print("PINs did not match. No changes were made.")
        return

    save_admin_pin(new_pin)


def save_admin_pin(new_pin: str) -> bool:
    if len(new_pin) < 4:
        return False

    salt = secrets.token_bytes(16)
    with connect() as connection:
        connection.execute(
            "INSERT OR REPLACE INTO settings(setting_key, setting_value) VALUES (?, ?)",
            ("admin_pin_salt", salt.hex()),
        )
        connection.execute(
            "INSERT OR REPLACE INTO settings(setting_key, setting_value) VALUES (?, ?)",
            ("admin_pin_hash", _pin_digest(new_pin, salt)),
        )
    print("Admin PIN saved. Store it somewhere safe; the app does not save it as plain text.")
    return True


def camera_embedding(prompt: str, samples_needed: int = 5) -> np.ndarray | None:
    camera = cv2.VideoCapture(0)
    if not camera.isOpened():
        print("Could not open the webcam. Check its connection and permissions.")
        return None

    print(prompt)
    print("Look at the camera. Press Q to cancel.")
    samples: list[np.ndarray] = []
    last_sample = 0.0
    try:
        while len(samples) < samples_needed:
            ok, frame = camera.read()
            if not ok:
                print("Could not read from the webcam.")
                return None

            rgb_frame = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
            locations = face_recognition.face_locations(rgb_frame, model="hog")
            encodings = face_recognition.face_encodings(rgb_frame, locations)
            status = f"Face samples: {len(samples)}/{samples_needed}"
            if len(encodings) == 1 and time.monotonic() - last_sample >= 0.7:
                samples.append(encodings[0])
                last_sample = time.monotonic()
                status = f"Face samples: {len(samples)}/{samples_needed}"
            elif len(encodings) > 1:
                status = "Only one person should be in view"
            elif not encodings:
                status = "No face found. Center your face in the camera"

            cv2.putText(frame, status, (20, 35), cv2.FONT_HERSHEY_SIMPLEX, 0.65, (40, 220, 120), 2)
            cv2.imshow("AI Attendance - Q to cancel", frame)
            if cv2.waitKey(1) & 0xFF == ord("q"):
                return None
    finally:
        camera.release()
        cv2.destroyAllWindows()

    average = np.mean(samples, axis=0)
    return average / np.linalg.norm(average)


def register_person(person_id: str, name: str) -> None:
    consent = input("Has this person agreed to local face-based attendance? (y/N): ").strip().lower()
    if consent != "y":
        print("Registration cancelled. Use a non-biometric attendance method instead.")
        return

    with connect() as connection:
        if connection.execute("SELECT 1 FROM people WHERE person_id = ?", (person_id,)).fetchone():
            print(f"ID {person_id} is already registered.")
            return

    embedding = camera_embedding(f"Registering {name}")
    if embedding is None:
        print("Registration cancelled.")
        return

    with connect() as connection:
        connection.execute(
            "INSERT INTO people(person_id, name, face_embedding, created_at) VALUES (?, ?, ?, ?)",
            (person_id, name, json.dumps(embedding.tolist()), datetime.now().isoformat(timespec="seconds")),
        )
    print(f"Registered {name} ({person_id}). The app stores a face embedding, not webcam images.")


def register_many_people() -> None:
    print("Batch registration started. Leave the student ID blank to finish.")
    while True:
        person_id = input("Student ID (or Enter to finish): ").strip()
        if not person_id:
            break

        name = input("Student name: ").strip()
        if not name:
            print("Name cannot be blank. Student skipped.")
            continue

        register_person(person_id, name)

    print("Batch registration finished.")


def mark_attendance(late_after: str) -> None:
    with connect() as connection:
        people = connection.execute("SELECT person_id, name, face_embedding FROM people ORDER BY name").fetchall()
    if not people:
        print("No one is registered yet. Run: python main.py register --id ID --name NAME")
        return

    known_embeddings = np.array([json.loads(person["face_embedding"]) for person in people])
    candidate_id: str | None = None
    consecutive_matches = 0
    last_match_check = 0.0
    camera = cv2.VideoCapture(0)
    if not camera.isOpened():
        print("Could not open the webcam. Check its connection and permissions.")
        return

    print("Attendance camera is ready. Press Q to cancel.")
    recognized: int | None = None
    try:
        while True:
            ok, frame = camera.read()
            if not ok:
                print("Could not read from the webcam.")
                break
            rgb_frame = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
            locations = face_recognition.face_locations(rgb_frame, model="hog")
            encodings = face_recognition.face_encodings(rgb_frame, locations)

            label = "No registered face recognized"
            if len(encodings) != 1:
                candidate_id = None
                consecutive_matches = 0
            if len(encodings) == 1:
                distances = face_recognition.face_distance(known_embeddings, encodings[0])
                best_index = int(np.argmin(distances))
                if distances[best_index] <= MATCH_THRESHOLD:
                    person = people[best_index]
                    label = f"Checking {person['name']}..."
                    current_time = time.monotonic()
                    if current_time - last_match_check >= 0.35:
                        if candidate_id == person["person_id"]:
                            consecutive_matches += 1
                        else:
                            candidate_id = person["person_id"]
                            consecutive_matches = 1
                        last_match_check = current_time
                        if consecutive_matches >= 3:
                            recognized = best_index
                            break
                else:
                    candidate_id = None
                    consecutive_matches = 0

            cv2.putText(frame, label, (20, 35), cv2.FONT_HERSHEY_SIMPLEX, 0.65, (40, 220, 120), 2)
            cv2.imshow("AI Attendance - Q to cancel", frame)
            if cv2.waitKey(1) & 0xFF == ord("q"):
                break
    finally:
        camera.release()
        cv2.destroyAllWindows()

    if recognized is None:
        print("No match confirmed. No attendance was recorded.")
        return

    person = people[recognized]
    today = date.today().isoformat()
    now = datetime.now()
    timestamp = now.isoformat(timespec="seconds")
    threshold = datetime.strptime(late_after, "%H:%M").time()
    status = "LATE" if now.time() > threshold else "PRESENT"
    with connect() as connection:
        cursor = connection.execute(
            """INSERT OR IGNORE INTO attendance
               (person_id, attendance_date, check_in, status, method, note)
               VALUES (?, ?, ?, ?, 'FACE', '')""",
            (person["person_id"], today, timestamp, status),
        )
    if cursor.rowcount:
        print(f"Attendance recorded for {person['name']} at {timestamp} ({status}).")
    else:
        print(f"{person['name']} already has attendance recorded for today.")


def manual_checkin(person_id: str, late_after: str, note: str) -> None:
    with connect() as connection:
        person = connection.execute(
            "SELECT person_id, name FROM people WHERE person_id = ?", (person_id,)
        ).fetchone()
        if person is None:
            print(f"No student found with ID {person_id}.")
            return

        now = datetime.now()
        status = "LATE" if now.time() > datetime.strptime(late_after, "%H:%M").time() else "PRESENT"
        cursor = connection.execute(
            """INSERT OR IGNORE INTO attendance
               (person_id, attendance_date, check_in, status, method, note)
               VALUES (?, ?, ?, ?, 'MANUAL', ?)""",
            (
                person["person_id"],
                date.today().isoformat(),
                now.isoformat(timespec="seconds"),
                status,
                note.strip(),
            ),
        )

    if cursor.rowcount:
        print(f"Manual attendance recorded for {person['name']} ({status}).")
    else:
        print(f"{person['name']} already has attendance recorded for today.")


def show_report(day: str, export_path: str | None) -> None:
    with connect() as connection:
        rows = connection.execute(
            """SELECT a.attendance_date, a.check_in, p.person_id, p.name,
                      a.status, a.method, a.note
               FROM attendance AS a JOIN people AS p USING (person_id)
               WHERE a.attendance_date = ? ORDER BY p.name""",
            (day,),
        ).fetchall()

    headers = ("date", "check_in", "person_id", "name", "status", "method", "note")
    if export_path:
        with open(export_path, "w", newline="", encoding="utf-8") as output:
            writer = csv.writer(output)
            writer.writerow(headers)
            writer.writerows(tuple(row[key] for key in headers) for row in rows)
        print(f"Exported {len(rows)} records to {export_path}.")
        return

    print(f"Attendance for {day}")
    if not rows:
        print("No attendance records.")
    for row in rows:
        print(
            f"{row['check_in']}  {row['person_id']}  {row['name']}  "
            f"{row['status']}  {row['method']}  {row['note']}"
        )


def show_absent_report(day: str, export_path: str | None) -> None:
    with connect() as connection:
        rows = connection.execute(
            """SELECT p.person_id, p.name
               FROM people AS p
               LEFT JOIN attendance AS a
                   ON a.person_id = p.person_id AND a.attendance_date = ?
               WHERE a.record_id IS NULL AND substr(p.created_at, 1, 10) <= ?
               ORDER BY p.name""",
            (day, day),
        ).fetchall()

    headers = ("person_id", "name", "date")
    if export_path:
        with open(export_path, "w", newline="", encoding="utf-8") as output:
            writer = csv.writer(output)
            writer.writerow(headers)
            writer.writerows((row["person_id"], row["name"], day) for row in rows)
        print(f"Exported {len(rows)} absent students to {export_path}.")
        return

    print(f"Students without attendance for {day}")
    if not rows:
        print("No absent students found (or no students are registered).")
    for row in rows:
        print(f"{row['person_id']}  {row['name']}")


def search_people(query: str) -> None:
    with connect() as connection:
        rows = connection.execute(
            """SELECT person_id, name FROM people
               WHERE person_id LIKE ? COLLATE NOCASE OR name LIKE ? COLLATE NOCASE
               ORDER BY name""",
            (f"%{query}%", f"%{query}%"),
        ).fetchall()
    if not rows:
        print(f"No student matched {query!r}.")
        return
    for row in rows:
        print(f"{row['person_id']}  {row['name']}")


def backup_database(output_path: str | None) -> None:
    if output_path:
        destination = Path(output_path)
    else:
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        destination = DATABASE.with_name(f"attendance_backup_{stamp}.db")
    if destination.resolve() == DATABASE.resolve():
        print("Choose a different path from the active attendance database.")
        return
    destination.parent.mkdir(parents=True, exist_ok=True)
    with sqlite3.connect(DATABASE) as source:
        with sqlite3.connect(destination) as backup:
            source.backup(backup)
    print(f"Database backup saved to {destination}.")


def list_people() -> None:
    with connect() as connection:
        people = connection.execute("SELECT person_id, name FROM people ORDER BY name").fetchall()
    if not people:
        print("No registered people.")
        return
    for person in people:
        print(f"{person['person_id']}  {person['name']}")


def delete_person(person_id: str) -> None:
    with connect() as connection:
        person = connection.execute("SELECT name FROM people WHERE person_id = ?", (person_id,)).fetchone()
        if person is None:
            print(f"No person found with ID {person_id}.")
            return
        confirmation = input(f"Delete {person['name']} and their attendance history? (y/N): ").strip().lower()
        if confirmation != "y":
            print("Deletion cancelled.")
            return
        connection.execute("DELETE FROM attendance WHERE person_id = ?", (person_id,))
        connection.execute("DELETE FROM people WHERE person_id = ?", (person_id,))
    print(f"Deleted {person['name']} and their attendance history.")


def main() -> None:
    parser = argparse.ArgumentParser(description="Local AI face attendance demo")
    commands = parser.add_subparsers(dest="command", required=True)
    register = commands.add_parser("register", help="Enroll a consenting person")
    register.add_argument("--id", required=True, dest="person_id")
    register.add_argument("--name", required=True)
    mark = commands.add_parser("mark", help="Recognize a registered person and record attendance")
    mark.add_argument("--late-after", default="09:00", help="check-ins after this 24-hour time are labeled late")
    manual = commands.add_parser("manual-checkin", help="Record attendance without the camera")
    manual.add_argument("--id", required=True, dest="person_id")
    manual.add_argument("--reason", required=True, dest="note", help="short reason for manual check-in")
    manual.add_argument("--late-after", default="09:00", help="check-ins after this 24-hour time are labeled late")
    commands.add_parser("people", help="List registered people")
    commands.add_parser("register-many", help="Enroll several consenting people in one session")
    delete = commands.add_parser("delete", help="Remove a person and their attendance history")
    delete.add_argument("--id", required=True, dest="person_id")
    report = commands.add_parser("report", help="View or export a day's attendance")
    report.add_argument("--date", default=date.today().isoformat())
    report.add_argument("--csv", dest="export_path")
    absent = commands.add_parser("absent", help="List registered people without attendance on a date")
    absent.add_argument("--date", default=date.today().isoformat())
    absent.add_argument("--csv", dest="export_path")
    search = commands.add_parser("search", help="Search registered people by name or ID")
    search.add_argument("query", help="part of a student's name or ID")
    backup = commands.add_parser("backup", help="Create a copy of the attendance database")
    backup.add_argument("--output", help="destination file; defaults to a timestamped backup beside the database")
    commands.add_parser("set-admin-pin", help="Set or change the admin PIN")

    args = parser.parse_args()
    if args.command == "set-admin-pin":
        set_admin_pin()
        return
    if args.command == "mark":
        try:
            datetime.strptime(args.late_after, "%H:%M")
        except ValueError:
            parser.error("--late-after must use 24-hour HH:MM format, for example 09:00")
        mark_attendance(args.late_after)
        return
    if not require_admin():
        return

    if args.command == "manual-checkin":
        try:
            datetime.strptime(args.late_after, "%H:%M")
        except ValueError:
            parser.error("--late-after must use 24-hour HH:MM format, for example 09:00")
        if not args.note.strip():
            parser.error("--reason cannot be blank")
        manual_checkin(args.person_id, args.late_after, args.note)
        return

    if args.command in ("report", "absent"):
        try:
            datetime.strptime(args.date, "%Y-%m-%d")
        except ValueError:
            parser.error("--date must use YYYY-MM-DD format")

    if args.command == "register":
        register_person(args.person_id, args.name)
    elif args.command == "register-many":
        register_many_people()
    elif args.command == "people":
        list_people()
    elif args.command == "delete":
        delete_person(args.person_id)
    elif args.command == "report":
        show_report(args.date, args.export_path)
    elif args.command == "absent":
        show_absent_report(args.date, args.export_path)
    elif args.command == "search":
        search_people(args.query)
    elif args.command == "backup":
        backup_database(args.output)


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
