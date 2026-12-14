"""Self-contained, accessible HTML report; no active scripts or network assets."""
from html import escape
import json
from .models import Report

OUTCOMES = {
    "pass": ("PASS", "All configured requirements and scope checks passed."),
    "fail": ("FAIL", "Review the failed requirements or protected/scope changes below."),
    "unverified": ("UNVERIFIED", "Required runtime evidence is missing. Do not treat this as a pass."),
}


def safe(value: object) -> str:
    return escape(str(value).encode("utf-8", "backslashreplace").decode("utf-8"), quote=True)


def state(value: str) -> str:
    label, _ = OUTCOMES[value]
    return f'<span class="status {safe(value)}">{label}</span>'


def evidence_cell(evidence: str | dict[str, object]) -> str:
    if isinstance(evidence, str):
        return safe(evidence)
    detail = evidence.get("path") or evidence.get("check") or "Evidence"
    payload = json.dumps(evidence, indent=2, ensure_ascii=True, sort_keys=True)
    return (f'<details><summary>{safe(detail)}</summary>'
            f'<pre>{safe(payload)}</pre></details>')


def render(report: Report) -> str:
    verdict = report["verdict"]
    _, explanation = OUTCOMES[verdict]
    counts = {key: sum(r["status"] == key for r in report["requirements"]) for key in OUTCOMES}
    rows = "".join(
        f'<tr><th scope="row">{safe(r["id"])}</th><td>{safe(r["kind"])}</td>'
        f'<td>{state(r["status"])}</td><td>{evidence_cell(r["evidence"])}</td></tr>'
        for r in sorted(report["requirements"], key=lambda r: r["status"] == "pass")
    )
    findings = "".join(
        f'<li><strong>{safe(r["code"])}</strong><code>{safe(r["path"])}</code></li>'
        for r in report["findings"]
    ) or '<li class="muted">No scope or protection findings.</li>'
    changed = "".join(f"<li><code>{safe(p)}</code></li>" for p in report["changed_paths"]) or "<li>None</li>"
    limitations = "".join(f"<li>{safe(x)}</li>" for x in report["limitations"])
    metrics = "".join(f'<div class="metric"><span>{label}</span><strong>{number}</strong></div>'
                      for label, number in (("Passed", counts["pass"]), ("Failed", counts["fail"]),
                                            ("Unverified", counts["unverified"]),
                                            ("Findings", len(report["findings"]))))
    return f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'; base-uri 'none'; form-action 'none'">
