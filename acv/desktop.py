"""Read-only desktop verification; Tk is optional and imported on launch."""
from __future__ import annotations

from concurrent.futures import Future, ThreadPoolExecutor
from functools import partial
from typing import TYPE_CHECKING
from dataclasses import dataclass
import json
from pathlib import Path

from .html_report import render
from .verifier import verify
from .models import PathValue, Report

if TYPE_CHECKING:
    import tkinter as tk
    from tkinter import ttk


@dataclass(frozen=True)
class Request:
    repo: str
    base: str
    head: str = "HEAD"
    contract: str = ".acv.json"
    evidence: str = ""
    digest: str = ""

    def run(self) -> Report:
        if not self.repo.strip() or not self.base.strip():
            raise ValueError("Repository and approved baseline are required.")
        return verify(self.repo, self.base, self.head, self.contract,
                      evidence_path=self.evidence or None, evidence_sha256=self.digest or None)


def summary(report: Report) -> str:
    counts = {state: sum(r["status"] == state for r in report["requirements"])
              for state in ("pass", "fail", "unverified")}
    return (f'{report["verdict"].upper()}  |  {counts["pass"]} passed  |  '
            f'{counts["fail"]} failed  |  {counts["unverified"]} unverified  |  '
            f'{len(report["findings"])} scope/protection findings')


def export(report: Report, path: PathValue, kind: str) -> None:
    if kind == "html":
        content = render(report)
    elif kind == "json":
        content = json.dumps(report, sort_keys=True, indent=2, ensure_ascii=True) + "\n"
    else:
        raise ValueError("unsupported report format")
    with Path(path).open("x", encoding="utf-8") as stream:
        stream.write(content)


