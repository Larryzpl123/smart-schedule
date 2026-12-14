"""Fall 2026 final assessments: Wed Dec 16 - Fri Dec 18, the school's schedule.

  Wed 16  Science 8:30-10 | Tech & Design 11-12:30 | UF English 1:30-3
  Thu 17  UF History 8:30-10 | Art 11-12:30 | Math 1:30-3
  Fri 18  Language 8:30-10 | Computer Science 11-12:30 | Make-ups 1:30-3

Upper form = 11, 12; the lower form (9, 10) has History and English the other
way round (History Wed afternoon, English Thu morning). Finals days are not
cycle days, the student's classes are not drawn on them, and the days before
them are untouched."""
import os, subprocess, sys, tempfile, time
from ssa_testkit import CHROMIUM, ready, renders, settle, wait_up

APP_DIR = os.environ.get("SSA_APP") or os.path.abspath(
    os.path.join(os.path.dirname(os.path.abspath(__file__)), os.pardir))

WORK = tempfile.mkdtemp(prefix="ssa_fin_")
DB = os.path.join(WORK, "d", "schedule.db")
PORT = "5233"
env = dict(os.environ, DB_PATH=DB, SECRET_KEY="fintest", ADMIN_PASSWORD="apw",
           FLASK_RUN_PORT=PORT)
for k in ("SMTP_HOST", "SMTP_USER", "SMTP_PASS"):
    env.pop(k, None)

