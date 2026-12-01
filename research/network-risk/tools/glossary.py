"""Glossary of the network risk review: one JSON file of terms, rendered to a page and to Markdown.

The terms live in state/glossary.json. This tool folds in any terms a cycle proposed, checks them,
and writes report/glossary.html (the page that is published) and GLOSSARY.md. The page header takes
its numbers from state/, so a rebuild after every merge keeps it current without editing anything.

Usage:
  glossary.py build
      Fold in cycles/NNN/glossary.json files, check, write report/glossary.html and GLOSSARY.md.
      tools/report.py runs this at the end, so the normal cycle needs no extra step.
  glossary.py add <id> <group> "<term>" "<definition>" [--here "..."] [--aka "a;b"] [--see "x;y"] [--cycle N]
      Add a term, or replace the one with that id, then build.
  glossary.py check
      Check only. Exit status 1 on any problem.

A cycle proposes terms by writing cycles/NNN/glossary.json: a JSON list of objects with "id", "group",
"term", "def" and optionally "here", "aka" (list), "see" (list). A term with a new id is added and
marked as new in cycle NNN. A term whose id exists is replaced when the cycle is newer than its last
change. Groups: review, evidence, pool, math, evm, clients, forks.

Only the standard library is used.
"""
import datetime, glob, html, json, os, re, sys

R = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC = f"{R}/state/glossary.json"
RESERVED = {"settings", "sidebar", "customize", "upgrade", "downloads", "networks", "top"}
BAD = re.compile(r"[—–]|\b(crucial|robust|landscape|pivotal|delve|testament|seamless|leverag\w+)\b", re.I)
FIELDS = ("term", "group", "def", "here", "aka", "see", "date")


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
        if not re.fullmatch(r"[a-z0-9][a-z0-9-]*", i) or i in RESERVED or i.startswith("comment-"): errs.append(f"{i!r}: id must be lowercase letters, digits and hyphens, and not a reserved name")
        if i in seen: errs.append(f"{i}: id used twice")
        seen.add(i)
        if t.get("group") not in groups: errs.append(f"{i}: unknown group {t.get('group')!r}")
        if not t.get("term") or not t.get("def"): errs.append(f"{i}: term and def are required")
        for k in ("term", "def", "here"):
            m = BAD.search(t.get(k) or "")
            if m: errs.append(f"{i}: style guide rules out {m.group(0)!r} in {k}")
    return errs


def facts():
    L = json.load(open(f"{R}/state/ledger.json"))
    F = json.load(open(f"{R}/state/findings.json"))["findings"]
    C = json.load(open(f"{R}/state/cleared.json")); C = C.get("cleared", C) if isinstance(C, dict) else C
    N = json.load(open(f"{R}/state/networks.json"))["networks"]
    leads = L["leads"] if isinstance(L["leads"], list) else list(L["leads"].values())
    live = [f for f in F if f.get("status") != "refuted"]
    return {
        "cycle": L["cycle"], "date": (L.get("history") or [{}])[-1].get("date", ""),
        "findings": len(live), "inScope": sum(1 for f in live if f.get("actor") == "unprivileged"),
        "cleared": len(C), "open": sum(1 for x in leads if x.get("status") == "open"),
        "units": L["units"], "networks": N,
    }


def esc(s): return html.escape(str(s), quote=True)


def code_spans(s):
    """Escape, then set file paths, slots, ids and call names in the monospace face."""
    s = esc(s)
    pat = r"(\b(?:src|tools|state|cycles|workflow|report)/[\w./<>&;:-]*\w|\b[A-Z][A-Z_]*\.md\b|\b[FL]-\d{2,4}\b|\bpc \d+\b|\b0x[0-9a-fA-F]+\b|\beth_\w+\b|\bdebug_\w+\b|\b\w+\.(?:json|py|js|wasm|sol)\b)"
    return re.sub(pat, r"<code>\1</code>", s)


