"""Desktop dashboard for the local AI attendance project."""

from __future__ import annotations

import os
import subprocess
import sys
import tkinter as tk
from datetime import date, datetime
from pathlib import Path
from tkinter import filedialog, messagebox, simpledialog, ttk

from main import connect, save_admin_pin, verify_admin_pin


PROJECT_DIR = Path(__file__).resolve().parent
MAIN_SCRIPT = PROJECT_DIR / "main.py"
MONTHLY_SCRIPT = PROJECT_DIR / "monthly_report.py"

BG = "#F3F6FB"
NAVY = "#172B4D"
BLUE = "#2563EB"
TEXT = "#172B4D"
MUTED = "#68778D"
WHITE = "#FFFFFF"


class AttendanceDashboard:
    def __init__(self, root: tk.Tk, admin_pin: str) -> None:
        self.root = root
        self.admin_pin = admin_pin
        self.rows: list[dict[str, str | None]] = []
        self.search_var = tk.StringVar()

        root.title("AI Attendance System")
        root.geometry("1120x760")
        root.minsize(900, 640)
        root.configure(bg=BG)

        self._configure_style()
        self._build_ui()
        self.search_var.trace_add("write", lambda *_: self._render_rows())
        self.refresh_data()

    def _configure_style(self) -> None:
        style = ttk.Style(self.root)
        style.theme_use("clam")
        style.configure(
            "Treeview",
            background=WHITE,
            fieldbackground=WHITE,
            foreground=TEXT,
            rowheight=32,
            borderwidth=0,
            font=("Segoe UI", 10),
        )
        style.configure(
            "Treeview.Heading",
            background="#E8EEF7",
            foreground=TEXT,
            font=("Segoe UI", 10, "bold"),
            relief="flat",
        )
        style.map("Treeview", background=[("selected", "#DCE8FF")], foreground=[("selected", TEXT)])

    def _build_ui(self) -> None:
        self.root.grid_columnconfigure(1, weight=1)
        self.root.grid_rowconfigure(0, weight=1)

        sidebar = tk.Frame(self.root, bg=NAVY, width=220)
        sidebar.grid(row=0, column=0, sticky="ns")
        sidebar.grid_propagate(False)

        tk.Label(
            sidebar,
            text="AI ATTENDANCE",
            bg=NAVY,
            fg=WHITE,
            font=("Segoe UI", 15, "bold"),
            anchor="w",
        ).pack(fill="x", padx=20, pady=(26, 4))
        tk.Label(
            sidebar,
            text="Student check-in system",
            bg=NAVY,
            fg="#B8C7DD",
            font=("Segoe UI", 9),
            anchor="w",
        ).pack(fill="x", padx=20, pady=(0, 24))

        actions = [
            ("Register student", self.register_one),
            ("Register several", lambda: self.launch_main("register-many")),
            ("Mark attendance", self.mark_attendance),
            ("Manual check-in", self.manual_checkin),
            ("Daily report", lambda: self.launch_main("report")),
            ("Absent list", self.absent_report),
            ("Monthly summary", self.monthly_report),
            ("Search students", self.focus_search),
            ("Back up database", self.backup_database),
            ("Delete student", self.delete_student),
            ("Change admin PIN", self.change_admin_pin),
        ]
        for label, action in actions:
            tk.Button(
                sidebar,
                text=label,
                command=action,
                bg=NAVY,
                fg=WHITE,
                activebackground="#2B4265",
                activeforeground=WHITE,
                relief="flat",
                bd=0,
                anchor="w",
                padx=20,
                pady=10,
                font=("Segoe UI", 10),
                cursor="hand2",
            ).pack(fill="x")

        content = tk.Frame(self.root, bg=BG)
        content.grid(row=0, column=1, sticky="nsew", padx=28, pady=24)
        content.grid_columnconfigure(0, weight=1)
        content.grid_rowconfigure(3, weight=1)

        header = tk.Frame(content, bg=BG)
        header.grid(row=0, column=0, sticky="ew", pady=(0, 20))
        header.grid_columnconfigure(0, weight=1)
        tk.Label(
            header,
            text="Attendance dashboard",
            bg=BG,
            fg=TEXT,
            font=("Segoe UI", 22, "bold"),
        ).grid(row=0, column=0, sticky="w")
        tk.Label(
            header,
            text=date.today().strftime("%A, %B %d, %Y"),
            bg=BG,
            fg=MUTED,
            font=("Segoe UI", 10),
        ).grid(row=1, column=0, sticky="w", pady=(3, 0))
        tk.Button(
            header,
            text="Refresh",
            command=self.refresh_data,
            bg=BLUE,
            fg=WHITE,
            activebackground="#1D4ED8",
            activeforeground=WHITE,
            relief="flat",
            padx=18,
            pady=8,
            font=("Segoe UI", 10, "bold"),
            cursor="hand2",
        ).grid(row=0, column=1, rowspan=2, sticky="e")

        cards = tk.Frame(content, bg=BG)
        cards.grid(row=1, column=0, sticky="ew", pady=(0, 20))
        for column in range(4):
            cards.grid_columnconfigure(column, weight=1, uniform="cards")
        self.card_values: dict[str, tk.Label] = {}
        card_specs = [
            ("Students", "total", BLUE),
            ("Present", "present", "#16845B"),
            ("Late", "late", "#D97706"),
            ("Absent", "absent", "#64748B"),
        ]
        for column, (label, key, color) in enumerate(card_specs):
            card = tk.Frame(cards, bg=WHITE, padx=16, pady=14, highlightthickness=1, highlightbackground="#E4EAF2")
            card.grid(row=0, column=column, sticky="nsew", padx=(0 if column == 0 else 8, 0 if column == 3 else 8))
            tk.Label(card, text=label, bg=WHITE, fg=MUTED, font=("Segoe UI", 10)).pack(anchor="w")
            value = tk.Label(card, text="0", bg=WHITE, fg=color, font=("Segoe UI", 24, "bold"))
            value.pack(anchor="w", pady=(6, 0))
            self.card_values[key] = value

        table_panel = tk.Frame(content, bg=WHITE, padx=18, pady=16, highlightthickness=1, highlightbackground="#E4EAF2")
        table_panel.grid(row=3, column=0, sticky="nsew")
        table_panel.grid_rowconfigure(1, weight=1)
        table_panel.grid_columnconfigure(0, weight=1)

        table_header = tk.Frame(table_panel, bg=WHITE)
        table_header.grid(row=0, column=0, sticky="ew", pady=(0, 12))
        table_header.grid_columnconfigure(0, weight=1)
        tk.Label(
            table_header,
            text="Today's student attendance",
            bg=WHITE,
            fg=TEXT,
            font=("Segoe UI", 14, "bold"),
        ).grid(row=0, column=0, sticky="w")

        search_box = tk.Frame(table_header, bg=WHITE)
        search_box.grid(row=0, column=1, sticky="e")
        tk.Label(search_box, text="Search", bg=WHITE, fg=MUTED, font=("Segoe UI", 9)).pack(side="left", padx=(0, 8))
        self.search_entry = ttk.Entry(search_box, textvariable=self.search_var, width=26)
        self.search_entry.pack(side="left")

        table_frame = tk.Frame(table_panel, bg=WHITE)
        table_frame.grid(row=1, column=0, sticky="nsew")
        table_frame.grid_rowconfigure(0, weight=1)
        table_frame.grid_columnconfigure(0, weight=1)
        columns = ("person_id", "name", "check_in", "status", "method")
        self.tree = ttk.Treeview(table_frame, columns=columns, show="headings")
        self.tree.heading("person_id", text="Student ID")
        self.tree.heading("name", text="Student name")
        self.tree.heading("check_in", text="Check-in time")
        self.tree.heading("status", text="Status")
        self.tree.heading("method", text="Method")
        self.tree.column("person_id", width=130, anchor="w")
        self.tree.column("name", width=300, anchor="w")
        self.tree.column("check_in", width=180, anchor="w")
        self.tree.column("status", width=120, anchor="center")
        self.tree.column("method", width=110, anchor="center")
        self.tree.tag_configure("PRESENT", foreground="#16845B")
        self.tree.tag_configure("LATE", foreground="#B45309")
        self.tree.tag_configure("ABSENT", foreground="#64748B")
        self.tree.grid(row=0, column=0, sticky="nsew")
        scrollbar = ttk.Scrollbar(table_frame, orient="vertical", command=self.tree.yview)
        scrollbar.grid(row=0, column=1, sticky="ns")
        self.tree.configure(yscrollcommand=scrollbar.set)

        self.status_label = tk.Label(content, text="Ready", bg=BG, fg=MUTED, font=("Segoe UI", 9), anchor="w")
        self.status_label.grid(row=4, column=0, sticky="ew", pady=(10, 0))

    def refresh_data(self) -> None:
        today = date.today().isoformat()
        try:
            with connect() as connection:
                rows = connection.execute(
                    """SELECT p.person_id, p.name, a.check_in,
                              COALESCE(a.status, 'ABSENT') AS status,
                              a.method
                       FROM people AS p
                       LEFT JOIN attendance AS a
                           ON a.person_id = p.person_id AND a.attendance_date = ?
                       WHERE substr(p.created_at, 1, 10) <= ?
                       ORDER BY p.name COLLATE NOCASE""",
                    (today, today),
                ).fetchall()
            self.rows = [dict(row) for row in rows]
            self.card_values["total"].configure(text=str(len(self.rows)))
            self.card_values["present"].configure(
                text=str(sum(row["status"] in ("PRESENT", "LATE") for row in self.rows))
            )
            self.card_values["late"].configure(text=str(sum(row["status"] == "LATE" for row in self.rows)))
            self.card_values["absent"].configure(text=str(sum(row["status"] == "ABSENT" for row in self.rows)))
            self._render_rows()
            self.status_label.configure(
                text=f"Updated at {datetime.now().strftime('%H:%M:%S')} — press Refresh after recording attendance."
            )
        except Exception as error:
            messagebox.showerror("Could not load attendance", str(error), parent=self.root)

    def _render_rows(self) -> None:
        if not hasattr(self, "tree"):
            return
        for item in self.tree.get_children():
            self.tree.delete(item)

        query = self.search_var.get().strip().casefold()
        visible_rows = [
            row for row in self.rows
            if not query
            or query in str(row["person_id"]).casefold()
            or query in str(row["name"]).casefold()
        ]
        for row in visible_rows:
            check_in = row["check_in"]
            time_text = str(check_in).replace("T", " ") if check_in else "—"
            status = str(row["status"])
            method = str(row["method"]) if row["method"] else "—"
            self.tree.insert(
                "",
                "end",
                values=(row["person_id"], row["name"], time_text, status.title(), method.title()),
                tags=(status,),
            )
        if not visible_rows:
            self.status_label.configure(text="No matching students. Register a student or change the search.")

    def focus_search(self) -> None:
        self.search_entry.focus_set()

    def _launch(self, script: Path, *arguments: str) -> None:
        environment = os.environ.copy()
        environment["ATTENDANCE_ADMIN_PIN"] = self.admin_pin
        environment["ATTENDANCE_PAUSE"] = "1"
        creation_flags = getattr(subprocess, "CREATE_NEW_CONSOLE", 0)
        try:
            subprocess.Popen(
                [sys.executable, str(script), *arguments],
                cwd=PROJECT_DIR,
                env=environment,
                creationflags=creation_flags,
            )
            self.status_label.configure(text="Task opened in a terminal window. Refresh the dashboard when it finishes.")
        except OSError as error:
            messagebox.showerror("Could not start task", str(error), parent=self.root)

    def launch_main(self, *arguments: str) -> None:
        self._launch(MAIN_SCRIPT, *arguments)

    def register_one(self) -> None:
        person_id = simpledialog.askstring("Register student", "Student ID:", parent=self.root)
        if not person_id:
            return
        name = simpledialog.askstring("Register student", "Student name:", parent=self.root)
        if name:
            self.launch_main("register", "--id", person_id.strip(), "--name", name.strip())

    def mark_attendance(self) -> None:
        threshold = simpledialog.askstring(
            "Late check-in time",
            "Check-ins after this time are labeled LATE (24-hour HH:MM):",
            initialvalue="09:00",
            parent=self.root,
        )
        if threshold:
            self.launch_main("mark", "--late-after", threshold.strip())

    def manual_checkin(self) -> None:
        person_id = simpledialog.askstring("Manual check-in", "Student ID:", parent=self.root)
        if not person_id:
            return
        reason = simpledialog.askstring(
            "Manual check-in", "Why is the camera check being skipped?", parent=self.root
        )
        if not reason or not reason.strip():
            return
        threshold = simpledialog.askstring(
            "Late check-in time",
            "Check-ins after this time are labeled LATE (24-hour HH:MM):",
            initialvalue="09:00",
            parent=self.root,
        )
        if threshold:
            self.launch_main(
                "manual-checkin",
                "--id",
                person_id.strip(),
                "--reason",
                reason.strip(),
                "--late-after",
                threshold.strip(),
            )

    def absent_report(self) -> None:
        day = simpledialog.askstring(
            "Absent list",
            "Date (YYYY-MM-DD):",
            initialvalue=date.today().isoformat(),
            parent=self.root,
        )
        if day:
            self.launch_main("absent", "--date", day.strip())

    def monthly_report(self) -> None:
        month = simpledialog.askstring(
            "Monthly summary",
            "Month (YYYY-MM):",
            initialvalue=date.today().strftime("%Y-%m"),
            parent=self.root,
        )
        if month:
            self._launch(MONTHLY_SCRIPT, "--month", month.strip())

    def backup_database(self) -> None:
        output_path = filedialog.asksaveasfilename(
            parent=self.root,
            title="Save attendance database backup",
            defaultextension=".db",
            initialfile=f"attendance_backup_{date.today().isoformat()}.db",
            filetypes=[("SQLite database", "*.db"), ("All files", "*.*")],
        )
        if output_path:
            self.launch_main("backup", "--output", output_path)

    def delete_student(self) -> None:
        person_id = simpledialog.askstring("Delete student", "Student ID:", parent=self.root)
        if person_id:
            self.launch_main("delete", "--id", person_id.strip())

    def change_admin_pin(self) -> None:
        new_pin = simpledialog.askstring(
            "Change admin PIN", "New PIN (at least 4 characters):", show="*", parent=self.root
        )
        if not new_pin:
            return
        if len(new_pin) < 4:
            messagebox.showerror("Invalid PIN", "Use at least 4 characters.", parent=self.root)
            return
        confirmation = simpledialog.askstring(
            "Change admin PIN", "Enter the new PIN again:", show="*", parent=self.root
        )
        if new_pin != confirmation:
            messagebox.showerror("PIN mismatch", "The PINs did not match.", parent=self.root)
            return
        if save_admin_pin(new_pin):
            self.admin_pin = new_pin
            messagebox.showinfo("PIN changed", "The admin PIN was changed.", parent=self.root)


def main() -> None:
    root = tk.Tk()
    root.withdraw()
    admin_pin = simpledialog.askstring("Admin login", "Enter the admin PIN:", show="*", parent=root)
    if not admin_pin:
        root.destroy()
        return
    if not verify_admin_pin(admin_pin):
        messagebox.showerror(
            "Login failed",
            "The PIN is incorrect or has not been set. First run: py main.py set-admin-pin",
            parent=root,
        )
        root.destroy()
        return
    root.deiconify()
    AttendanceDashboard(root, admin_pin)
    root.mainloop()


if __name__ == "__main__":
    main()
