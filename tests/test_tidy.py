"""The schedule text keeps itself in order, and terms keep their names.

  - Text mode lists everything in date order, notes and comments included,
    and never adds or loses a line
  - saving in Form mode does not rename a term whose dates are not in the
    shared @semester list (it used to become the first year listed)
  - when two terms both cover a day, the later-starting one is shown
  - " - - " is an empty field, not a shift of every field after it
  - re-importing a term keeps the events written after it"""
import os, re, subprocess, sys, tempfile
from ssa_testkit import CHROMIUM, ready, wait_up

APP_DIR = os.environ.get("SSA_APP") or os.path.abspath(
    os.path.join(os.path.dirname(os.path.abspath(__file__)), os.pardir))
WORK = tempfile.mkdtemp(prefix="ssa_td_")
PORT = "5274"
env = dict(os.environ, DB_PATH=os.path.join(WORK, "d", "schedule.db"),
           SECRET_KEY="tdtest", ADMIN_PASSWORD="apw", FLASK_RUN_PORT=PORT)
for k in ("SMTP_HOST", "SMTP_USER", "SMTP_PASS"):
    env.pop(k, None)
srv = subprocess.Popen(
    [sys.executable, "-c", f"import app; app.app.run(port={PORT}, debug=False)"],
    cwd=APP_DIR, env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
FAIL = []
def ck(c, l):
    print(("  PASS  " if c else "  FAIL  ") + l)
    if not c:
        FAIL.append(l)
BASE = "http://127.0.0.1:" + PORT

SEED = """Jane Doe
27 - Senior

@term Spring 2027 = 01.02-06.29
H - Economics -  - 1 - Ms. Rivera - R 135 - yellow - Ea
C - French 3 - FR300 - 1 - Mr. Okafor - R 310 - purple - Ea
@immersive Your Move - IM327 - - MC 104 - indigo

@event 2027-02-01 - Later - 12:00-12:30 - gray
# remember this one
@event 2026-09-26 - Afternoon - 14:55-15:25 - gray
  > two
  > lines
@event monthly Tue#1 - Club - 19:00-19:30 - red
@event 2026-09-26 - Morning - 08:45-09:15 - gray

@term Fall 2026 = 08.24-01.14
A - Game Design - CS300 - 4 - Ms. Rivera - GH 043 - orange - Ea

@term Fall 2023 = 08.23-01.12
A - Algebra - MA200 - 1 - Ms. Patel - R 200 - red - Ea

@hw C - before - Second - 2027-01-20
@hw C - before - First - 2027-01-12
@sport Swimming - Mon,Thu - 15:45-17:15 - 11.16-02.20 - cyan
@sport Cross Country - Mon - 15:45-17:15 - 08.25-11.05 - green
@pref time_format = 12h
"""
def bag(t):
    return sorted(x.strip() for x in t.splitlines() if x.strip())
def order(t, *names):
    at = [t.find(n) for n in names]
    return min(at) >= 0 and at == sorted(at)

try:
    wait_up(PORT)
    from playwright.sync_api import sync_playwright
    with sync_playwright() as pw:
        b = pw.chromium.launch(**CHROMIUM)
        pg = b.new_page(viewport={"width": 1280, "height": 900})
        errs = []
        pg.on("pageerror", lambda e: errs.append(str(e)))
        pg.clock.install(time="2027-01-05T13:30:00Z")
        pg.goto(BASE + "/local")
        pg.goto(BASE + "/local/edit")
        pg.evaluate("t => localStorage.setItem('ssa-local-schedule', t)", SEED)
        pg.goto(BASE + "/local/edit")
        saved = lambda: pg.evaluate("localStorage.getItem('ssa-local-schedule')")

        # the text exactly as stored, tidied when the page opens
        t = pg.evaluate("document.getElementById('rawText').value")
        ck(order(t, "Club", "Morning", "Afternoon", "Later"), "events: repeating first, then by date and time")
        ck(order(t, "Fall 2023", "Fall 2026", "Spring 2027"), "terms: oldest first")
        ck(order(t, "C - French 3", "H - Economics"), "classes: A to H")
        ck(order(t, "Cross Country", "Swimming"), "sports: in season order")
        ck(order(t, "First", "Second"), "homework: by due date")
        ck("# remember this one\n@event 2026-09-26 - Afternoon - 14:55-15:25 - gray\n  > two\n  > lines" in t,
           "a comment and a note stay with their event")
        ck(bag(t) == bag(SEED), "no line added or lost")
        same = pg.evaluate("t => typeof sortText==='function' && sortText(t)===t", t)
        ck(same, "tidying a tidy text changes nothing")

        # text mode: tidied on save
        pg.click("#modeText")
        pg.fill("#rawText", SEED)
        pg.evaluate("document.getElementById('schedForm').requestSubmit()")
        pg.wait_for_timeout(300)
        ck(order(saved(), "Morning", "Afternoon", "Later") and bag(saved()) == bag(SEED), "Text mode save is in order, nothing lost")

        # form mode: names and dates survive a save, listed or not
        pg.goto(BASE + "/local/edit")
        pg.evaluate("document.getElementById('modeForm').click()")
        pg.evaluate("document.getElementById('schedForm').requestSubmit()")
        pg.wait_for_timeout(300)
        terms = re.findall(r"^@term.*$", saved(), re.M)
        ck(terms == ["@term Fall 2023 = 08.23-01.12", "@term Fall 2026 = 08.24-01.14", "@term Spring 2027 = 01.02-06.29"],
           f"Form mode save keeps every term's name and dates ({terms})")
        ck("@immersive Your Move - IM327 -  - MC 104 - indigo" in saved(), "' - - ' is read as an empty field")
        # ...and choosing another semester still takes the shared dates
        pg.goto(BASE + "/local/edit")
        pg.evaluate("document.getElementById('modeForm').click()")
        got = pg.evaluate("""() => { const c=[...document.querySelectorAll('.termcard')].pop();
            c.querySelector('.t_year').value='2025-2026'; c.querySelector('.t_term').value='Fall'; return formToText(); }""")
        ck("@term Fall 2025 = 08.26-01.16" in got, "changing the semester on a card uses the school's dates")
        new = pg.evaluate("""() => { addTermCard(); return [...document.querySelectorAll('.termcard')].pop().querySelector('.t_year').value; }""")
        ck(new == "2026-2027", f"a new term starts on this school year ({new})")

        # Jan 5 is inside both terms: Spring started later
        pg.on("dialog", lambda d: d.accept())
        FALL = "@term Fall 2026 = 08.24-01.14\nA - Game Design - CS300 - 4 - Ms. Rivera - GH 043 - orange - Ea\n\n"
        pg.evaluate("t => localStorage.setItem('ssa-local-schedule', t)",
                    SEED.replace(FALL, "").replace("@term Spring 2027", FALL + "@term Spring 2027"))
        pg.goto(BASE + "/local/app")
        pg.wait_for_selector("#gbody .col", timeout=8000)
        ready(pg)
        names = pg.evaluate("[...document.querySelectorAll('#gbody .block .bname')].map(x=>x.textContent)")
        ck("Economics" in names and "Game Design" not in names, f"overlapping terms: the later one is shown ({sorted(set(names))})")
        imm = pg.evaluate("t => parseStudent(t).terms.find(x=>x.imm).imm", SEED)
        ck(imm["room"] == "MC 104" and imm["color"] == "indigo", f"the schedule page reads ' - - ' the same way ({imm})")
        # (local mode has no cap; set one to reach this path) a full list offers the earliest dated event, never a repeating one
        full = "Jane Doe\n27 - Senior\n\n@event monthly Tue#1 - Club - 19:00-19:30 - red\n" + "".join(
            f"@event 2027-01-{(d % 27) + 1:02d} - F{d} - 10:00-10:30 - gray\n" for d in range(1, 400))
        pg.evaluate("t => localStorage.setItem('ssa-local-schedule', t)", full)
        res = pg.evaluate("CAPS.events = 50, localApi('/api/quick-add', {kind:'event', line:'2027-03-01 - New - 10:00-10:30 - gray'})")
        ck("F27 " in (res["body"].get("oldest") or ""), f"local mode offers the earliest event too ({str(res)[:200]})")
        ck(not errs, f"no page errors ({errs})")
        b.close()

    code = """import app
old='J\\n27 - Senior\\n\\n@term Fall 2026 = 08.25-01.15\\nA - X - 1\\n\\n@term Spring 2027 = 01.04-06.30\\nA - Old - 1\\n\\n@event 2027-01-11 - Mine - 20:00-20:30 - pink\\n  > a note\\n@hw A - before - Essay - 2027-01-12\\n\\n@pref time_format = 12h\\n'
print(app.merge_term(old,'J\\n27\\n\\n@term Spring 2027 = 01.04-06.30\\nA - New - 1\\n','Spring 2027'))"""
    r = subprocess.run([sys.executable, "-c", code], cwd=APP_DIR, env=env, capture_output=True, text=True)
    m = r.stdout
    ck("A - New" in m and "A - Old" not in m and "A - X" in m, "re-import replaces that term's classes only")
    ck(all(x in m for x in ("Mine", "> a note", "Essay", "time_format")), "re-import keeps the events, notes and homework after it")
finally:
    srv.terminate()
print("ALL PASS" if not FAIL else f"{len(FAIL)} FAILED")
sys.exit(1 if FAIL else 0)
