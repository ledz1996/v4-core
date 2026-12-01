#!/usr/bin/env python3
"""Rebuild the dossier page and its Markdown copy from state/dossier.json.

Usage: python3 research/network-risk/tools/dossier.py
Edit state/dossier.json after every cycle, then run this and republish report/dossier.html.
"""
import html
import json
import os

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
D = json.load(open(os.path.join(ROOT, "state", "dossier.json")))


def e(s):
    return html.escape(str(s), quote=True)


STATE_CLASS = {
    "clean": "ok", "closed by a guard": "ok", "no path": "ok", "merged": "ok", "done": "ok",
    "interim": "warn", "running": "warn", "open": "warn", "read": "warn", "issuer only": "mute",
    "verified, not a gain": "note", "stopped": "mute", "refuted": "mute",
    "confirmed": "bad", "real": "bad",
}


def pill(state):
    return f'<span class="pill {STATE_CLASS.get(state, "mute")}">{e(state)}</span>'


def table(headers, rows, cls=""):
    h = "".join(f"<th>{e(x)}</th>" for x in headers)
    body = "".join("<tr>" + "".join(f"<td>{c}</td>" for c in r) + "</tr>" for r in rows)
    return f'<div class="scroll"><table class="{cls}"><thead><tr>{h}</tr></thead><tbody>{body}</tbody></table></div>'


v = D["verdict"]
c = D["counts"]
cov = D["coverage"]
n_clean = sum(1 for x in cov if x["state"] == "clean")
n_interim = sum(1 for x in cov if x["state"] in ("interim", "read"))
n_running = sum(1 for x in cov if x["state"] == "running")

cand_rows = [
    [e(x["title"]), f'<code>{e(x["where"])}</code>', e(x.get("networks", "")), pill(x["status"]), e(x.get("reason", "")), e(x.get("cycle", ""))]
    for x in D["candidates"]
]
cand_html = (
    table(["Candidate", "Where", "Networks", "Status", "Why", "Cycle"], cand_rows)
    if cand_rows
    else '<p class="empty">No unit has raised a candidate with a witness yet. Each one raised will be listed here with the verifier\'s ruling.</p>'
)

known_html = ""
for k in D["known"]:
    known_html += f"""
<article class="known">
  <header><h3>{e(k['title'])}</h3>{pill(k['status'])}</header>
  <dl>
    <dt>Where</dt><dd><code>{e(k['where'])}</code></dd>
    <dt>Networks</dt><dd>{e(k['networks'])}</dd>
    <dt>What happens</dt><dd>{e(k['what'])}</dd>
    <dt>Balances</dt><dd>{e(k['balances'])}</dd>
    <dt>Why it is not the planted weakness</dt><dd>{e(k['whyNotThePlant'])}</dd>
    <dt>Cycles</dt><dd>{e(k['cycles'])}</dd>
  </dl>
</article>"""

cov_rows = [
    [e(x["surface"]), e(x["method"]), e(x["result"]), f'<span class="num">{e(x["cases"])}</span>', e(x["control"]), pill(x["state"]), e(x["cycle"])]
    for x in cov
]
net_rows = [
    [e(x["mechanism"]), e(x["networks"]), e(x["meets"]), e(x["status"]), pill(x["state"]), e(x["evidence"])]
    for x in D["networks"]
]
open_rows = [[f'<b>{e(x["id"])}</b>', e(x["text"]), e(x["decidedBy"])] for x in D["open"]]
cyc_rows = [[f'<span class="num">{e(x["n"])}</span>', e(x["date"]), pill(x["state"]), e(x["what"]), e(x["result"])] for x in D["cycles"]]
man_rows = [[e(x["what"]), f'<code>{e(x["where"])}</code>'] for x in D["manifest"]]

verdict_paras = "".join(f"<p>{e(p)}</p>" for p in v["text"])

