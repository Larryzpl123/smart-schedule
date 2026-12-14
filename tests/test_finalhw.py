"""Homework on a final, and on one of my own events.

Homework used to hang only on a class (a period letter). Larry wants to put
what to review on each final, and things to bring on an event. Now @hw can
name a final or an event instead of a letter:

    @hw final: History Assessment - before - Review units 1-5 - 2026-12-17
    @hw event: Piano - before - Bring the Bach - 2026-12-19

Made the way people make homework: double-click the final (like a class);
for an event, whose double-click opens its editor, one click and "Add
homework..." in the menu. The chip sits inside that block; editing keeps the
target; renaming the event takes its homework along; the list says what it
is for; and a Form save in Edit my schedule does not move it onto period A."""
import os, subprocess, sys, tempfile, time
from ssa_testkit import CHROMIUM, ready, renders, settle, wait_up

APP_DIR = os.environ.get("SSA_APP") or os.path.abspath(
    os.path.join(os.path.dirname(os.path.abspath(__file__)), os.pardir))

WORK = tempfile.mkdtemp(prefix="ssa_fh_")
PORT = "5249"
env = dict(os.environ, DB_PATH=os.path.join(WORK, "d", "schedule.db"), SECRET_KEY="fhtest",
           ADMIN_PASSWORD="apw", FLASK_RUN_PORT=PORT)
for k in ("SMTP_HOST", "SMTP_USER", "SMTP_PASS"):
    env.pop(k, None)