CSS = """
/* Layout: one reading column; a sticky search and group bar; terms as a definition list under group headings. */
:root {
  --bg: #f5f8f7; --surface: #ffffff; --fg: #15201e; --muted: #56655f; --rule: #d6dfdc;
  --accent: #0b6b60; --accent-soft: #dcefeb; --new: #8a5200; --new-soft: #fbe9c9;
  --font-text: "IBM Plex Sans", system-ui, -apple-system, "Segoe UI", sans-serif;
  --font-head: "IBM Plex Sans Condensed", "IBM Plex Sans", system-ui, sans-serif;
  --font-mono: "IBM Plex Mono", ui-monospace, "SFMono-Regular", Menlo, Consolas, monospace;
}
@media (prefers-color-scheme: dark) { :root:not([data-theme="light"]) {
  --bg: #0f1514; --surface: #161e1c; --fg: #e4ebe9; --muted: #98a7a2; --rule: #2a3633;
  --accent: #5fcabb; --accent-soft: #17332f; --new: #f0b860; --new-soft: #3a2c10; color-scheme: dark } }
:root[data-theme="dark"] {
  --bg: #0f1514; --surface: #161e1c; --fg: #e4ebe9; --muted: #98a7a2; --rule: #2a3633;
  --accent: #5fcabb; --accent-soft: #17332f; --new: #f0b860; --new-soft: #3a2c10; color-scheme: dark }
body { background: var(--bg); color: var(--fg); font: 16px/1.55 var(--font-text); }
body::before { content: ""; position: fixed; inset: 0 0 auto; height: env(safe-area-inset-top, 0px); z-index: 10; background: var(--bg); }
.wrap { max-width: 46rem; margin: 0 auto; padding-block: 2rem 4rem; padding-left: max(16px, env(safe-area-inset-left, 0px)); padding-right: max(16px, env(safe-area-inset-right, 0px)); }
code { font: 0.86em var(--font-mono); overflow-wrap: anywhere; }
h1 { font: 600 2rem/1.15 var(--font-head); margin: 0 0 .4rem; text-wrap: balance; }
.lede { color: var(--muted); margin: 0 0 1rem; max-width: 40rem; }
.facts { display: flex; flex-wrap: wrap; gap: .35rem 1.4rem; margin: 0 0 1.4rem; padding: 0; list-style: none; font-variant-numeric: tabular-nums; }
.facts li { display: flex; gap: .4rem; align-items: baseline; }
.facts b { font: 600 1.15rem var(--font-head); }
.facts span { color: var(--muted); font-size: .9rem; }
.bar { position: sticky; top: env(safe-area-inset-top, 0px); z-index: 5; background: var(--bg); padding-block: .6rem; border-bottom: 1px solid var(--rule); display: flex; flex-direction: column; gap: .55rem; }
#q { width: 100%; box-sizing: border-box; font: 1rem var(--font-text); color: var(--fg); background: var(--surface); border: 1px solid var(--rule); border-radius: 6px; padding: .55rem .7rem; }
#q:focus-visible, .chip:focus-visible, a:focus-visible { outline: 2px solid var(--accent); outline-offset: 2px; }
.chips { display: flex; flex-wrap: wrap; gap: .35rem; }
.chip { font: 500 .82rem var(--font-text); color: var(--muted); background: transparent; border: 1px solid var(--rule); border-radius: 999px; padding: .2rem .7rem; cursor: pointer; }
.chip[aria-pressed="true"] { color: var(--accent); background: var(--accent-soft); border-color: var(--accent); }
.count { color: var(--muted); font-size: .85rem; margin: 0; font-variant-numeric: tabular-nums; }
section { margin-top: 2.2rem; }
h2 { font: 600 1.3rem/1.2 var(--font-head); margin: 0; }
.blurb { color: var(--muted); margin: .15rem 0 .2rem; font-size: .92rem; }
dl { margin: 0; }
.t { padding: .95rem 0; border-top: 1px solid var(--rule); scroll-margin-top: 8.5rem; }
.t:target { background: var(--accent-soft); margin-inline: -.6rem; padding-inline: .6rem; border-radius: 6px; border-top-color: transparent; }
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
@media (max-width: 30rem) { h1 { font-size: 1.6rem } .t { scroll-margin-top: 11rem } }
"""

