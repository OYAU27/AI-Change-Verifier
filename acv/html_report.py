"""Self-contained, accessible HTML report; no JavaScript or network assets."""
from html import escape
import json


def safe(value):
    return escape(str(value).encode("utf-8", "backslashreplace").decode("utf-8"), quote=True)


def render(report):
    verdict = report["verdict"]
    counts = {state: sum(r["status"] == state for r in report["requirements"])
              for state in ("pass", "fail", "unverified")}
    rows = "".join(
        f'<tr><th scope="row">{safe(r["id"])}</th><td>{safe(r["kind"])}</td>'
        f'<td class="{safe(r["status"])}">{safe(r["status"])}</td>'
        f'<td><code>{safe(json.dumps(r["evidence"], ensure_ascii=True, sort_keys=True))}</code></td></tr>'
        for r in report["requirements"]
    )
    findings = "".join(f'<li><strong>{safe(r["code"])}</strong> — <code>{safe(r["path"])}</code></li>'
                       for r in report["findings"]) or "<li>None</li>"
    changed = "".join(f"<li><code>{safe(p)}</code></li>" for p in report["changed_paths"]) or "<li>None</li>"
    limitations = "".join(f"<li>{safe(x)}</li>" for x in report["limitations"])
    return f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'; base-uri 'none'; form-action 'none'">
<title>AI Change Verifier report</title><style>
:root{{color-scheme:light dark;font-family:system-ui,sans-serif;line-height:1.6}}
body{{max-width:1050px;margin:0 auto;padding:24px}} h1,h2{{line-height:1.25}}
header,section{{border:1px solid #8888;border-radius:12px;padding:20px;margin:16px 0}}
.summary{{display:grid;grid-template-columns:repeat(auto-fit,minmax(135px,1fr));gap:12px}}
.metric{{border:1px solid #8888;border-radius:8px;padding:12px}}
.metric strong{{display:block;font-size:1.5rem}} .pass,.fail,.unverified{{font-weight:bold}}
.pass::before{{content:"✓ "}} .fail::before{{content:"× "}} .unverified::before{{content:"? "}}
table{{width:100%;border-collapse:collapse;text-align:left}} td,th{{padding:9px;border-bottom:1px solid #8888;vertical-align:top}}
code{{overflow-wrap:anywhere;white-space:pre-wrap}} .scroll{{overflow-x:auto}} dt{{font-weight:bold}} dd{{margin:0 0 8px}}
</style></head><body><header><h1>AI Change Verifier</h1>
<p>Verdict: <strong class="{safe(verdict)}">{safe(verdict.upper())}</strong></p>
<div class="summary"><div class="metric">Passed<strong>{counts["pass"]}</strong></div>
<div class="metric">Failed<strong>{counts["fail"]}</strong></div><div class="metric">Unverified<strong>{counts["unverified"]}</strong></div>
<div class="metric">Changed paths<strong>{len(report["changed_paths"])}</strong></div></div>
<dl><dt>Baseline</dt><dd><code>{safe(report["base"])}</code></dd>
<dt>Candidate</dt><dd><code>{safe(report["head"])}</code></dd>
<dt>Contract digest</dt><dd><code>{safe(report["contract_sha256"])}</code></dd></dl></header>
<main><section><h2>Requirements</h2><div class="scroll"><table><thead><tr>
<th scope="col">ID</th><th scope="col">Kind</th><th scope="col">Status</th><th scope="col">Evidence</th>
</tr></thead><tbody>{rows}</tbody></table></div></section>
<section><h2>Findings</h2><ul>{findings}</ul></section>
<section><h2>Changed paths</h2><ul>{changed}</ul></section>
<section><h2>Limitations</h2><ul>{limitations}</ul></section></main></body></html>
"""