class DesktopApp:
    """Native window; expensive repository checks run off the UI thread."""

    MAX_VISIBLE = 500

    def __init__(self, root: tk.Tk) -> None:
        import tkinter as tk
        from tkinter import ttk, filedialog, messagebox

        self.root = root
        self.dialog = filedialog
        self.messagebox = messagebox
        self.executor = ThreadPoolExecutor(max_workers=1)
        self.current: Report | None = None
        self.busy = False
        self.fields: dict[str, tk.StringVar] = {}
        self.controls: list[ttk.Entry | ttk.Button] = []
        self.exports: list[ttk.Button] = []
        root.title("AI Change Verifier")
        root.geometry("1000x720")
        root.minsize(760, 580)
        root.columnconfigure(0, weight=1)
        root.rowconfigure(0, weight=1)
        frame = ttk.Frame(root, padding=24)
        frame.grid(sticky="nsew")
        frame.columnconfigure(1, weight=1)
        frame.rowconfigure(9, weight=1)
        ttk.Label(frame, text="AI Change Verifier",
                  font=("TkDefaultFont", 20, "bold")).grid(
                      row=0, column=0, columnspan=3, sticky="w", pady=(0, 14))
        definitions = (("repo", "Repository", ""), ("base", "Approved baseline", ""),
                       ("head", "Candidate commit", "HEAD"), ("contract", "Contract path", ".acv.json"),
                       ("evidence", "Evidence JSON (optional)", ""), ("digest", "Trusted SHA-256", ""))
        for row, (key, label, value) in enumerate(definitions, 1):
            ttk.Label(frame, text=label).grid(row=row, column=0, sticky="w", padx=(0, 12), pady=5)
            var = self.fields[key] = tk.StringVar(value=value)
            entry = ttk.Entry(frame, textvariable=var)
            entry.grid(row=row, column=1, sticky="ew", pady=5)
            self.controls.append(entry)
            if key in ("repo", "evidence"):
                button = ttk.Button(frame, text="Browse", command=partial(self.browse, key))
                button.grid(row=row, column=2, padx=(8, 0))
                self.controls.append(button)
        self.status = tk.StringVar(value="Select a repository and an independently approved baseline.")
        ttk.Label(frame, textvariable=self.status, wraplength=850).grid(
            row=8, column=0, columnspan=3, sticky="w", pady=10)
        tree_frame = ttk.Frame(frame)
        tree_frame.grid(row=9, column=0, columnspan=3, sticky="nsew")
        tree_frame.columnconfigure(0, weight=1)
        tree_frame.rowconfigure(0, weight=1)
        self.table = ttk.Treeview(tree_frame, columns=("type", "status", "detail"), show="headings")
        for col, label, width in (("type", "Check / finding", 230), ("status", "Status", 100),
                                  ("detail", "Evidence / path", 500)):
            self.table.heading(col, text=label)
            self.table.column(col, width=width, stretch=col != "status")
        self.table.grid(sticky="nsew")
        scrollbar = ttk.Scrollbar(tree_frame, orient="vertical", command=self.table.yview)
        scrollbar.grid(row=0, column=1, sticky="ns")
        self.table.configure(yscrollcommand=scrollbar.set)
        actions = ttk.Frame(frame)
        actions.grid(row=7, column=0, columnspan=3, sticky="ew", pady=(12, 0))
        self.run_button = ttk.Button(actions, text="Verify", command=self.start)
        self.run_button.pack(side="left")
        self.controls.append(self.run_button)
        for kind in ("json", "html"):
            button = ttk.Button(actions, text="Export " + kind.upper(),
                                command=partial(self.save, kind), state="disabled")
            button.pack(side="right", padx=(8, 0))
            self.exports.append(button)
        root.protocol("WM_DELETE_WINDOW", self.close)

    def browse(self, key: str) -> None:
        selected = (self.dialog.askdirectory() if key == "repo" else
                    self.dialog.askopenfilename(filetypes=[("JSON", "*.json")]))
        if selected:
            self.fields[key].set(selected)

    def set_busy(self, value: bool) -> None:
        self.busy = value
        for control in self.controls:
            control.configure(state="disabled" if value else "normal")
        for button in self.exports:
            button.configure(state="normal" if self.current is not None and not value else "disabled")

    def start(self) -> None:
        if self.busy:
            return
        self.current = None
        children = self.table.get_children()
        if children:
            self.table.delete(*children)
        request = Request(repo=self.fields['repo'].get(), base=self.fields['base'].get(),
                          head=self.fields['head'].get(), contract=self.fields['contract'].get(),
                          evidence=self.fields['evidence'].get(), digest=self.fields['digest'].get())
        self.status.set("Verifying committed snapshots…")
        self.set_busy(True)
        future = self.executor.submit(request.run)
        self.root.after(60, lambda: self.finish(future))

    def finish(self, future: Future[Report]) -> None:
        if not future.done():
            self.root.after(60, lambda: self.finish(future))
            return
        try:
            self.current = future.result()
            report = self.current
            findings = [(r["code"], "fail", r["path"]) for r in report["findings"]]
            requirements = [(r["id"], r["status"], json.dumps(r["evidence"], ensure_ascii=True))
                            for r in report["requirements"]]
            rows = findings + sorted(requirements, key=lambda r: r[1] == "pass")
            for row in rows[:self.MAX_VISIBLE]:
                self.table.insert("", "end", values=row)
            extra = f" | Showing {self.MAX_VISIBLE}/{len(rows)} rows; export for all." if len(rows) > self.MAX_VISIBLE else ""
            self.status.set(summary(report) + extra)
        except Exception as exc:
            self.current = None
            self.status.set("Verification could not complete.")
            self.messagebox.showerror("Verification error", str(exc))
        finally:
            self.set_busy(False)

    def save(self, kind: str) -> None:
        if self.current is None:
            return
        path = self.dialog.asksaveasfilename(defaultextension="." + kind,
                                             filetypes=[(kind.upper(), "*." + kind)])
        if path:
            try:
                export(self.current, path, kind)
            except (OSError, ValueError) as exc:
                self.messagebox.showerror("Export error", str(exc))

    def close(self) -> None:
        if self.busy:
            self.messagebox.showinfo("Verification running", "The current read-only check is still running.")
            return
        self.executor.shutdown(wait=False)
        self.root.destroy()


def main() -> int:
    import sys
    import tkinter as tk

    try:
        root = tk.Tk()
    except tk.TclError as exc:
        print(f"acv desktop: {exc}", file=sys.stderr)
        return 3
    DesktopApp(root)
    root.mainloop()
    return 0
