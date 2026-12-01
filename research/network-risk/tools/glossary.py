"""The review's reference page: every finding, every open hint and the glossary, built from state/.

Four views in one page:
  Latest run            the newest cycle, merged or not: per unit its answers, findings, safe checks,
                        what it cannot show and what the verifier found.
  Findings              every finding on record, those within an ordinary account's reach first.
  Hints and potential   what is not settled: plausible findings, findings of a cycle that is not merged
                        yet, every open lead and every parked lead.
  Glossary              the review's vocabulary and the 21 networks.

The glossary terms live in state/glossary.json. Everything else is read from state/findings.json,
state/ledger.json and the research files of the cycle after the last merged one, so a rebuild after
every merge (or in the middle of a cycle) brings the page up to date without editing anything.

Usage:
  glossary.py build
      Fold in cycles/NNN/glossary.json files, check, and write report/glossary.html,
      report/glossary-data/findings.json, report/glossary-data/potential.json and GLOSSARY.md.
      tools/report.py runs this at the end, so the normal cycle needs no extra step.
  glossary.py add <id> <group> "<term>" "<definition>" [--here "..."] [--aka "a;b"] [--see "x;y"] [--cycle N]
      Add a term, or replace the one with that id, then build.
  glossary.py check
      Check the terms only. Exit status 1 on any problem.

Publishing: the page fetches data/run.json, data/findings.json and data/potential.json next to it. Publish
report/glossary.html with those three files mapped to report/glossary-data/.

A cycle proposes terms by writing cycles/NNN/glossary.json: a JSON list of objects with "id", "group",
"term", "def" and optionally "here", "aka" (list), "see" (list). A term with a new id is added and
marked as new in cycle NNN. A term whose id exists is replaced when the cycle is newer than its last
change. Groups: review, evidence, pool, math, evm, clients, forks.

Only the standard library is used.
"""
import datetime, glob, html, json, os, re, sys

R = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC = f"{R}/state/glossary.json"
RESERVED = {"settings", "sidebar", "customize", "upgrade", "downloads", "networks", "top", "findings", "potential", "glossary", "run"}
BAD = re.compile(r"[—–]|\b(crucial|robust|landscape|pivotal|delve|testament|seamless|leverag\w+)\b", re.I)
FIELDS = ("term", "group", "def", "here", "aka", "see", "date")
SEV = ["critical", "high", "medium", "low", "info"]
PRI = ["high", "medium", "low"]
REACH = {"unprivileged": "ordinary account", "pool-creator": "pool creator", "issuer": "token issuer", "operator": "operator", "governance": "governance"}


def load(): return json.load(open(SRC))


def save(g):
    with open(SRC, "w") as f:
        json.dump(g, f, indent=1, ensure_ascii=False); f.write("\n")


def ingest(g):
    """Fold cycles/NNN/glossary.json into the term list. Returns the number of terms added or changed."""
    by = {t["id"]: t for t in g["terms"]}; n = 0
    for path in sorted(glob.glob(f"{R}/cycles/[0-9]*/glossary.json")):
        cyc = int(os.path.basename(os.path.dirname(path)))
        try: items = json.load(open(path))
        except Exception as e: print(f"skipped {path}: {e}"); continue
        for it in items if isinstance(items, list) else []:
            if not isinstance(it, dict) or not all(it.get(k) for k in ("id", "group", "term", "def")): continue
            new = {k: it[k] for k in FIELDS if it.get(k)}
            old = by.get(it["id"])
            if old is None:
                t = {"id": it["id"], **new, "added": cyc}; g["terms"].append(t); by[t["id"]] = t; n += 1
            elif max(old.get("added", 0), old.get("updated", 0)) < cyc and any(old.get(k) != new.get(k) for k in FIELDS):
                for k in FIELDS: old.pop(k, None)
                old.update(new); old["updated"] = cyc; n += 1
    return n


def check(g):
    errs = []; groups = {x["id"] for x in g["groups"]}; seen = set()
    for t in g["terms"]:
        i = t.get("id", "")
        if not re.fullmatch(r"[a-z0-9][a-z0-9-]*", i) or i in RESERVED or i.startswith("comment-") or re.match(r"[flpn]-\d", i):
            errs.append(f"{i!r}: id must be lowercase letters, digits and hyphens, and not a reserved name")
        if i in seen: errs.append(f"{i}: id used twice")
        seen.add(i)
        if t.get("group") not in groups: errs.append(f"{i}: unknown group {t.get('group')!r}")
        if not t.get("term") or not t.get("def"): errs.append(f"{i}: term and def are required")
        for k in ("term", "def", "here"):
            m = BAD.search(t.get(k) or "")
            if m: errs.append(f"{i}: style guide rules out {m.group(0)!r} in {k}")
    return errs


def board_fact():
    """One line of the facts strip for the plant matrix of GAME.md, if the board exists."""
    try: m = json.load(open(f"{R}/state/plant-matrix.json"))
    except Exception: return []
    total = len(m["rows"]) * len(m["columns"]); vals = [c.get("value") for c in m.get("cells", {}).values()]
    h = vals.count("harmless"); pl = vals.count("plant")
    return [f'<li><b>{total - h - pl}</b><span>board cells unknown, {h} harmless, {pl} plant</span></li>']

def facts():
    L = json.load(open(f"{R}/state/ledger.json"))
    F = [f for f in json.load(open(f"{R}/state/findings.json"))["findings"] if f.get("status") != "refuted"]
    C = json.load(open(f"{R}/state/cleared.json")); C = C.get("cleared", C) if isinstance(C, dict) else C
    N = json.load(open(f"{R}/state/networks.json"))["networks"]
    leads = L["leads"] if isinstance(L["leads"], list) else list(L["leads"].values())
    return {
        "cycle": L["cycle"], "date": (L.get("history") or [{}])[-1].get("date", ""),
        "findings": len(F), "inScope": sum(1 for f in F if f.get("actor") == "unprivileged"),
        "cleared": len(C), "open": sum(1 for x in leads if x.get("status") == "open"),
        "units": L["units"], "networks": N, "F": F, "leads": leads,
    }


