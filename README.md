# Python AI Attendance System

A small, local attendance project that uses a webcam to match a consenting, enrolled face and record one check-in per person per day. It stores face embeddings and attendance times in SQLite. Webcam frames are processed in memory and are not saved.

## Requirements

- Python 3.10 or newer
- A webcam
- `face-recognition` and its `dlib` dependency. The library does not officially support Windows, and installing `dlib` can require CMake and a C++ build toolchain. Check the [library installation guide](https://github.com/ageitgey/face_recognition/blob/master/docs/installation.rst) before setup.

## Setup

```powershell
py -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
```

On macOS or Linux, activate with `source .venv/bin/activate`.

## Use

Set an admin PIN first. The PIN protects enrollment and student records. You will enter it when using admin commands:

```powershell
py main.py set-admin-pin
```

Register one student after getting their consent, or enroll several in one session. Every student must agree and take an individual turn at the webcam:

```powershell
py main.py register --id S001 --name "Sam Lee"
py main.py register-many
```

Start the camera and mark attendance. Check-ins after 9:00 AM are labeled late by default; change the time as needed:

```powershell
py main.py mark
py main.py mark --late-after 09:30
py main.py manual-checkin --id S001 --reason "camera unavailable"
```

Open the desktop menu:

```powershell
py dashboard.py
```

Reports and other admin commands:

```powershell
py main.py report
py main.py absent --date 2026-12-18
py main.py search Santosh
py main.py people
py main.py backup
py main.py delete --id S001
py monthly_report.py --month 2026-12
```

Use `manual-checkin` when the camera is unavailable. It requires the admin PIN and a short reason, and the report marks the record as `MANUAL`. Add `--csv filename.csv` to the daily or absent report to export it. Add `--csv filename.csv` to `monthly_report.py` to export the monthly attendance counts. Press `Q` in the camera window to cancel. The database file `attendance.db` is created beside `main.py` on first use.

## Project notes

- Attendance is recorded once per person per calendar day.
- Face matching is a classroom/demo feature. Lighting, camera quality, pose, and the threshold affect results. Keep a manual check-in option available and review matches before using attendance records for consequential decisions.
- Get informed consent, limit access to `attendance.db`, and delete a person's record when they leave. The database contains biometric embeddings and attendance history.
- The admin PIN is a local convenience gate. It is stored as a salted hash, but it does not encrypt the database file.