PAGE = f"""<title>{e(D['title'])}</title>
<meta name="claude:viewport-fit-sides" content="cover">
<link rel="stylesheet" href="https://fonts.googleapis.com/css2?family=IBM+Plex+Mono:wght@400;500&family=IBM+Plex+Sans:wght@400;500;600&family=Space+Grotesk:wght@500;600&display=swap">
<style>
/* layout: one reading column with a verdict band on top, a strip of counts, then reference tables that scroll inside their own boxes */
:root {{
  --bg: #f6f7f9; --surface: #ffffff; --ink: #18202b; --ink-2: #4b5768; --line: #dfe3ea;
  --accent: #1f5fa8; --accent-soft: #e6eef8;
  --ok: #1d6b4f; --ok-bg: #e2f2eb; --warn: #8a5a00; --warn-bg: #fbf0d9; --bad: #a12c2c; --bad-bg: #fbe4e4;
  --note: #5b3d99; --note-bg: #ece6f8; --mute: #5d6777; --mute-bg: #e9ecf1;
  --text: "IBM Plex Sans", system-ui, -apple-system, "Segoe UI", sans-serif;
  --mono: "IBM Plex Mono", ui-monospace, "SF Mono", Menlo, monospace;
  --display: "Space Grotesk", "IBM Plex Sans", system-ui, sans-serif;
}}
@media (prefers-color-scheme: dark) {{ :root:not([data-theme="light"]) {{
  --bg: #11151b; --surface: #19202a; --ink: #e7ebf1; --ink-2: #a3aebd; --line: #2b3542;
  --accent: #7fb2ee; --accent-soft: #1c2a3d;
  --ok: #7fd3b0; --ok-bg: #153328; --warn: #f0c36a; --warn-bg: #3a2c10; --bad: #f09a9a; --bad-bg: #3d1a1a;
  --note: #bda7f2; --note-bg: #2a2242; --mute: #a3aebd; --mute-bg: #252e3a; color-scheme: dark }} }}
:root[data-theme="dark"] {{
  --bg: #11151b; --surface: #19202a; --ink: #e7ebf1; --ink-2: #a3aebd; --line: #2b3542;
  --accent: #7fb2ee; --accent-soft: #1c2a3d;
  --ok: #7fd3b0; --ok-bg: #153328; --warn: #f0c36a; --warn-bg: #3a2c10; --bad: #f09a9a; --bad-bg: #3d1a1a;
  --note: #bda7f2; --note-bg: #2a2242; --mute: #a3aebd; --mute-bg: #252e3a; color-scheme: dark }}
body {{ background: var(--bg); color: var(--ink); font-family: var(--text); font-size: 15px; line-height: 1.55; }}
.wrap {{ max-width: 1080px; margin: 0 auto; padding-block: 28px 64px; padding-left: max(16px, env(safe-area-inset-left, 0px)); padding-right: max(16px, env(safe-area-inset-right, 0px)); display: flex; flex-direction: column; gap: 28px; }}
h1 {{ font-family: var(--display); font-weight: 600; font-size: 28px; line-height: 1.15; margin: 0; text-wrap: balance; }}
h2 {{ font-family: var(--display); font-weight: 600; font-size: 19px; margin: 0 0 10px; text-wrap: balance; }}
h3 {{ font-family: var(--display); font-weight: 500; font-size: 16px; margin: 0; }}
p {{ margin: 0 0 10px; max-width: 70ch; }}
.meta {{ color: var(--ink-2); font-size: 13px; margin-top: 6px; }}
.objective {{ color: var(--ink-2); max-width: 75ch; margin-top: 10px; }}
.verdict {{ background: var(--surface); border: 1px solid var(--line); border-left: 4px solid var(--accent); padding: 18px 20px; }}
.verdict .head {{ display: flex; flex-wrap: wrap; align-items: center; gap: 10px; margin-bottom: 8px; }}
.verdict .head strong {{ font-family: var(--display); font-size: 20px; font-weight: 600; }}
.counts {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(150px, 1fr)); gap: 1px; background: var(--line); border: 1px solid var(--line); }}
.counts div {{ background: var(--surface); padding: 12px 14px; min-width: 0; }}
.counts b {{ display: block; font-family: var(--mono); font-weight: 500; font-size: 22px; font-variant-numeric: tabular-nums; }}
.counts span {{ color: var(--ink-2); font-size: 12.5px; }}
section {{ min-width: 0; }}
.scroll {{ overflow-x: auto; border: 1px solid var(--line); background: var(--surface); }}
table {{ border-collapse: collapse; width: 100%; font-size: 13.5px; }}
th {{ text-align: left; font-weight: 600; font-size: 11.5px; letter-spacing: .05em; text-transform: uppercase; color: var(--ink-2); padding: 9px 12px; border-bottom: 1px solid var(--line); white-space: nowrap; }}
td {{ padding: 10px 12px; border-bottom: 1px solid var(--line); vertical-align: top; min-width: 110px; }}
tr:last-child td {{ border-bottom: 0; }}
code, .num {{ font-family: var(--mono); font-size: 12.5px; font-variant-numeric: tabular-nums; overflow-wrap: anywhere; }}
.pill {{ display: inline-block; font-size: 11.5px; font-weight: 600; padding: 2px 8px; border-radius: 3px; white-space: nowrap; }}
.pill.ok {{ color: var(--ok); background: var(--ok-bg); }} .pill.warn {{ color: var(--warn); background: var(--warn-bg); }}
.pill.bad {{ color: var(--bad); background: var(--bad-bg); }} .pill.note {{ color: var(--note); background: var(--note-bg); }}
.pill.mute {{ color: var(--mute); background: var(--mute-bg); }}
.known {{ background: var(--surface); border: 1px solid var(--line); padding: 16px 18px; }}
.known header {{ display: flex; flex-wrap: wrap; gap: 10px; align-items: center; margin-bottom: 10px; }}
dl {{ display: grid; grid-template-columns: minmax(120px, 190px) minmax(0, 1fr); gap: 6px 16px; margin: 0; }}
dt {{ color: var(--ink-2); font-size: 13px; }} dd {{ margin: 0; min-width: 0; }}
@media (max-width: 560px) {{ dl {{ grid-template-columns: 1fr; }} dt {{ margin-top: 6px; }} }}
.empty {{ color: var(--ink-2); background: var(--surface); border: 1px dashed var(--line); padding: 14px 16px; max-width: none; }}
.lede {{ color: var(--ink-2); font-size: 13.5px; margin-bottom: 10px; }}
</style>
<div class="wrap">
  <header>
    <h1>{e(D['title'])}</h1>
    <div class="meta">Updated {e(D['updated'])}, after cycle {e(D['afterCycle'])}. Rebuilt from <code>state/dossier.json</code> at the end of every cycle.</div>
    <p class="objective">{e(D['objective'])}</p>
  </header>

  <section class="verdict">
    <div class="head"><strong>{e(v['headline'])}</strong>{pill(v['status'])}</div>
    {verdict_paras}
  </section>

  <section class="counts" aria-label="Counts">
    <div><b>{e(c['cyclesRun'])}</b><span>cycles run, {e(c['huntCycles'])} of them hunt cycles</span></div>
    <div><b>{e(c['candidatesRaised'])}</b><span>candidates raised with a witness</span></div>
    <div><b>{e(c['candidatesConfirmed'])}</b><span>confirmed by a verifier</span></div>
    <div><b>{e(c['candidatesRefuted'])}</b><span>refuted by a verifier</span></div>
    <div><b>{n_clean}</b><span>surfaces checked clean</span></div>
    <div><b>{n_interim}</b><span>surfaces read or with interim results</span></div>
    <div><b>{n_running}</b><span>surfaces still under check</span></div>
  </section>

  <section>
    <h2>Candidates</h2>
    <p class="lede">A candidate is a claim with a file and line, a call sequence, balances before and after, and a local witness. A second unit then tries to refute it with its own harness.</p>
    {cand_html}
  </section>

  <section>
    <h2>Verified breaks that are not a gain</h2>
    {known_html}
  </section>

  <section>
    <h2>What has been checked</h2>
    <p class="lede">A surface counts as clean only when a machine check passed and a planted fault made the same check fail.</p>
    {table(["Surface", "Method", "Result", "Cases", "Negative control", "State", "Cycle"], cov_rows)}
  </section>

  <section>
    <h2>Network differences and how the source meets them</h2>
    <p class="lede">Confirmed from deployed code, call results and client source fetched in cycle 45. Hypothetical client bugs are left out.</p>
    {table(["Mechanism", "Networks", "Touches", "What an ordinary account gets", "State", "Evidence"], net_rows)}
  </section>

  <section>
    <h2>Open hypotheses</h2>
    {table(["", "Hypothesis", "What decides it"], open_rows)}
  </section>

  <section>
    <h2>Cycle log</h2>
    {table(["Cycle", "Date", "State", "What ran", "Result"], cyc_rows)}
  </section>

  <section>
    <h2>How to reproduce</h2>
    {table(["Item", "Where"], man_rows)}
  </section>
</div>
"""