def export(fx):
    """The two data files the page fetches: findings, and everything that is not settled."""
    rank = lambda v, order: order.index(v) if v in order else len(order)
    keep = ("id", "title", "severity", "actor", "status", "chainIds", "lens", "effect", "firstCycle", "lastVerifiedCycle",
            "extends", "difference", "mechanism", "impact", "preconditions", "mitigations", "coreRefs", "evidence")
    fs = [{k: f[k] for k in keep if f.get(k) not in (None, "", [])} for f in fx["F"]]
    fs.sort(key=lambda f: (f.get("actor") != "unprivileged", rank(f.get("severity"), SEV), f["id"]))
    pot = []; run = []; newleads = []
    dirs = sorted(d for d in glob.glob(f"{R}/cycles/[0-9]*") if glob.glob(d + "/*.research.json"))
    d = dirs[-1] if dirs else ""; nxt = int(os.path.basename(d)) if d else 0; merged = nxt <= fx["cycle"]; n = 0
    titles = {}
    try:
        plan = json.load(open(f"{d}/plan.json"))
        for u in plan.get("units", []) + plan.get("code", []): titles[u["id"]] = u.get("title", u["id"])
    except Exception: pass
    for path in sorted(glob.glob(f"{d}/*.research.json")):
        unit = os.path.basename(path)[:-len(".research.json")]
        try: r = json.load(open(path))
        except Exception: continue
        vd = {}; v_all = None
        try:
            v_all = json.load(open(f"{d}/{unit}.verdicts.json"))
            for v in v_all.get("verdicts", []): vd[v.get("findingIndex")] = v
        except Exception: pass
        u = {"id": unit, "title": titles.get(unit, unit), "theme": unit.startswith(("theme-", "core-code-")), "verified": v_all is not None,
             "chainIds": sorted({c for p in r.get("profiles", []) for c in ([p["chainId"]] if "chainId" in p else [])}),
             "findings": [], "answers": [{"lead": x.get("leadId", ""), "outcome": x.get("outcome", ""), "answer": x.get("answer", "")} for x in r.get("leadResults", [])],
             "cleared": [{"chainIds": c.get("chainIds", []), "check": c.get("check", ""), "result": c.get("result", "")} for c in r.get("cleared", [])],
             "cannotShow": (r.get("depth") or {}).get("cannotShow", "") if isinstance(r.get("depth"), dict) else ""}
        if isinstance(u["cannotShow"], list): u["cannotShow"] = " ".join(map(str, u["cannotShow"]))
        if v_all:
            rp = v_all.get("replication") if isinstance(v_all.get("replication"), dict) else {}
            sp = v_all.get("clearedSpotChecks", [])
            u["verify"] = {"disagreements": rp.get("disagreements"), "faultPlanted": rp.get("faultPlanted", ""), "faultCaught": rp.get("faultCaught"),
                           "regrades": rp.get("regrades", []) if isinstance(rp.get("regrades"), list) else [str(rp.get("regrades"))],
                           "spotAgree": sum(1 for x in sp if x.get("agrees")), "spots": len(sp)}
        for i, f in enumerate(r.get("findings", [])):
            n += 1; v = vd.get(i, {})
            rec = {"kind": "pending", "id": f"P-{nxt}-{n}", "cycle": nxt, "unit": unit}
            rec.update({k: f[k] for k in keep if k != "id" and f.get(k) not in (None, "", [])})
            if re.fullmatch(r"F-\d+", str(f.get("ref", ""))): rec["updates"] = f["ref"]
            rec["status"] = v.get("verdict", "not yet verified")
            if v.get("severity"): rec["severity"] = v["severity"]
            if v.get("corrections"): rec["corrections"] = v["corrections"]
            u["findings"].append({"id": rec["id"], "title": rec.get("title", ""), "status": rec["status"], "severity": rec.get("severity", ""), "actor": rec.get("actor", "")})
            if not merged: pot.append(rec)
        before = len(newleads)
        if not merged:
            for src, who in ((r.get("leads", []), "researcher"), ((v_all or {}).get("leads", []), "verifier")):
                for x in src:
                    if not x.get("question"): continue
                    newleads.append({"kind": "lead", "fresh": True, "id": f"N-{nxt}-{len(newleads) + 1}", "cycle": nxt, "chainIds": x.get("chainIds", []), "lens": x.get("lens"),
                                     "priority": x.get("priority", "low"), "question": x["question"], "why": x.get("why", ""), "origin": who, "attempts": 0})
        u["newLeads"] = len(newleads) - before
        run.append(u)
    try: critic = bool(json.load(open(f"{d}/critic.json")))
    except Exception: critic = False
    meta = {"cycle": nxt, "merged": merged, "critic": critic}
    pot.sort(key=lambda p: (p.get("actor") != "unprivileged", rank(p.get("severity"), SEV)))
    ls = list(newleads)
    for x in fx["leads"]:
        if x.get("status") not in ("open", "parked"): continue
        ls.append({"kind": "lead" if x["status"] == "open" else "parked", "id": x["id"], "cycle": x.get("cycle"), "chainIds": x.get("chainIds", []),
                   "lens": x.get("lens"), "priority": x.get("priority", "low"), "question": x.get("question", ""), "why": x.get("why", ""),
                   "origin": x.get("origin", ""), "attempts": len(x.get("attempts", [])), "note": x.get("parkNote", "")})
    ls.sort(key=lambda x: (x["kind"] != "lead", rank(x["priority"], PRI), -int(re.sub(r"\D", "", x["id"]) or 0)))
    return fs, pot + ls, run, meta


def lines(items):
    """A JSON array with one record per line."""
    return "[\n" + ",\n".join(json.dumps(x, ensure_ascii=False, separators=(",", ":")) for x in items) + "\n]\n"


def esc(s): return html.escape(str(s), quote=True)


def code_spans(s):
    """Escape, link finding and lead ids, and set file paths, slots and call names in the monospace face."""
    s = esc(s)
    pat = r"(\b(?:src|tools|state|cycles|workflow|report)/[\w./<>&;:-]*\w|\b[A-Z][A-Z_]*\.md\b|\bpc \d+\b|\b0x[0-9a-fA-F]+\b|\beth_\w+\b|\bdebug_\w+\b|\b\w+\.(?:json|py|js|wasm|sol)\b)"
    s = re.sub(pat, r"<code>\1</code>", s)
    return re.sub(r"\b([FL]-\d{2,4})\b", lambda m: f'<a class="ref" href="#{m.group(1).lower()}">{m.group(1)}</a>', s)