JS = """
(function () {
  var q = document.getElementById('q'), chips = [].slice.call(document.querySelectorAll('.chip')),
      terms = [].slice.call(document.querySelectorAll('.t')), secs = [].slice.call(document.querySelectorAll('section[data-g]')),
      count = document.getElementById('count'), none = document.getElementById('none'), group = 'all';
  function apply() {
    var words = q.value.toLowerCase().split(/\\s+/).filter(Boolean), shown = 0;
    terms.forEach(function (t) {
      var ok = (group === 'all' || (group === 'new' ? t.hasAttribute('data-new') : t.getAttribute('data-g') === group)) &&
               words.every(function (w) { return t.getAttribute('data-s').indexOf(w) >= 0; });
      t.hidden = !ok; if (ok) shown++;
    });
    secs.forEach(function (s) {
      var any = s.querySelector('.t:not([hidden])');
      if (s.getAttribute('data-g') === 'networks') any = (group === 'all' || group === 'networks') && !words.length;
      s.hidden = !any;
    });
    count.textContent = group === 'networks' ? 'Network table' : shown + ' of ' + terms.length + ' terms';
    none.hidden = shown > 0 || !secs.every(function (s) { return s.hidden; });
  }
  chips.forEach(function (c) { c.addEventListener('click', function () {
    group = c.getAttribute('data-g'); chips.forEach(function (x) { x.setAttribute('aria-pressed', x === c ? 'true' : 'false'); }); apply();
  }); });
  q.addEventListener('input', apply);
  function reveal() {
    var el = location.hash.length > 1 && document.getElementById(location.hash.slice(1));
    if (el && el.hidden) { q.value = ''; chips[0].click(); el.scrollIntoView(); }
  }
  window.addEventListener('hashchange', reveal); apply(); reveal();
})();
"""


def render(g, fx, today):
    latest = max([0] + [max(t.get("added", 0), t.get("updated", 0)) for t in g["terms"]])
    is_new = lambda t: latest > 0 and max(t.get("added", 0), t.get("updated", 0)) == latest
    n_new = sum(1 for t in g["terms"] if is_new(t))
    o = ['<meta name="claude:viewport-fit-sides" content="cover">', "<title>Network Risk Glossary</title>",
         '<link rel="stylesheet" href="https://fonts.googleapis.com/css2?family=IBM+Plex+Mono&family=IBM+Plex+Sans:wght@400;500;600&family=IBM+Plex+Sans+Condensed:wght@600&display=swap">',
         f"<style>{CSS}</style>", '<div class="wrap" id="top">',
         "<h1>Network risk glossary</h1>",
         '<p class="lede">The words this review of the PoolManager on 21 networks uses, each with what it means and why it matters here.</p>',
         '<ul class="facts">',
         f'<li><b>{fx["cycle"]}</b><span>cycles merged, last on {esc(fx["date"])}</span></li>',
         f'<li><b>{fx["findings"]}</b><span>findings, {fx["inScope"]} within an ordinary account\'s reach</span></li>',
         f'<li><b>{fx["cleared"]:,}</b><span>checks that came out safe</span></li>',
         f'<li><b>{fx["open"]}</b><span>open leads</span></li>', "</ul>",
         '<div class="bar">', '<input id="q" type="search" placeholder="Search terms and definitions" aria-label="Search the glossary" autocomplete="off">',
         '<div class="chips" role="group" aria-label="Show one group">', '<button class="chip" type="button" data-g="all" aria-pressed="true">All</button>']
    if n_new: o.append(f'<button class="chip" type="button" data-g="new" aria-pressed="false">New in cycle {latest} ({n_new})</button>')
    for gr in g["groups"]: o.append(f'<button class="chip" type="button" data-g="{gr["id"]}" aria-pressed="false">{esc(gr["title"])}</button>')
    o += ['<button class="chip" type="button" data-g="networks" aria-pressed="false">The 21 networks</button>', "</div>",
          f'<p class="count" id="count">{len(g["terms"])} of {len(g["terms"])} terms</p>', "</div>"]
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
    o += ["</table></div>", "</section>", '<p class="none" id="none" hidden>No term matches. Clear the search or choose All.</p>',
          f"<footer>Built on {today} from <code>state/glossary.json</code> by <code>tools/glossary.py</code>. It is rebuilt with the report after every cycle; numbers at the top come from the merged state.</footer>",
          "</div>", f"<script>{JS}</script>"]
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
    os.makedirs(f"{R}/report", exist_ok=True)
    open(f"{R}/report/glossary.html", "w").write(render(g, fx, today))
    open(f"{R}/GLOSSARY.md", "w").write(markdown(g, fx))
    print(f"glossary: {len(g['terms'])} terms ({n} added or changed from cycle files); report/glossary.html and GLOSSARY.md written")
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