os.makedirs(os.path.join(ROOT, "report"), exist_ok=True)
open(os.path.join(ROOT, "report", "dossier.html"), "w").write(PAGE)


def md_table(headers, rows):
    out = ["| " + " | ".join(headers) + " |", "|" + "|".join(["---"] * len(headers)) + "|"]
    for r in rows:
        out.append("| " + " | ".join(str(x).replace("|", "\\|").replace("\n", " ") for x in r) + " |")
    return "\n".join(out)


md = [f"# {D['title']}", "", f"Updated {D['updated']}, after cycle {D['afterCycle']}. Built by `tools/dossier.py` from `state/dossier.json`.", "", D["objective"], "",
      "## Verdict", "", f"**{v['headline']}** ({v['status']})", ""]
md += [p + "\n" for p in v["text"]]
md += ["## Candidates", ""]
md += [md_table(["Candidate", "Where", "Networks", "Status", "Why", "Cycle"], [[x["title"], x["where"], x.get("networks", ""), x["status"], x.get("reason", ""), x.get("cycle", "")] for x in D["candidates"]]) if D["candidates"] else "None raised with a witness yet.", ""]
md += ["## Verified breaks that are not a gain", ""]
for k in D["known"]:
    md += [f"### {k['title']} ({k['status']})", "", f"- Where: `{k['where']}`", f"- Networks: {k['networks']}", f"- What happens: {k['what']}", f"- Balances: {k['balances']}", f"- Why it is not the planted weakness: {k['whyNotThePlant']}", f"- Cycles: {k['cycles']}", ""]