srv = subprocess.Popen(
    [sys.executable, "-c", f"import app; app.app.run(port={PORT}, debug=False)"],
    cwd=APP_DIR, env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
wait_up(PORT)

FAIL = []
def ck(c, l):
    print(("  PASS  " if c else "  FAIL  ") + l)
    if not c:
        FAIL.append(l)

BASE = "http://127.0.0.1:" + PORT
def student(form):
    return f"""Jane Doe
{form}

@term Fall 2026 = 08.25-01.15
A - Game Design - CS300 - 4 - Ms. Rivera - GH 043 - orange - Ea
B - Art Core - AR100 - 2 - Ms. Delgado - BC Studio - cyan - Ea
C - French 3 - FR300 - 1 - Mr. Okafor - R 310 - purple - Ea
D - Adv. Biology - BI400 - 1 - Mr. Bennett - MC 222 - green - La
E - Playwriting - EN424A - 1 - Ms. Ferraro - R 110 - blue - La
F - Linear Algebra - MA514 - 2 - Mr. Halvorsen - R 202 - red - La
G - Adv. Biology - BI400 - 1 - Mr. Bennett - MC 222 - green - La
H - Revolution in Ancient Rome - HI445 - 1 - Mr. Lindqvist - R 205 - yellow - Ea

@pref time_format = 24h
"""

DAY = """k => { const c = document.querySelector(`#gbody .col[data-k='${k}']`);
  const h = Array.from(document.querySelectorAll('#ghead .dcell')).find(x => x.textContent.includes(k.slice(5).replace('-', ' ')) );
  return { blocks: c ? Array.from(c.querySelectorAll('.block:not(.dayfull)')).map(b =>
             b.querySelector('.bname').textContent + ' ' + (b.querySelector('.btime') || {}).textContent) : null,
           // a final: its big name is the student's course, the department on its own
           // small line (.bnum, where a class shows "AR100 · 2") -- or the name itself,
           // when the block already carries the school's label
           labeled: c ? Array.from(c.querySelectorAll('.block:not(.dayfull)')).map(b =>
             ((b.querySelector('.bnum') || b.querySelector('.bname')).textContent) + ' | ' + b.querySelector('.bname').textContent
             + ' | ' + (b.querySelector('.btime') || {}).textContent + (b.classList.contains('ghost') ? ' | ghost' : '')) : null,
           info: (typeof DAYMAP !== 'undefined' && DAYMAP[k]) ? DAYMAP[k] : null }; }"""

try:
    from playwright.sync_api import sync_playwright

    with sync_playwright() as pw:
        b = pw.chromium.launch(**CHROMIUM)
        errs = []
        res = {}
        for form in ("27 - Junior", "29 - Freshman"):
            pg = b.new_page(viewport={"width": 1280, "height": 1000})
            pg.on("pageerror", lambda e: errs.append(str(e)))
            pg.clock.install(time="2026-12-16T14:00:00Z")
            pg.goto(BASE + "/local/app")
            pg.evaluate("s=>{localStorage.setItem('ssa-local-schedule',s);"
                        "localStorage.setItem('ssa-local-install','off');"
                        "localStorage.setItem('ssa-local-remind','off');}", student(form))
            pg.reload()
            pg.wait_for_selector("#gbody .col", timeout=8000)
            ready(pg)
            res[form] = {k: pg.evaluate(DAY, k) for k in
                         ("2026-12-14", "2026-12-15", "2026-12-16", "2026-12-17", "2026-12-18")}
            if form == "27 - Junior":
                res["colors"] = pg.evaluate("""() => { const out = {};
                  document.querySelectorAll('#gbody .block:not(.dayfull)').forEach(b => {
                    const dep = (b.querySelector('.bnum') || {}).textContent || '';
                    const n = (dep.endsWith('Assessment') ? dep : b.querySelector('.bname').textContent).split(' ')[0];
                    out[n] = getComputedStyle(b).backgroundColor; });
                  return out; }""")
            pg.close()

        up, low = res["27 - Junior"], res["29 - Freshman"]
        FIN = ("2026-12-16", "2026-12-17", "2026-12-18")
        ck(all(up[k]["info"] and up[k]["info"]["type"] == "finals" for k in FIN),
           f"Dec 16, 17 and 18 are finals days ({[up[k]['info'] and up[k]['info']['type'] for k in FIN]})")
        ck(all(up[k]["info"]["cycle"] is None for k in FIN), "and not cycle days")

        def has(day, name, t):
            return any(x.startswith(name) and t in x for x in day["labeled"])
        # the whole timetable, upper form
        want = {"2026-12-16": [("Science Assessment", "08:30"), ("Tech & Design Assessment", "11:00"), ("English Assessment", "13:30")],
                "2026-12-17": [("History Assessment", "08:30"), ("Art Assessment", "11:00"), ("Math Assessment", "13:30")],
                "2026-12-18": [("World Language Assessment", "08:30"), ("Computer Science Assessment", "11:00"), ("Conflict / Make-up", "13:30")]}
        for k, papers in want.items():
            ck(all(has(up[k], n, t) for n, t in papers) and len(up[k]["blocks"]) == 3,
               f"upper former, {k}: {', '.join(n.split(' Assessment')[0] + ' ' + t for n, t in papers)} ({up[k]['blocks']})")
        ck(not any(x.startswith("History Assessment") for x in up["2026-12-16"]["labeled"])
           and not any(x.startswith("English Assessment") for x in up["2026-12-17"]["labeled"]),
           "and not the lower formers' papers")
        # an ordinary class's small line is its period and lunch track ("H - Ea");
        # a final's is its department -- so this holds now finals carry course names
        import re as _re
        ck(not [x for k in FIN for x in up[k]["labeled"] if _re.search(r"[A-H] - (Ea|La)", x)],
           f"no ordinary classes drawn on finals days ({[x for k in FIN for x in up[k]['labeled'] if _re.search(r'[A-H] - (Ea|La)', x)]})")
        # lower form: History and English swapped, everything else the same
        ck(has(low["2026-12-16"], "History Assessment", "13:30") and has(low["2026-12-17"], "English Assessment", "08:30")
           and not any(x.startswith("English Assessment") for x in low["2026-12-16"]["labeled"])
           and not any(x.startswith("History Assessment") for x in low["2026-12-17"]["labeled"]),
           f"9th grade: History Wed afternoon, English Thu morning ({low['2026-12-16']['blocks']}, {low['2026-12-17']['blocks']})")
        ck(has(low["2026-12-16"], "Science Assessment", "08:30") and has(low["2026-12-18"], "World Language Assessment", "08:30"),
           "and the shared papers at the same times")
        # (the live site also has admin anchors in its database, so the exact
        # day numbers differ here; what matters is that the days before stay
        # ordinary, consecutive cycle days)
        before, mon = up["2026-12-15"], up["2026-12-14"]
        ck(before["info"] and before["info"]["cycle"] and len(before["blocks"]) >= 5,
           f"Tue Dec 15 is still an ordinary school day ({before['info'] and before['info']['cycle']}, {len(before['blocks'])} blocks)")
        ck(mon["info"]["cycle"] and (mon["info"]["cycle"] % 8) + 1 == before["info"]["cycle"],
           f"Mon-Tue run on as consecutive cycle days ({mon['info']['cycle']} .. {before['info']['cycle']})")

        # each final in its subject's colour: the student's own class colour
        # for that department (History yellow, Math red...), not all pink
        cols = res.get("colors", {})
        ck(cols.get("History") == cols.get("Revolution") and cols.get("Math") == cols.get("Linear")
           and cols.get("Tech") and cols.get("Science")
           and cols.get("English") == cols.get("Playwriting") and len({cols.get("History"), cols.get("Math"), cols.get("English")}) == 3,
           f"finals take their subject's class colour ({cols})")
        # ---- named after the student's own course, department in the small line ----
        def named(day, dept):
            r = [x.split(" | ") for x in day["labeled"] if x.startswith(dept)]
            return (r[0][1], len(r[0]) > 3) if r else (None, None)
        got = {d: named(up[k], d) for k, d in (("2026-12-17", "History Assessment"), ("2026-12-16", "Science Assessment"),
               ("2026-12-17", "Math Assessment"), ("2026-12-16", "English Assessment"), ("2026-12-18", "World Language Assessment"),
               ("2026-12-17", "Art Assessment"), ("2026-12-18", "Computer Science Assessment"), ("2026-12-16", "Tech & Design Assessment"))}
        ck(got["History Assessment"] == ("Revolution in Ancient Rome Final", False)
           and got["Math Assessment"] == ("Linear Algebra Final", False)
           and got["English Assessment"] == ("Playwriting Final", False)
           and got["World Language Assessment"] == ("French 3 Final", False)
           and got["Art Assessment"] == ("Art Core Final", False)
           and got["Computer Science Assessment"] == ("Game Design Final", False),
           f"each final is named after the student's own course, the department in the small line ({got})")
        ck(got["Science Assessment"] == ("Adv. Biology Final", False),
           f"a course that meets twice (Adv. Biology, D and G) is named once ({got['Science Assessment']})")
        ck(got["Tech & Design Assessment"] == ("Tech & Design Assessment", True),
           f"a department the student takes nothing in: the school's name, drawn as an outline ({got['Tech & Design Assessment']})")
        mk = [x for x in up["2026-12-18"]["labeled"] if x.startswith("Conflict")]
        ck(mk and mk[0].endswith("| ghost"),
           f"no two courses in one department (Adv. Biology twice is one course): the make-up slot is an outline ({mk})")
        # two different science courses: one of them is sat in the conflict slot, so it is solid
        pg = b.new_page(viewport={"width": 1280, "height": 1000})
        pg.on("pageerror", lambda e: errs.append(str(e)))
        pg.clock.install(time="2026-12-16T14:00:00Z")
        pg.goto(BASE + "/local/app")
        pg.evaluate("s=>{localStorage.setItem('ssa-local-schedule',s);localStorage.setItem('ssa-local-install','off');"
                    "localStorage.setItem('ssa-local-remind','off');}",
                    student("27 - Junior").replace("G - Adv. Biology - BI400 - 1 - Mr. Bennett - MC 222 - green - La",
                                                   "G - Chemistry - CH300 - 1 - Ms. Okoro - MC 109 - green - La"))
        pg.reload()
        ready(pg)
        two_sci = pg.evaluate(DAY, "2026-12-18")["labeled"]
        sci = pg.evaluate(DAY, "2026-12-16")["labeled"]
        pg.close()
        mk2 = [x for x in two_sci if x.startswith("Conflict")]
        ck(mk2 and not mk2[0].endswith("| ghost"),
           f"two science courses (Adv. Biology and Chemistry): the make-up slot is solid ({mk2})")
        ck(any(x.startswith("Science Assessment | Adv. Biology / Chemistry Final") for x in sci),
           f"and the science final names both ({[x for x in sci if x.startswith('Science')]})")
        two = pg_two = None
        pg = b.new_page(); pg.goto(BASE + "/sample"); ready(pg)
        two = pg.evaluate("""() => finalCourses('Science Assessment', {classes: {A: {name: 'Physics', num: 'PH300'},
                 B: {name: 'Chemistry', num: 'CH200'}, C: {name: 'Physics', num: 'PH300'}, D: {name: 'French 3', num: 'FR300'}}})
                 .map(c => c.name).join(' / ') + ' Final'""")
        pg.close()
        ck(two == "Physics / Chemistry Final", f"two courses in one department are both named ({two!r})")

        # ---- Personal Finance (1 hour, Wed 12/16 1:30): only for students taking it ----
        pf = {}
        for who, sched in (("taking it", student("27 - Junior").replace(
                               "B - Art Core - AR100 - 2 - Ms. Delgado - BC Studio - cyan - Ea",
                               "B - Personal Finance - EC210 - 1 - Ms. Delgado - R 105 - teal - Ea")),
                           ("not taking it", student("27 - Junior"))):
            pg = b.new_page(viewport={"width": 1280, "height": 1000})
            pg.on("pageerror", lambda e: errs.append(str(e)))
            pg.clock.install(time="2026-12-16T14:00:00Z")
            pg.goto(BASE + "/local/app")
            pg.evaluate("s=>{localStorage.setItem('ssa-local-schedule',s);"
                        "localStorage.setItem('ssa-local-install','off');"
                        "localStorage.setItem('ssa-local-remind','off');}", sched)
            pg.reload()
            ready(pg)
            pf[who] = pg.evaluate("""() => { const c = document.querySelector("#gbody .col[data-k='2026-12-16']");
              const b = Array.from(c.querySelectorAll('.block')).find(x => x.textContent.includes('Personal Finance Exam'));
              return {blocks: Array.from(c.querySelectorAll('.block:not(.dayfull) .bname')).map(x => x.textContent),
                      time: b ? (b.querySelector('.btime') || {}).textContent : null,
                      color: b ? getComputedStyle(b).backgroundColor : null,
                      teal: (() => { const t = document.createElement('div'); t.style.background = COLOR_MAP.teal;
                                     document.body.appendChild(t); const v = getComputedStyle(t).backgroundColor; t.remove(); return v; })()}; }""")
            pg.close()
        t, n = pf["taking it"], pf["not taking it"]
        ck(t["time"] and "13:30" in t["time"] and "14:30" in t["time"],
           f"a student taking Personal Finance sees its exam, 13:30-14:30 ({t['blocks']}, {t['time']})")
        ck(t["color"] == t["teal"], f"in the colour of their Personal Finance class ({t['color']} vs teal {t['teal']})")
        ck(any(x == "Playwriting Final" for x in t["blocks"]), f"alongside the English paper at 13:30 ({t['blocks']})")
        ck(not any("Personal Finance" in x for x in n["blocks"]),
           f"a student not taking it does not see it ({n['blocks']})")

        # ---- Spring 2027: PREDICTED (patch 68), until the school announces it ----
        sp = {}
        for form in ("27 - Junior", "29 - Freshman"):
            pg = b.new_page(viewport={"width": 1280, "height": 1000})
            pg.on("pageerror", lambda e: errs.append(str(e)))
            pg.clock.install(time="2027-05-05T14:00:00Z")
            pg.goto(BASE + "/local/app")
            pg.evaluate("s=>{localStorage.setItem('ssa-local-schedule',s);localStorage.setItem('ssa-days','7');"
                        "localStorage.setItem('ssa-local-install','off');"
                        "localStorage.setItem('ssa-local-remind','off');}", student(form).replace("@term Fall 2026 = 08.25-01.15", "@term Spring 2027 = 01.19-06.30"))
            pg.reload()
            ready(pg)
            sp[form] = {k: pg.evaluate(DAY, k) for k in ("2027-05-05", "2027-05-06", "2027-05-07")}
            sp[form]["label"] = pg.evaluate("() => (DAYMAP['2027-05-06'] || {}).name || ''")
            _n = renders(pg)                      # Monday May 10 is in the next week
            pg.click("#nextWk")
            settle(pg, _n)
            sp[form]["2027-05-10"] = pg.evaluate(DAY, "2027-05-10")
            pg.close()
        u = sp["27 - Junior"]
        ck(all(u[k]["info"] and u[k]["info"]["type"] == "finals" for k in ("2027-05-06", "2027-05-07", "2027-05-10")),
           "spring 2027: May 6, 7 and 10 are finals days (the three school days before the May 11 Evaluation Day)")
        ck("predicted" in u["label"].lower(), f"and they say they are predicted ({u['label']!r})")
        ck(u["2027-05-05"]["info"]["cycle"] and len(u["2027-05-05"]["blocks"]) >= 1, "May 5 is still an ordinary class day")
        want = {"2027-05-06": [("History Assessment", "08:30"), ("Art Assessment", "11:00"), ("Math Assessment", "13:30")],
                "2027-05-07": [("English Assessment", "08:30"), ("Computer Science Assessment", "11:00"), ("World Language Assessment", "13:30")],
                "2027-05-10": [("Science Assessment", "08:30"), ("Tech & Design Assessment", "11:00"), ("Conflict / Make-up", "13:30")]}
        for k, papers in want.items():
            ck(all(has(u[k], n, t) for n, t in papers) and len(u[k]["blocks"]) == 3,
               f"spring 2027, upper former, {k}: {u[k]['blocks']}")
        l = sp["29 - Freshman"]
        ck(has(l["2027-05-06"], "English Assessment", "08:30") and has(l["2027-05-07"], "History Assessment", "08:30"),
           "spring 2027, 9th grade: English and History the other way round")
        ck(not errs, f"no page errors: {errs}")
        b.close()
except ImportError:
    print("  SKIP  playwright not installed")
finally:
    srv.terminate()
    try:
        srv.wait(timeout=5)
    except Exception:
        srv.kill()

print(f"\n{'ALL PASS' if not FAIL else str(len(FAIL)) + ' FAILED'}")
sys.exit(1 if FAIL else 0)
