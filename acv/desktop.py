"""Read-only desktop verification; Tk is optional and imported on launch."""
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
import json
from pathlib import Path

from .html_report import render
from .verifier import verify


@dataclass(frozen=True)
class Request:
    repo: str
    base: str
    head: str = "HEAD"
    contract: str = ".acv.json"
    evidence: str = ""
    digest: str = ""

    def run(self):
        if not self.repo.strip() or not self.base.strip():
            raise ValueError("Repository and approved baseline are required.")
        return verify(self.repo, self.base, self.head, self.contract,
                      evidence_path=self.evidence or None, evidence_sha256=self.digest or None)


def summary(report):
    counts = {state: sum(r["status"] == state for r in report["requirements"])
              for state in ("pass", "fail", "unverified")}
    return (f'{report["verdict"].upper()}  |  {counts["pass"]} passed  |  '
            f'{counts["fail"]} failed  |  {counts["unverified"]} unverified  |  '
            f'{len(report["findings"])} scope/protection findings')


def export(report, path, kind):
    if kind == "html":
        content = render(report)
    elif kind == "json":
        content = json.dumps(report, sort_keys=True, indent=2, ensure_ascii=True) + "\n"
    else:
        raise ValueError("unsupported report format")
    with Path(path).open("x", encoding="utf-8") as stream:
        stream.write(content)


def main():
    import tkinter as tk
    from tkinter import ttk, filedialog, messagebox

    root = tk.Tk()
    root.title("AI Change Verifier")
    root.geometry("1000x720")
    root.minsize(760, 580)
    root.columnconfigure(0, weight=1)
    root.rowconfigure(0, weight=1)
    frame = ttk.Frame(root, padding=24)
    frame.grid(sticky="nsew")
    frame.columnconfigure(1, weight=1)
    frame.rowconfigure(9, weight=1)
    ttk.Label(frame, text="AI Change Verifier", font=("TkDefaultFont", 20, "bold")).grid(row=0, column=0, columnspan=3, sticky="w", pady=(0, 14))
    fields = {}
    controls = []
    definitions = (("repo", "Repository", ""), ("base", "Approved baseline", ""),
                   ("head", "Candidate commit", "HEAD"), ("contract", "Contract path", ".acv.json"),
                   ("evidence", "Evidence JSON (optional)", ""), ("digest", "Trusted SHA-256", ""))
    for row, (key, label, value) in enumerate(definitions, 1):
        ttk.Label(frame, text=label).grid(row=row, column=0, sticky="w", padx=(0, 12), pady=5)
        var = fields[key] = tk.StringVar(value=value)
        entry = ttk.Entry(frame, textvariable=var)
        entry.grid(row=row, column=1, sticky="ew", pady=5)
        controls.append(entry)
        if key in ("repo", "evidence"):
            def browse(k=key, v=var):
                selected = filedialog.askdirectory() if k == "repo" else filedialog.askopenfilename(filetypes=[("JSON", "*.json")])
                if selected:
                    v.set(selected)
            button = ttk.Button(frame, text="Browse", command=browse)
            button.grid(row=row, column=2, padx=(8, 0))
            controls.append(button)

    status = tk.StringVar(value="Select a repository and an independently approved baseline.")
    ttk.Label(frame, textvariable=status, wraplength=850).grid(row=8, column=0, columnspan=3, sticky="w", pady=10)
    tree_frame = ttk.Frame(frame)
    tree_frame.grid(row=9, column=0, columnspan=3, sticky="nsew")
    tree_frame.columnconfigure(0, weight=1)
    tree_frame.rowconfigure(0, weight=1)
    table = ttk.Treeview(tree_frame, columns=("type", "status", "detail"), show="headings")
    for col, label, width in (("type", "Check / finding", 230), ("status", "Status", 100), ("detail", "Evidence / path", 500)):
        table.heading(col, text=label)
        table.column(col, width=width, stretch=col != "status")
    table.grid(sticky="nsew")
    scrollbar = ttk.Scrollbar(tree_frame, orient="vertical", command=table.yview)
    scrollbar.grid(row=0, column=1, sticky="ns")
    table.configure(yscrollcommand=scrollbar.set)
    executor = ThreadPoolExecutor(max_workers=1)
    current = None
    busy = False

    def set_busy(value):
        nonlocal busy
        busy = value
        for control in controls:
            control.configure(state="disabled" if value else "normal")
        for button in exports:
            button.configure(state="normal" if current is not None and not value else "disabled")

    def finish(future):
        nonlocal current
        if not future.done():
            root.after(60, lambda: finish(future))
            return
        try:
            current = future.result()
            status.set(summary(current))
            for result in current["requirements"]:
                table.insert("", "end", values=(result["id"], result["status"], json.dumps(result["evidence"], ensure_ascii=True)))
            for finding in current["findings"]:
                table.insert("", "end", values=(finding["code"], "fail", finding["path"]))
        except Exception as exc:
            status.set("Verification could not complete.")
            messagebox.showerror("Verification error", str(exc))
        finally:
            set_busy(False)

    def start():
        nonlocal current
        current = None
        table.delete(*table.get_children())
        request = Request(**{key: value.get() for key, value in fields.items()})
        status.set("Verifying committed snapshots…")
        set_busy(True)
        future = executor.submit(request.run)
        root.after(60, lambda: finish(future))

    def save(kind):
        if current is None:
            return
        path = filedialog.asksaveasfilename(defaultextension="." + kind,
                                           filetypes=[(kind.upper(), "*." + kind)])
        if path:
            try:
                export(current, path, kind)
            except (OSError, ValueError) as exc:
                messagebox.showerror("Export error", str(exc))

    actions = ttk.Frame(frame)
    actions.grid(row=7, column=0, columnspan=3, sticky="ew", pady=(12, 0))
    run = ttk.Button(actions, text="Verify", command=start)
    run.pack(side="left")
    controls.append(run)
    exports = []
    for kind in ("json", "html"):
        button = ttk.Button(actions, text="Export " + kind.upper(), command=lambda k=kind: save(k), state="disabled")
        button.pack(side="right", padx=(8, 0))
        exports.append(button)

    def close():
        if busy:
            messagebox.showinfo("Verification running", "Wait for the current read-only check to finish.")
            return
        executor.shutdown(wait=False)
        root.destroy()
    root.protocol("WM_DELETE_WINDOW", close)
    root.mainloop()
    return 0
