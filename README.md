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

Register a person after getting their consent:

```bash
python main.py register --id S001 --name "Sam Lee"
```

Start the camera and mark attendance:

```bash
python main.py mark
```

View today's report, list enrolled people, or export a date to CSV:

```bash
python main.py report
python main.py people
python main.py report --date 2026-12-15 --csv attendance.csv
python main.py delete --id S001
```

Press `Q` in the camera window to cancel. The database file `attendance.db` is created beside `main.py` on first use.

## Project notes

- Attendance is recorded once per person per calendar day.
- Face matching is a classroom/demo feature. Lighting, camera quality, pose, and the threshold affect results. Keep a manual check-in option available and review matches before using attendance records for consequential decisions.
- Get informed consent, limit access to `attendance.db`, and delete a person's record when they leave. The database contains biometric embeddings and attendance history.