CSS = r"""
/* Layout: one reading column; a sticky bar with three views, a search field and filters; findings and leads as
   expandable cards, glossary terms as a definition list under group headings. */
:root {
  --bg: #f5f8f7; --surface: #ffffff; --fg: #15201e; --muted: #56655f; --rule: #d6dfdc;
  --accent: #0b6b60; --accent-soft: #dcefeb; --new: #8a5200; --new-soft: #fbe9c9;
  --hi: #a8241b; --hi-soft: #fbe3e0; --lo: #2c5d8a; --lo-soft: #dfeaf5; --quiet-soft: #e6ecea;
  --font-text: "IBM Plex Sans", system-ui, -apple-system, "Segoe UI", sans-serif;
  --font-head: "IBM Plex Sans Condensed", "IBM Plex Sans", system-ui, sans-serif;
  --font-mono: "IBM Plex Mono", ui-monospace, "SFMono-Regular", Menlo, Consolas, monospace;
}
@media (prefers-color-scheme: dark) { :root:not([data-theme="light"]) {
  --bg: #0f1514; --surface: #161e1c; --fg: #e4ebe9; --muted: #98a7a2; --rule: #2a3633;
  --accent: #5fcabb; --accent-soft: #17332f; --new: #f0b860; --new-soft: #3a2c10;
  --hi: #ff9c92; --hi-soft: #45201c; --lo: #8fbdea; --lo-soft: #1b2e42; --quiet-soft: #222c2a; color-scheme: dark } }
:root[data-theme="dark"] {
  --bg: #0f1514; --surface: #161e1c; --fg: #e4ebe9; --muted: #98a7a2; --rule: #2a3633;
  --accent: #5fcabb; --accent-soft: #17332f; --new: #f0b860; --new-soft: #3a2c10;
  --hi: #ff9c92; --hi-soft: #45201c; --lo: #8fbdea; --lo-soft: #1b2e42; --quiet-soft: #222c2a; color-scheme: dark }
body { background: var(--bg); color: var(--fg); font: 16px/1.55 var(--font-text); }
body::before { content: ""; position: fixed; inset: 0 0 auto; height: env(safe-area-inset-top, 0px); z-index: 10; background: var(--bg); }
.wrap { max-width: 48rem; margin: 0 auto; padding-block: 2rem 4rem; padding-left: max(16px, env(safe-area-inset-left, 0px)); padding-right: max(16px, env(safe-area-inset-right, 0px)); }
code { font: 0.86em var(--font-mono); overflow-wrap: anywhere; }
a { color: var(--accent); }
h1 { font: 600 2rem/1.15 var(--font-head); margin: 0 0 .4rem; text-wrap: balance; }
.lede { color: var(--muted); margin: 0 0 1rem; max-width: 40rem; }
.facts { display: flex; flex-wrap: wrap; gap: .35rem 1.4rem; margin: 0 0 1.2rem; padding: 0; list-style: none; font-variant-numeric: tabular-nums; }
.facts li { display: flex; gap: .4rem; align-items: baseline; }
.facts b { font: 600 1.15rem var(--font-head); }
.facts span { color: var(--muted); font-size: .9rem; }
.bar { position: sticky; top: env(safe-area-inset-top, 0px); z-index: 5; background: var(--bg); padding-block: .6rem; border-bottom: 1px solid var(--rule); display: flex; flex-direction: column; gap: .55rem; }
.tabs { display: flex; gap: .3rem; flex-wrap: wrap; }
.tab { font: 600 .95rem var(--font-head); color: var(--muted); text-decoration: none; padding: .35rem .8rem; border-radius: 6px; border: 1px solid transparent; }
.tab span { font: 400 .8rem var(--font-mono); margin-left: .35rem; }
.tab[aria-current="page"] { color: var(--fg); background: var(--surface); border-color: var(--rule); }
#q, select { font: 1rem var(--font-text); color: var(--fg); background: var(--surface); border: 1px solid var(--rule); border-radius: 6px; padding: .5rem .7rem; }
#q { width: 100%; box-sizing: border-box; }
select { font-size: .85rem; padding: .25rem .5rem; max-width: 100%; }
#q:focus-visible, .chip:focus-visible, a:focus-visible, summary:focus-visible, select:focus-visible { outline: 2px solid var(--accent); outline-offset: 2px; }
.filters { display: flex; flex-wrap: wrap; gap: .4rem .9rem; align-items: center; min-width: 0; }
.chips { display: flex; flex-wrap: wrap; gap: .35rem; min-width: 0; }
.chip { font: 500 .82rem var(--font-text); color: var(--muted); background: transparent; border: 1px solid var(--rule); border-radius: 999px; padding: .2rem .7rem; cursor: pointer; white-space: nowrap; }
.chip[aria-pressed="true"] { color: var(--accent); background: var(--accent-soft); border-color: var(--accent); }
.count { color: var(--muted); font-size: .85rem; margin: 0; font-variant-numeric: tabular-nums; }
section { margin-top: 2rem; }
h2 { font: 600 1.3rem/1.2 var(--font-head); margin: 0; }
.blurb { color: var(--muted); margin: .15rem 0 .5rem; font-size: .92rem; max-width: 42rem; }
.state { margin: 1.4rem 0 0; padding: .8rem 1rem; background: var(--surface); border: 1px solid var(--rule); border-radius: 6px; max-width: 44rem; }
.state p { margin: 0; }
.state p + p { margin-top: .4rem; color: var(--muted); font-size: .92rem; }
.sum td, .sum th { text-align: right; }
.sum td:first-child, .sum th:first-child { text-align: left; }
.list { display: flex; flex-direction: column; margin-top: .4rem; }
.card { border-top: 1px solid var(--rule); scroll-margin-top: 12rem; }
.card > summary { list-style: none; cursor: pointer; padding: .8rem 0; display: flex; flex-direction: column; gap: .25rem; }
.card > summary::-webkit-details-marker { display: none; }
.card.hit > summary, .t:target { background: var(--accent-soft); margin-inline: -.6rem; padding-inline: .6rem; border-radius: 6px; }
.row { display: flex; flex-wrap: wrap; gap: .35rem .5rem; align-items: center; }
.id { font: 500 .85rem var(--font-mono); color: var(--muted); }
.pill { font: 600 .68rem var(--font-text); letter-spacing: .05em; text-transform: uppercase; border-radius: 4px; padding: .1rem .4rem; background: var(--quiet-soft); color: var(--muted); white-space: nowrap; }
.pill.s-critical, .pill.s-high, .pill.p-high { background: var(--hi-soft); color: var(--hi); }
.pill.s-medium, .pill.p-medium, .pill.st { background: var(--new-soft); color: var(--new); }
.pill.s-low { background: var(--lo-soft); color: var(--lo); }
.pill.in { background: var(--accent-soft); color: var(--accent); }
.title { font-weight: 600; max-width: 44rem; }
.card:not([open]) .q { display: -webkit-box; -webkit-line-clamp: 3; -webkit-box-orient: vertical; overflow: hidden; }
.q { max-width: 44rem; }
.meta { color: var(--muted); font-size: .85rem; }
.body { padding: 0 0 1rem; display: flex; flex-direction: column; gap: .7rem; max-width: 44rem; }
.body h3 { font: 600 .72rem var(--font-text); letter-spacing: .06em; text-transform: uppercase; color: var(--muted); margin: 0 0 .15rem; }
.body p { margin: 0; overflow-wrap: anywhere; }
.body .chk + .chk, .body p + p { margin-top: .5rem; }
.body .res { color: var(--muted); }
.body .refs { font: .82rem var(--font-mono); color: var(--muted); }
dl { margin: 0; }
.t { padding: .95rem 0; border-top: 1px solid var(--rule); scroll-margin-top: 12rem; }
dt { display: flex; flex-wrap: wrap; align-items: baseline; gap: .15rem .6rem; }
dt a { font: 600 1.05rem var(--font-text); color: var(--fg); text-decoration: none; }
dt a:hover { color: var(--accent); }
.aka { color: var(--muted); font-size: .85rem; }
.tag { font: 600 .68rem var(--font-text); letter-spacing: .06em; text-transform: uppercase; color: var(--new); background: var(--new-soft); border-radius: 4px; padding: .1rem .4rem; }
.when { font: .78rem var(--font-mono); color: var(--muted); }
dd { margin: .3rem 0 0; }
dd p { margin: 0; max-width: 42rem; }
dd .here { margin-top: .35rem; color: var(--muted); }
dd .here b { font-weight: 600; color: var(--fg); }
dd .see { margin-top: .35rem; font-size: .82rem; color: var(--muted); }
.scroll { overflow-x: auto; margin-top: .6rem; }
table { border-collapse: collapse; width: 100%; font-size: .9rem; font-variant-numeric: tabular-nums; }
th { text-align: left; font: 600 .72rem var(--font-text); letter-spacing: .06em; text-transform: uppercase; color: var(--muted); padding: .4rem .8rem .4rem 0; border-bottom: 1px solid var(--rule); white-space: nowrap; }
td { padding: .4rem .8rem .4rem 0; border-bottom: 1px solid var(--rule); vertical-align: top; white-space: nowrap; }
td.fam { white-space: normal; min-width: 12rem; color: var(--muted); }
.none { color: var(--muted); padding: 1.2rem 0; }
footer { margin-top: 2.5rem; padding-top: 1rem; border-top: 1px solid var(--rule); color: var(--muted); font-size: .85rem; }
@media (max-width: 40rem) { h1 { font-size: 1.6rem } .chips { flex-wrap: nowrap; overflow-x: auto; padding-bottom: 2px } .card, .t { scroll-margin-top: 13rem } }
"""