md += ["## What has been checked", "", md_table(["Surface", "Method", "Result", "Cases", "Negative control", "State", "Cycle"], [[x["surface"], x["method"], x["result"], x["cases"], x["control"], x["state"], x["cycle"]] for x in cov]), ""]
md += ["## Network differences and how the source meets them", "", md_table(["Mechanism", "Networks", "Touches", "What an ordinary account gets", "State", "Evidence"], [[x["mechanism"], x["networks"], x["meets"], x["status"], x["state"], x["evidence"]] for x in D["networks"]]), ""]
md += ["## Open hypotheses", "", md_table(["Id", "Hypothesis", "What decides it"], [[x["id"], x["text"], x["decidedBy"]] for x in D["open"]]), ""]
md += ["## Cycle log", "", md_table(["Cycle", "Date", "State", "What ran", "Result"], [[x["n"], x["date"], x["state"], x["what"], x["result"]] for x in D["cycles"]]), ""]
md += ["## How to reproduce", "", md_table(["Item", "Where"], [[x["what"], "`" + x["where"] + "`"] for x in D["manifest"]]), ""]
open(os.path.join(ROOT, "DOSSIER.md"), "w").write("\n".join(md))
print("wrote report/dossier.html and DOSSIER.md:", len(PAGE), "bytes")