srv = subprocess.Popen([sys.executable, "-c", f"import app; app.app.run(port={PORT}, debug=False)"],
                       cwd=APP_DIR, env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
wait_up(PORT)

FAIL = []
def ck(c, l):
    print(("  PASS  " if c else "  FAIL  ") + l)
    if not c:
        FAIL.append(l)

BASE = "http://127.0.0.1:" + PORT
SEED = """Jane Doe
27 - Junior

@term Fall 2026 = 08.25-01.15
A - Game Design - CS300 - 4 - Ms. Rivera - GH 043 - orange - Ea
H - Revolution in Ancient Rome - HI445 - 1 - Mr. Lindqvist - R 205 - yellow - Ea

@event 2026-12-19 - Piano - 10:00-11:00 - pink

@pref time_format = 24h
"""

try:
    from playwright.sync_api import sync_playwright
    with sync_playwright() as pw:
        b = pw.chromium.launch(**CHROMIUM)
        pg = b.new_page(viewport={"width": 1400, "height": 1100})
        errs = []
        pg.on("pageerror", lambda e: errs.append(str(e)))
        pg.clock.install(time="2026-12-16T14:00:00Z")
        pg.goto(BASE + "/local/app")
        pg.evaluate("s=>{localStorage.setItem('ssa-local-schedule',s);localStorage.setItem('ssa-days','7');"
                    "localStorage.setItem('ssa-local-install','off');localStorage.setItem('ssa-local-remind','off');}", SEED)
        pg.reload()
        pg.wait_for_selector("#gbody .col", timeout=8000)
        ready(pg)
        saved = lambda: pg.evaluate("localStorage.getItem('ssa-local-schedule')") or ""
        dlg_open = lambda: pg.evaluate("document.getElementById('quickDlg').open")
        def hist():
            return pg.locator("#gbody .col[data-k='2026-12-17'] .block", has_text="History Assessment").first
        def piano():
            return pg.locator("#gbody .col[data-k='2026-12-19'] .block", has_text="Piano").first

        # ---- a final: double-click it ----
        hist().dblclick()
        pg.wait_for_timeout(300)
        ck(dlg_open() and "Revolution in Ancient Rome Final" in (pg.text_content("#qTitle") or ""),
           f"double-clicking a final opens homework for it, by the student's course ({pg.text_content('#qTitle')!r}, {pg.text_content('#status')!r})")
        ck(pg.evaluate("document.getElementById('qWhen').options[0].textContent") == "before it",
           "and asks 'before it / during it', not 'due before class'")
        pg.fill("#qName", "Review units 1-5")
        pg.fill("#qNote", "Rome: Gracchi, Marius, Sulla")
        _n = renders(pg)
        pg.click("#qSave")
        settle(pg, _n)
        ck("@hw final: History Assessment - before - Review units 1-5 - 2026-12-17" in saved()
           and "  > Rome: Gracchi, Marius, Sulla" in saved(),
           f"it is saved on the final, note and all ({[l for l in saved().splitlines() if '@hw' in l]})")
        ck(hist().locator(".hw", has_text="Review units 1-5").count() == 1,
           "and drawn inside the History final's block")
        ck(pg.locator("#gbody .col[data-k='2026-12-16'] .hw").count() == 0
           and pg.locator("#gbody .col[data-k='2026-12-17'] .hw").count() == 1,
           "only on that final, not on the other papers")

        # ---- an event: one click, then "Add homework..." ----
        piano().click()
        pg.wait_for_timeout(200)
        add = pg.locator(".hwmenu button", has_text="Add homework")
        ck(add.count() == 1, "one click on my event: the menu has 'Add homework...'")
        add.click()
        pg.wait_for_timeout(300)
        ck(dlg_open() and "Piano" in (pg.text_content("#qTitle") or ""),
           f"which opens homework for that event ({pg.text_content('#qTitle')!r})")
        pg.fill("#qName", "Bring the Bach")
        _n = renders(pg)
        pg.click("#qSave")
        settle(pg, _n)
        ck("@hw event: Piano - before - Bring the Bach - 2026-12-19" in saved(), "saved on the event")
        ck(piano().locator(".hw", has_text="Bring the Bach").count() == 1, "and drawn inside the Piano block")
        # double-clicking the event still edits it
        piano().locator(".bname").dblclick()
        pg.wait_for_timeout(300)
        ck(dlg_open() and pg.text_content("#qTitle") == "Event" and pg.input_value("#qName") == "Piano",
           "double-clicking the event still opens the event editor")

        # ---- rename the event: its homework comes along ----
        pg.fill("#qName", "Piano lesson")
        _n = renders(pg)
        pg.click("#qSave")
        settle(pg, _n)
        s = saved()
        ck("@hw event: Piano lesson - before - Bring the Bach - 2026-12-19" in s and "event: Piano -" not in s,
           f"renaming the event renames its homework's target ({[l for l in s.splitlines() if 'Bach' in l]})")
        ck(piano().locator(".hw", has_text="Bring the Bach").count() == 1, "so it stays on the block")

        # ---- open the final's homework: the editor keeps its target ----
        hist().locator(".hw").dblclick()
        pg.wait_for_timeout(300)
        st = pg.text_content("#status") or ""
        ck(dlg_open() and pg.input_value("#qName") == "Review units 1-5" and "hand-written" not in st,
           f"double-clicking the chip opens it in the editor ({st!r})")
        ck(pg.input_value("#qPer") == "final: History Assessment",
           f"showing what it is for ({pg.input_value('#qPer')!r})")
        pg.fill("#qName", "Review units 1-6")
        _n = renders(pg)
        pg.click("#qSave")
        settle(pg, _n)
        ck("@hw final: History Assessment - before - Review units 1-6 - 2026-12-17" in saved(),
           "and saving it keeps it on the final")

        # ---- the list says what it is for ----
        _n = renders(pg)
        pg.click("#viewSeg button[data-v=list]")
        settle(pg, _n)
        rows = pg.evaluate("Array.from(document.querySelectorAll('.lrow')).map(r => r.textContent)")
        hrow = [r for r in rows if "Review units 1-6" in r]
        ck(hrow and "Revolution in Ancient Rome Final" in hrow[0] and "period" not in hrow[0].lower(),
           f"the list shows it under the History final ({hrow[:1]})")
        pg.click("#viewSeg button[data-v=week]")

        # ---- Edit my schedule: a Form save keeps both targets ----
        pg.goto(BASE + "/local/edit")
        pg.wait_for_selector("#hwRows .hwrow")
        vals = pg.evaluate("Array.from(document.querySelectorAll('#hwRows .hw_per')).map(s => s.value)")
        ck(sorted(vals) == ["event: Piano lesson", "final: History Assessment"],
           f"Edit my schedule shows what each one is for ({vals})")
        pg.click("#schedForm button[type=submit]")
        pg.wait_for_timeout(500)
        s = saved()
        ck("@hw final: History Assessment - before - Review units 1-6 - 2026-12-17" in s
           and "@hw event: Piano lesson - before - Bring the Bach - 2026-12-19" in s
           and "@hw A " not in s,
           f"and a Form save keeps them there, not on period A ({[l for l in s.splitlines() if '@hw' in l]})")

        # ---- a class still works the old way ----
        pg.goto(BASE + "/local/app")
        pg.wait_for_selector("#gbody .col", timeout=8000)
        ready(pg)
        pg.evaluate("document.querySelector('#nextWk') && 0")
        cls = pg.locator("#gbody .col[data-k='2026-12-15'] .block[data-period='H']").first
        cls.dblclick()
        pg.wait_for_timeout(300)
        ck(dlg_open() and pg.evaluate("document.getElementById('qWhen').options[0].textContent") == "due before class",
           "double-clicking a class: still homework for the class, 'due before class'")
        pg.click("#qCancel")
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