JS = r"""
(function () {
  var $ = function (id) { return document.getElementById(id); };
  var VIEWS = ['run', 'findings', 'potential', 'glossary'], view = null, data = {}, built = {};
  var q = $('q'), count = $('count'), none = $('none');
  var sel = { reach: 'all', sev: 'all', net: 'all', kind: 'all', group: 'all' };
  var REACH = __REACH__, NET = __NET__;
  var PLACEHOLDER = { run: 'Search the latest run', findings: 'Search findings', potential: 'Search hints, leads and pending findings', glossary: 'Search terms and definitions' };

  function el(tag, cls, text) { var e = document.createElement(tag); if (cls) e.className = cls; if (text != null) e.textContent = text; return e; }
  function rich(parent, text) {
    var re = /\b[FL]-\d{2,4}\b/g, last = 0, m; text = String(text);
    while ((m = re.exec(text))) {
      parent.appendChild(document.createTextNode(text.slice(last, m.index)));
      var a = el('a', null, m[0]); a.href = '#' + m[0].toLowerCase(); parent.appendChild(a); last = re.lastIndex;
    }
    parent.appendChild(document.createTextNode(text.slice(last))); return parent;
  }
  function nets(ids) { return (ids || []).map(function (c) { return NET[c] || ('chain ' + c); }).join(', '); }
  function part(body, head, text) { if (!text) return; var d = el('div'); d.appendChild(el('h3', null, head)); d.appendChild(rich(el('p'), text)); body.appendChild(d); }
  function pill(cls, text) { return el('span', 'pill ' + cls, text); }

  function findingCard(f, withId) {
    var d = el('details', 'card'), s = el('summary'), row = el('div', 'row');
    if (withId) d.id = f.id.toLowerCase();
    row.appendChild(el('span', 'id', f.id));
    row.appendChild(pill('s-' + f.severity, f.severity));
    row.appendChild(pill(f.actor === 'unprivileged' ? 'in' : '', REACH[f.actor] || f.actor));
    if (f.status && f.status !== 'confirmed') row.appendChild(pill('st', f.status));
    s.appendChild(row); s.appendChild(el('div', 'title', f.title));
    var meta = nets(f.chainIds);
    if (f.kind === 'pending') meta += ' · cycle ' + f.cycle + ', not merged yet';
    else if (f.firstCycle) meta += ' · first recorded in cycle ' + f.firstCycle;
    s.appendChild(el('div', 'meta', meta)); d.appendChild(s);
    d.setAttribute('data-reach', f.actor === 'unprivileged' ? 'in' : 'out'); d.setAttribute('data-sev', f.severity);
    d.setAttribute('data-net', ' ' + (f.chainIds || []).join(' ') + ' '); d.setAttribute('data-kind', f.kind || 'plausible');
    d.setAttribute('data-s', [f.id, f.title, f.severity, REACH[f.actor], nets(f.chainIds), f.difference, f.mechanism, f.impact, f.preconditions, f.mitigations, (f.coreRefs || []).join(' ')].join(' ').toLowerCase());
    d.addEventListener('toggle', function () {
      if (!d.open || d.querySelector('.body')) return;
      var b = el('div', 'body');
      part(b, 'What the network does differently', f.difference);
      part(b, 'How it reaches the PoolManager', f.mechanism);
      part(b, 'Impact', f.impact);
      part(b, 'What must be true', f.preconditions);
      part(b, 'What can be done', f.mitigations);
      part(b, 'What the verifier corrected', f.corrections);
      var tail = [];
      if (f.updates) tail.push('updates ' + f.updates);
      if (f.extends) tail.push('extends ' + f.extends);
      if (f.effect) tail.push('effect: ' + f.effect);
      if (f.evidence) tail.push('evidence: ' + f.evidence);
      if (f.lastVerifiedCycle) tail.push('last verified in cycle ' + f.lastVerifiedCycle);
      if (tail.length) b.appendChild(rich(el('p', 'meta'), tail.join(' · ')));
      if (f.coreRefs && f.coreRefs.length) b.appendChild(el('p', 'refs', f.coreRefs.join('  ')));
      d.appendChild(b);
    });
    return d;
  }
  function leadCard(x) {
    var d = el('details', 'card'), s = el('summary'), row = el('div', 'row'); d.id = x.id.toLowerCase();
    row.appendChild(el('span', 'id', x.id));
    row.appendChild(pill('p-' + x.priority, x.priority + ' priority'));
    if (x.kind === 'parked') row.appendChild(pill('', 'parked'));
    if (x.fresh) row.appendChild(pill('st', 'new in cycle ' + x.cycle));
    row.appendChild(el('span', 'meta', nets(x.chainIds)));
    s.appendChild(row); s.appendChild(rich(el('div', 'q'), x.question)); d.appendChild(s);
    d.setAttribute('data-kind', x.kind === 'parked' ? 'parked' : x.priority); d.setAttribute('data-net', ' ' + (x.chainIds || []).join(' ') + ' ');
    d.setAttribute('data-s', [x.id, x.question, x.why, nets(x.chainIds)].join(' ').toLowerCase());
    d.addEventListener('toggle', function () {
      if (!d.open || d.querySelector('.body')) return;
      var b = el('div', 'body'); part(b, 'What it could lead to', x.why);
      var t = 'Raised in cycle ' + x.cycle + (x.origin ? ' by the ' + x.origin : '') + '.';
      if (x.fresh) t += ' It gets its number when the cycle is merged.';
      if (x.attempts) t += ' Tried ' + x.attempts + (x.attempts === 1 ? ' time' : ' times') + ' without a final answer.';
      if (x.kind === 'parked') t += x.note ? ' Parked in the review game: ' + x.note : ' Parked: the answer needs something the review cannot reach.';
      b.appendChild(el('p', 'meta', t)); d.appendChild(b);
    });
    return d;
  }

  function unitCard(u) {
    var d = el('details', 'card'), s = el('summary'), row = el('div', 'row'), text = [u.title, nets(u.chainIds)];
    d.id = 'u-' + u.id;
    row.appendChild(el('span', 'id', u.theme ? 'theme' : 'networks'));
    row.appendChild(pill(u.verified ? 'in' : 'st', u.verified ? 'verified' : 'not verified yet'));
    if (u.verify && u.verify.disagreements) row.appendChild(pill('s-high', u.verify.disagreements + ' disagreements'));
    s.appendChild(row); s.appendChild(el('div', 'title', u.title));
    var bits = [u.findings.length + (u.findings.length === 1 ? ' finding' : ' findings'), u.cleared.length + ' checks came out safe'];
    if (u.answers.length) bits.push(u.answers.length + (u.answers.length === 1 ? ' open question answered' : ' open questions answered'));
    if (u.newLeads) bits.push(u.newLeads + ' new questions');
    s.appendChild(el('div', 'meta', (u.theme ? '' : nets(u.chainIds) + ' · ') + bits.join(' · '))); d.appendChild(s);
    var b = el('div', 'body');
    function group(head) { var g = el('div'); g.appendChild(el('h3', null, head)); b.appendChild(g); return g; }
    if (u.answers.length) { var ga = group('Answers to open questions'); u.answers.forEach(function (a) {
      var p = el('p'); rich(p, a.lead + ' '); p.appendChild(pill(a.outcome === 'finding' ? 's-medium' : a.outcome === 'cleared' ? 'in' : '', a.outcome === 'cleared' ? 'settled, safe' : a.outcome)); rich(p, ' ' + a.answer);
      ga.appendChild(p); text.push(a.lead, a.answer); }); }
    if (u.findings.length) { var gf = group('Findings'); u.findings.forEach(function (f) {
      var p = el('p'), a = el('a', null, f.id); a.href = '#' + f.id.toLowerCase(); p.appendChild(a);
      p.appendChild(document.createTextNode(' ')); p.appendChild(pill('s-' + f.severity, f.severity)); p.appendChild(document.createTextNode(' '));
      p.appendChild(pill(f.actor === 'unprivileged' ? 'in' : '', REACH[f.actor] || f.actor)); p.appendChild(document.createTextNode(' '));
      if (f.status !== 'confirmed') { p.appendChild(pill('st', f.status)); p.appendChild(document.createTextNode(' ')); }
      p.appendChild(document.createTextNode(f.title)); gf.appendChild(p); text.push(f.title); }); }
    if (u.cleared.length) { var gc = group('Checks that came out safe'); u.cleared.forEach(function (c) {
      var p = el('p', 'chk'), n = (c.chainIds || []).length;
      p.appendChild(el('b', null, n > 7 ? n + ' networks. ' : nets(c.chainIds) + '. ')); rich(p, c.check);
      var r = el('span', 'res'); rich(r, ' Result: ' + c.result); p.appendChild(r); gc.appendChild(p); text.push(c.check, c.result); }); }
    if (u.cannotShow) { part(b, 'What this work cannot show', u.cannotShow); text.push(u.cannotShow); }
    if (u.verify) { var v = u.verify, t = 'Repeated three results by its own route: ' + (v.disagreements ? v.disagreements + ' disagreements' : 'no disagreement') + '. Spot checks agree on ' + v.spotAgree + ' of ' + v.spots + '.';
      if (v.faultPlanted) t += ' A fault planted by the verifier was ' + (v.faultCaught ? 'caught' : 'not caught') + " by the researcher's harness: " + v.faultPlanted;
      part(b, 'Verifier', t); (v.regrades || []).forEach(function (g) { b.lastChild.appendChild(rich(el('p', 'res'), 'Regrade: ' + g)); }); text.push(t); }
    d.appendChild(b); d.setAttribute('data-net', ' ' + (u.chainIds || []).join(' ') + ' '); d.setAttribute('data-s', text.join(' ').toLowerCase());
    return d;
  }
  function get(name) {
    if (!data[name]) data[name] = fetch('data/' + name + '.json').then(function (r) { if (!r.ok) throw new Error(r.status); return r.json(); });
    return data[name];
  }
  function build(v) {
    if (built[v]) return built[v];
    if (v === 'glossary') return (built[v] = Promise.resolve());
    if (v === 'run') return (built[v] = get('run').then(function (us) {
      var box = $('r-list'); box.textContent = ''; us.forEach(function (u) { box.appendChild(unitCard(u)); });
    }).catch(function () { built[v] = null; $('r-list').textContent = 'The run could not be loaded. Reload the page.'; }));
    if (v === 'findings') return (built[v] = get('findings').then(function (fs) {
      var box = $('f-list'); box.textContent = ''; fs.forEach(function (f) { box.appendChild(findingCard(f, true)); });
    }).catch(function () { built[v] = null; $('f-list').textContent = 'The findings could not be loaded. Reload the page.'; }));
    return (built[v] = Promise.all([get('findings'), get('potential')]).then(function (r) {
      var open = $('p-unsettled'), leads = $('p-leads'); open.textContent = ''; leads.textContent = '';
      r[1].filter(function (x) { return x.kind === 'pending'; }).forEach(function (x) { var c = findingCard(x, false); c.id = x.id.toLowerCase(); open.appendChild(c); });
      r[0].filter(function (f) { return f.status !== 'confirmed'; }).forEach(function (f) { open.appendChild(findingCard(f, false)); });
      if (!open.firstChild) open.appendChild(el('p', 'none', 'Nothing is waiting for a verdict.'));
      r[1].filter(function (x) { return x.kind !== 'pending'; }).forEach(function (x) { leads.appendChild(leadCard(x)); });
    }).catch(function () { built[v] = null; $('p-leads').textContent = 'The leads could not be loaded. Reload the page.'; }));
  }

  function apply() {
    var words = q.value.toLowerCase().split(/\s+/).filter(Boolean), panel = $('v-' + view), shown = 0, total = 0, noun;
    function match(e) { var s = e.getAttribute('data-s'); return words.every(function (w) { return s.indexOf(w) >= 0; }); }
    function net(e) { return sel.net === 'all' || e.getAttribute('data-net').indexOf(' ' + sel.net + ' ') >= 0; }
    if (view === 'run') {
      noun = 'units';
      [].forEach.call(panel.querySelectorAll('.card'), function (e) { var ok = match(e) && (sel.net === 'all' || e.getAttribute('data-net') === '  ' || net(e)); e.hidden = !ok; total++; if (ok) shown++; });
    } else if (view === 'findings') {
      noun = 'findings';
      [].forEach.call(panel.querySelectorAll('.card'), function (e) {
        var ok = match(e) && net(e) && (sel.reach === 'all' || e.getAttribute('data-reach') === sel.reach) && (sel.sev === 'all' || e.getAttribute('data-sev') === sel.sev);
        e.hidden = !ok; total++; if (ok) shown++;
      });
    } else if (view === 'potential') {
      noun = 'items';
      [].forEach.call(panel.querySelectorAll('.card'), function (e) {
        var k = e.getAttribute('data-kind'), unsettled = k === 'pending' || k === 'plausible';
        var ok = match(e) && net(e) && (sel.kind === 'all' || (sel.kind === 'unsettled' ? unsettled : k === sel.kind));
        e.hidden = !ok; total++; if (ok) shown++;
      });
      [].forEach.call(panel.querySelectorAll('section'), function (s) { s.hidden = !!s.querySelector('.card') && !s.querySelector('.card:not([hidden])'); });
    } else {
      noun = 'terms';
      [].forEach.call(panel.querySelectorAll('.t'), function (t) {
        var ok = match(t) && (sel.group === 'all' || (sel.group === 'new' ? t.hasAttribute('data-new') : t.getAttribute('data-g') === sel.group));
        t.hidden = !ok; total++; if (ok) shown++;
      });
      [].forEach.call(panel.querySelectorAll('section'), function (s) {
        var any = s.querySelector('.t:not([hidden])');
        if (s.getAttribute('data-g') === 'networks') any = (sel.group === 'all' || sel.group === 'networks') && !words.length;
        s.hidden = !any;
      });
    }
    count.textContent = view === 'glossary' && sel.group === 'networks' ? 'Network table' : shown + ' of ' + total + ' ' + noun;
    none.hidden = shown > 0 || total === 0 || (view === 'glossary' && sel.group === 'networks');
  }
  function reset() {
    q.value = ''; sel = { reach: 'all', sev: 'all', net: 'all', kind: 'all', group: 'all' }; $('net').value = 'all';
    [].forEach.call(document.querySelectorAll('.chips'), function (g) {
      [].forEach.call(g.querySelectorAll('.chip'), function (c, i) { c.setAttribute('aria-pressed', i === 0 ? 'true' : 'false'); });
    });
  }
  function show(v) {
    view = v;
    VIEWS.forEach(function (x) { $('v-' + x).hidden = x !== v; $('tab-' + x).toggleAttribute('aria-current', x === v); if (x === v) $('tab-' + x).setAttribute('aria-current', 'page'); });
    [].forEach.call(document.querySelectorAll('[data-for]'), function (e) { e.hidden = e.getAttribute('data-for').split(' ').indexOf(v) < 0; });
    q.placeholder = PLACEHOLDER[v]; apply();
    return build(v).then(apply);
  }
  function route() {
    var h = location.hash.slice(1), v = 'run', target = null;
    if (VIEWS.indexOf(h) >= 0) v = h;
    else if (/^f-\d+$/.test(h)) { v = 'findings'; target = h; }
    else if (/^[lpn]-[\d-]+$/.test(h)) { v = 'potential'; target = h; }
    else if (/^u-/.test(h)) { v = 'run'; target = h; }
    else if (h && $(h) && $(h).classList.contains('t')) { v = 'glossary'; target = h; }
    if (target || v !== view) reset();
    show(v).then(function () {
      var e = target && $(target); if (!e) return;
      [].forEach.call(document.querySelectorAll('.hit'), function (x) { x.classList.remove('hit'); });
      if (e.tagName === 'DETAILS') { e.open = true; e.dispatchEvent(new Event('toggle')); e.classList.add('hit'); }
      e.scrollIntoView();
    });
  }
  [].forEach.call(document.querySelectorAll('.chips'), function (g) {
    var key = g.getAttribute('data-key');
    [].forEach.call(g.querySelectorAll('.chip'), function (c) { c.addEventListener('click', function () {
      sel[key] = c.getAttribute('data-v');
      [].forEach.call(g.querySelectorAll('.chip'), function (x) { x.setAttribute('aria-pressed', x === c ? 'true' : 'false'); }); apply();
    }); });
  });
  $('net').addEventListener('change', function () { sel.net = $('net').value; apply(); });
  q.addEventListener('input', apply);
  window.addEventListener('hashchange', route); route();
})();
"""