<title>AI Change Verifier report</title><style>
:root{{color-scheme:light dark;--bg:#f5f7fa;--panel:#fff;--ink:#152237;--muted:#536275;--line:#d9e1ea;--green:#136342;--green-bg:#e7f5ed;--red:#a12639;--red-bg:#fcebed;--amber:#84530b;--amber-bg:#fff3d9;font:15px/1.6 system-ui,sans-serif}}
@media(prefers-color-scheme:dark){{:root{{--bg:#111821;--panel:#192431;--ink:#eaf0f6;--muted:#b1bdca;--line:#3b4a5b;--green:#99e3b9;--green-bg:#214333;--red:#ffafba;--red-bg:#4b2834;--amber:#ffdb8b;--amber-bg:#483b20}}}}
*{{box-sizing:border-box}} body{{background:var(--bg);color:var(--ink);max-width:1100px;margin:0 auto;padding:32px 24px}}
h1,h2,p{{margin:0}} h1{{font-size:clamp(1.55rem,4vw,2rem);line-height:1.25;letter-spacing:-.035em}} h2{{font-size:1.08rem;margin-bottom:14px}}
.eyebrow{{font-size:.75rem;text-transform:uppercase;letter-spacing:.12em;color:var(--muted);font-weight:700;margin-bottom:8px}}
header{{display:flex;justify-content:space-between;align-items:flex-start;gap:16px;flex-wrap:wrap;margin-bottom:24px}}
.panel{{background:var(--panel);border:1px solid var(--line);border-radius:14px;padding:22px;margin-bottom:16px}}
.hero p{{color:var(--muted);margin-top:8px}} .status{{display:inline-block;padding:3px 10px;border-radius:6px;font-size:.78rem;font-weight:750;letter-spacing:.03em;white-space:nowrap}}
.pass{{color:var(--green);background:var(--green-bg)}} .fail{{color:var(--red);background:var(--red-bg)}} .unverified{{color:var(--amber);background:var(--amber-bg)}}
.summary{{display:grid;grid-template-columns:repeat(auto-fit,minmax(125px,1fr));gap:10px;margin-top:18px}}
.metric{{border:1px solid var(--line);border-radius:9px;padding:12px 14px}} .metric span{{font-size:.82rem;color:var(--muted)}} .metric strong{{display:block;font-size:1.8rem;font-variant-numeric:tabular-nums;line-height:1.25;margin-top:4px}}
.muted{{color:var(--muted)}} .scroll{{overflow-x:auto}} table{{width:100%;border-collapse:collapse;text-align:left;min-width:560px}}
th,td{{padding:11px 10px;border-bottom:1px solid var(--line);vertical-align:top}} thead th{{font-size:.75rem;text-transform:uppercase;letter-spacing:.06em;color:var(--muted)}} tbody tr:last-child td,tbody tr:last-child th{{border-bottom:0}}
code,pre{{font-family:ui-monospace,SFMono-Regular,Consolas,monospace;font-size:.82rem;overflow-wrap:anywhere;white-space:pre-wrap}} pre{{margin:8px 0 0;padding:10px;border:1px solid var(--line);border-radius:8px}}
summary{{cursor:pointer;overflow-wrap:anywhere}} summary:focus-visible{{outline:2px solid currentColor;outline-offset:3px}}
ul{{margin:0;padding-left:20px}} li+li{{margin-top:6px}} .findings li code{{display:block;margin-top:2px}} dl{{display:grid;grid-template-columns:110px 1fr;gap:8px 12px;margin:0}} dt{{font-weight:650;color:var(--muted)}} dd{{margin:0;min-width:0}}
footer{{color:var(--muted);font-size:.8rem;padding:8px 2px}} @media(max-width:580px){{body{{padding:20px 12px}}.panel{{padding:15px}}dl{{grid-template-columns:1fr;gap:4px}}dd{{margin-bottom:8px}}}}
@media print{{body{{background:white;color:black;max-width:none;padding:0}}.panel{{break-inside:avoid}}}}
</style></head><body>
<header><div><div class="eyebrow">Committed change verification</div><h1>AI Change Verifier</h1></div>{state(verdict)}</header>
<main><section class="panel hero"><h2>Verification summary</h2><p>{safe(explanation)}</p><div class="summary">{metrics}</div></section>
<section class="panel findings"><h2>Scope &amp; protection findings</h2><ul>{findings}</ul></section>
<section class="panel"><h2>Requirements</h2><div class="scroll"><table><thead><tr>
<th scope="col">ID</th><th scope="col">Kind</th><th scope="col">Status</th><th scope="col">Evidence (expand)</th>
</tr></thead><tbody>{rows}</tbody></table></div></section>
<section class="panel"><h2>Change identity</h2><dl>
<dt>Baseline</dt><dd><code>{safe(report["base"])}</code></dd>
<dt>Candidate</dt><dd><code>{safe(report["head"])}</code></dd>
<dt>Contract digest</dt><dd><code>{safe(report["contract_sha256"])}</code></dd>
</dl></section>
<section class="panel"><h2>Changed paths ({len(report["changed_paths"])})</h2><ul>{changed}</ul></section>
<section class="panel"><h2>Trust &amp; limitations</h2><ul>{limitations}</ul></section>
</main><footer>Offline report · Only committed snapshots are inspected · Review the configured contract and evidence before merging.</footer></body></html>
"""