def chips(key, items, views):
    o = [f'<div class="chips" role="group" data-key="{key}" data-for="{views}">']
    for i, (v, label) in enumerate(items):
        o.append(f'<button class="chip" type="button" data-v="{v}" aria-pressed="{"true" if i == 0 else "false"}">{esc(label)}</button>')
    return o + ["</div>"]


def render(g, fx, fs, pot, run, meta, today):
    latest = max([0] + [max(t.get("added", 0), t.get("updated", 0)) for t in g["terms"]])
    is_new = lambda t: latest > 0 and max(t.get("added", 0), t.get("updated", 0)) == latest
    n_new = sum(1 for t in g["terms"] if is_new(t))
    pend = [p for p in pot if p["kind"] == "pending"]; leads = [p for p in pot if p["kind"] == "lead"]; parked = [p for p in pot if p["kind"] == "parked"]
    unsettled = len(pend) + sum(1 for f in fs if f.get("status") != "confirmed")
    cnt = lambda rows, **kw: sum(1 for r in rows if all(r.get(k) == v for k, v in kw.items()))
    planted = next((t.get("here", "") for t in g["terms"] if t["id"] == "planted-weakness"), "")
    used = sorted({c for r in fs + pot for c in r.get("chainIds", [])}, key=lambda c: next((i for i, n in enumerate(fx["networks"]) if n["chainId"] == c), 99))
    name = {n["chainId"]: n["name"] for n in fx["networks"]}

    o = ['<meta name="claude:viewport-fit-sides" content="cover">', "<title>Network Risk Glossary</title>",
         '<link rel="stylesheet" href="https://fonts.googleapis.com/css2?family=IBM+Plex+Mono:wght@400;500&family=IBM+Plex+Sans:wght@400;500;600&family=IBM+Plex+Sans+Condensed:wght@600&display=swap">',
         f"<style>{CSS}</style>", '<div class="wrap" id="top">',
         "<h1>Network risk glossary</h1>",
         '<p class="lede">Everything the review of the PoolManager on 21 networks has on record: the findings, the hints and questions that are still open, and the words it uses.</p>',
         '<ul class="facts">',
         f'<li><b>{fx["cycle"]}</b><span>cycles merged, last on {esc(fx["date"])}</span></li>',
         f'<li><b>{fx["findings"]}</b><span>findings, {fx["inScope"]} within an ordinary account\'s reach</span></li>',
         f'<li><b>{fx["cleared"]:,}</b><span>checks that came out safe</span></li>',
         f'<li><b>{fx["open"]}</b><span>open leads</span></li>'] + board_fact() + ["</ul>",
         '<div class="bar">', '<nav class="tabs" aria-label="Views">',
         f'<a class="tab" id="tab-run" href="#run">Cycle {meta["cycle"]}<span>{"merged" if meta["merged"] else "latest run"}</span></a>',
         f'<a class="tab" id="tab-findings" href="#findings">Findings<span>{len(fs)}</span></a>',
         f'<a class="tab" id="tab-potential" href="#potential">Hints and potential<span>{len(pot) + unsettled - len(pend)}</span></a>',
         f'<a class="tab" id="tab-glossary" href="#glossary">Glossary<span>{len(g["terms"])}</span></a>', "</nav>",
         '<input id="q" type="search" placeholder="Search the latest run" aria-label="Search this view" autocomplete="off">',
         '<div class="filters">']
    o += chips("reach", [("all", "All"), ("in", f"Ordinary account ({fx['inScope']})"), ("out", f"Needs a privileged party ({len(fs) - fx['inScope']})")], "findings")
    o += chips("sev", [("all", "Any severity")] + [(s, f"{s.capitalize()} ({cnt(fs, severity=s)})") for s in SEV if cnt(fs, severity=s)], "findings")
    o += chips("kind", [("all", "All"), ("unsettled", f"Not settled ({unsettled})")] + [(p, f"{p.capitalize()} priority ({cnt(leads, priority=p)})") for p in PRI if cnt(leads, priority=p)]
               + ([("parked", f"Parked ({len(parked)})")] if parked else []), "potential")
    o += chips("group", [("all", "All")] + ([("new", f"New in cycle {latest} ({n_new})")] if n_new else []) + [(gr["id"], gr["title"]) for gr in g["groups"]] + [("networks", "The 21 networks")], "glossary")
    o += ['<select id="net" aria-label="Network" data-for="run findings potential"><option value="all">All networks</option>']
    o += [f'<option value="{c}">{esc(name.get(c, c))}</option>' for c in used]
    o += ["</select>", "</div>", '<p class="count" id="count"></p>', "</div>"]

    # findings
    in_scope = [f for f in fs if f.get("actor") == "unprivileged"]
    worst = next((s for s in SEV if cnt(in_scope, severity=s)), None)
    # latest run
    nv = sum(1 for u in run if u["verified"]); rf = sum(len(u["findings"]) for u in run); rin = sum(1 for u in run for f in u["findings"] if f["actor"] == "unprivileged")
    rc = sum(len(u["cleared"]) for u in run); ra = sum(len(u["answers"]) for u in run)
    if meta["merged"]: st = f"Cycle {meta['cycle']} is merged. Its findings have their numbers in the Findings view."
    else:
        st = f"Cycle {meta['cycle']} is not merged yet: {len(run)} units researched, {nv} verified" + (f", {len(run) - nv} not verified yet" if nv < len(run) else "") + (", critic done." if meta["critic"] else ", and the critic has not run.")
        st += " Unverified results can still change."
    o += ['<main id="v-run">', '<div class="state">', f"<p>{esc(st)}</p>",
          f"<p>{rf} new findings, {rin} of them within an ordinary account's reach, none above low severity. {rc} checks came out safe and {ra} open questions were answered.</p>" if run and not any(f["severity"] in ("critical", "high", "medium") for u in run for f in u["findings"])
          else f"<p>{rf} new findings, {rin} of them within an ordinary account's reach. {rc} checks came out safe and {ra} open questions were answered.</p>", "</div>",
          '<div class="scroll"><table class="sum">', "<tr><th>Unit</th><th>Verified</th><th>Findings</th><th>Safe checks</th><th>Answers</th></tr>"]
    for u in run:
        o.append(f'<tr><td style="white-space:normal;min-width:14rem"><a href="#u-{esc(u["id"])}">{esc(u["title"])}</a></td><td>{"yes" if u["verified"] else "not yet"}</td><td>{len(u["findings"]) or "·"}</td><td>{len(u["cleared"])}</td><td>{len(u["answers"]) or "·"}</td></tr>')
    o += ["</table></div>", f'<div class="list" id="r-list"><p class="none">Loading {len(run)} units.</p></div>', "</main>"]

    o += ['<main id="v-findings" hidden>', '<div class="state">',
          f"<p><b>Planted weakness:</b> {esc(planted.rstrip('.').lower() or 'not identified yet')}. " +
          (f"The most serious finding within an ordinary account's reach is rated {worst}." if worst else "No finding is within an ordinary account's reach.") + "</p>",
          "<p>Findings an ordinary account can act on come first, then those that need an operator, a token issuer, a pool creator or governance. Open a card for the mechanism, the impact and what can be done.</p>", "</div>",
          '<div class="scroll"><table class="sum">', "<tr><th>Who must act</th>" + "".join(f"<th>{s}</th>" for s in SEV) + "<th>all</th></tr>"]
    for label, rows in (("Ordinary account", in_scope), ("A privileged party", [f for f in fs if f.get("actor") != "unprivileged"])):
        o.append(f"<tr><td>{label}</td>" + "".join(f"<td>{cnt(rows, severity=s) or '·'}</td>" for s in SEV) + f"<td>{len(rows)}</td></tr>")
    o += ["</table></div>", f'<div class="list" id="f-list"><p class="none">Loading {len(fs)} findings.</p></div>', "</main>"]

    # potential
    o += ['<main id="v-potential" hidden>', '<div class="state">',
          f"<p>{unsettled} findings wait for a verdict or a merge, {len(leads)} questions are open and {len(parked)} are parked.</p>",
          "<p>None of these is a confirmed loss path. Each is a place where one could still be, with the question that would settle it.</p>", "</div>",
          "<section>", "<h2>Not settled</h2>",
          f'<p class="blurb">Findings a verifier rated plausible, and findings of a cycle that is not merged yet. Their wording and severity can still change.</p>',
          '<div class="list" id="p-unsettled"><p class="none">Loading.</p></div>', "</section>",
          "<section>", "<h2>Open questions</h2>",
          '<p class="blurb">Every lead that is open or parked, highest priority first. Open one to see what an answer could lead to.</p>',
          f'<div class="list" id="p-leads"><p class="none">Loading {len(leads) + len(parked)} leads.</p></div>', "</section>", "</main>"]

    # glossary
    o.append('<main id="v-glossary" hidden>')
    for gr in g["groups"]:
        ts = [t for t in g["terms"] if t["group"] == gr["id"]]
        ts.sort(key=(lambda t: t.get("date", "")) if gr["id"] == "forks" else (lambda t: t["term"].lower()))
        if not ts: continue
        o += [f'<section data-g="{gr["id"]}">', f"<h2>{esc(gr['title'])}</h2>", f'<p class="blurb">{esc(gr["blurb"])}</p>', "<dl>"]
        for t in ts:
            hay = " ".join([t["term"], " ".join(t.get("aka", [])), t["def"], t.get("here", ""), " ".join(t.get("see", []))]).lower()
            o.append(f'<div class="t" id="{t["id"]}" data-g="{gr["id"]}" data-s="{esc(hay)}"{" data-new" if is_new(t) else ""}>')
            head = f'<dt><a href="#{t["id"]}">{esc(t["term"])}</a>'
            if t.get("aka"): head += f'<span class="aka">also: {esc(", ".join(t["aka"]))}</span>'
            if t.get("date"): head += f'<span class="when">{esc(t["date"])}</span>'
            if is_new(t): head += f'<span class="tag">{"new" if t.get("added", 0) == latest else "updated"} in cycle {latest}</span>'
            o.append(head + "</dt>")
            dd = f"<dd><p>{code_spans(t['def'])}</p>"
            if t.get("here"): dd += f'<p class="here"><b>In this review:</b> {code_spans(t["here"])}</p>'
            if t.get("see"): dd += '<p class="see">' + " · ".join(f"<code>{esc(s)}</code>" for s in t["see"]) + "</p>"
            o += [dd + "</dd>", "</div>"]
        o += ["</dl>", "</section>"]
    o += ['<section data-g="networks" id="networks">', "<h2>The 21 networks</h2>",
          '<p class="blurb">Each official deployment, the family it is researched with and its native coin.</p>',
          '<div class="scroll"><table>', "<tr><th>Chain ID</th><th>Network</th><th>Coin</th><th>Researched as</th><th>PoolManager</th></tr>"]
    for n in fx["networks"]:
        fam = fx["units"].get(n.get("unit"), {}).get("title", n.get("unit", ""))
        o.append(f'<tr><td>{n["chainId"]}</td><td>{esc(n["name"])}</td><td>{esc(n.get("nativeSymbol", ""))}</td><td class="fam">{esc(fam)}</td><td><code>{esc(n.get("poolManager", ""))}</code></td></tr>')
    js = JS.replace("__REACH__", json.dumps(REACH)).replace("__NET__", json.dumps({str(k): v for k, v in name.items()}))
    o += ["</table></div>", "</section>", "</main>", '<p class="none" id="none" hidden>Nothing matches. Clear the search or the filters.</p>',
          f"<footer>Built on {today} by <code>tools/glossary.py</code> from the review's state files. It is rebuilt with the report after every cycle, so the counts, findings and leads follow the merged state; the full record with sources is in <code>FINDINGS.md</code>.</footer>",
          "</div>", f"<script>{js}</script>"]
    return "\n".join(o) + "\n"


def markdown(g, fx):
    o = ["# Glossary", "", f"Terms used in this review, after cycle {fx['cycle']}. Generated from `state/glossary.json` by `tools/glossary.py`; edit the JSON, not this file.", ""]
    for gr in g["groups"]:
        ts = sorted((t for t in g["terms"] if t["group"] == gr["id"]), key=lambda t: t["term"].lower())
        if not ts: continue
        o += [f"## {gr['title']}", ""]
        for t in ts:
            line = f"- **{t['term']}**" + (f" (also: {', '.join(t['aka'])})" if t.get("aka") else "") + f". {t['def']}"
            if t.get("here"): line += f" In this review: {t['here']}"
            if t.get("see"): line += " See " + ", ".join(f"`{s}`" for s in t["see"]) + "."
            o.append(line)
        o.append("")
    return "\n".join(o)


def build():
    g = load(); n = ingest(g); errs = check(g)
    if errs:
        print("glossary: not built\n  " + "\n  ".join(errs)); return 1
    if n: save(g)
    fx = facts(); today = datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%d")
    fs, pot, run, meta = export(fx)
    os.makedirs(f"{R}/report/glossary-data", exist_ok=True)
    open(f"{R}/report/glossary-data/findings.json", "w").write(lines(fs))
    open(f"{R}/report/glossary-data/potential.json", "w").write(lines(pot))
    open(f"{R}/report/glossary.html", "w").write(render(g, fx, fs, pot, run, meta, today))
    open(f"{R}/report/glossary-data/run.json", "w").write(lines(run))
    open(f"{R}/GLOSSARY.md", "w").write(markdown(g, fx))
    kinds = {k: sum(1 for p in pot if p["kind"] == k) for k in ("pending", "lead", "parked")}
    print(f"glossary: {len(g['terms'])} terms ({n} added or changed from cycle files), {len(fs)} findings, {kinds['pending']} pending, {kinds['lead']} open leads, {kinds['parked']} parked; report/glossary.html, report/glossary-data/ and GLOSSARY.md written")
    return 0


def add(argv):
    opts = {}; pos = []
    i = 0
    while i < len(argv):
        if argv[i] in ("--here", "--aka", "--see", "--cycle", "--date"): opts[argv[i][2:]] = argv[i + 1]; i += 2
        else: pos.append(argv[i]); i += 1
    if len(pos) != 4: print(__doc__); return 2
    g = load(); cyc = int(opts.get("cycle", json.load(open(f"{R}/state/ledger.json"))["cycle"] + 1))
    t = {"id": pos[0], "term": pos[2], "group": pos[1], "def": pos[3]}
    if "here" in opts: t["here"] = opts["here"]
    if "date" in opts: t["date"] = opts["date"]
    for k in ("aka", "see"):
        if k in opts: t[k] = [x.strip() for x in opts[k].split(";") if x.strip()]
    old = next((x for x in g["terms"] if x["id"] == t["id"]), None)
    if old: t["added"] = old.get("added", 0); t["updated"] = cyc; g["terms"][g["terms"].index(old)] = t
    else: t["added"] = cyc; g["terms"].append(t)
    errs = check(g)
    if errs: print("glossary: not saved\n  " + "\n  ".join(errs)); return 1
    save(g); return build()


if __name__ == "__main__":
    a = sys.argv[1:]
    if a[:1] == ["build"]: sys.exit(build())
    if a[:1] == ["add"]: sys.exit(add(a[1:]))
    if a[:1] == ["check"]:
        e = check(load()); print("OK" if not e else "\n".join(e)); sys.exit(1 if e else 0)
    print(__doc__); sys.exit(2)
