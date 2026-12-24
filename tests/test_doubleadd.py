"""One Add, one event -- even on a slow connection.

"Sometimes when it lags, adding an event adds two or even three." Add looked
like it had done nothing while the request was on its way, so people clicked
again. Now the button is disabled until the answer comes back, and the
server (and local mode, which mirrors it) ignores an exact repeat of a line
that is already there, in case two requests still go out."""
import os, subprocess, sys, tempfile, time
from ssa_testkit import CHROMIUM, ready, wait_up

APP_DIR = os.environ.get("SSA_APP") or os.path.abspath(
    os.path.join(os.path.dirname(os.path.abspath(__file__)), os.pardir))
WORK = tempfile.mkdtemp(prefix="ssa_da_")
PORT = "5271"
env = dict(os.environ, DB_PATH=os.path.join(WORK, "d", "schedule.db"), SECRET_KEY="datest",
           ADMIN_PASSWORD="apw", FLASK_RUN_PORT=PORT)
for k in ("SMTP_HOST", "SMTP_USER", "SMTP_PASS"):
    env.pop(k, None)
srv = subprocess.Popen([sys.executable, "-c", f"import app; app.app.run(port={PORT}, debug=False, threaded=True)"],
                       cwd=APP_DIR, env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
wait_up(PORT)

FAIL = []
def ck(c, l):
    print(("  PASS  " if c else "  FAIL  ") + l)
    if not c:
        FAIL.append(l)

BASE = "http://127.0.0.1:" + PORT
SEED = """Jane Doe
27 - Senior

@term Fall 2026 = 08.25-01.15
A - Game Design - CS300 - 4 - Ms. Rivera - GH 043 - orange - Ea
"""

try:
    from playwright.sync_api import sync_playwright
    with sync_playwright() as pw:
        b = pw.chromium.launch(**CHROMIUM)
        errs = []

        # ---------------- account mode, a slow connection ----------------
        pg = b.new_page(viewport={"width": 1280, "height": 900})
        pg.on("pageerror", lambda e: errs.append(str(e)))
        pg.clock.install(time="2026-11-17T14:00:00Z")
        pg.goto(BASE + "/register")
        pg.fill('input[name=email]', "27doej@shadysideacademy.org")
        pg.fill('input[name=name]', "Jane Doe")
        pg.fill('input[name=password]', "pw123456")
        pg.click('button[type=submit]')
        pg.fill('input[name=email]', "27doej@shadysideacademy.org")
        pg.fill('input[name=password]', "pw123456")
        pg.click('button[type=submit]')
        pg.wait_for_load_state()
        pg.goto(BASE + "/edit")
        pg.click("#modeText")
        pg.fill("#rawText", SEED)
        with pg.expect_navigation():
            pg.click('button[type=submit]')
        mine = lambda: pg.evaluate("fetch('/api/my-schedule',{cache:'no-store'}).then(r=>r.text())")

        # a slow connection: every quick-add answer arrives 1.5 s late. Done in
        # the page (a blocking route handler would stall the test itself, so
        # nothing could be looked at while the request is "on its way").
        pg.add_init_script("""(() => { const f = window.fetch.bind(window);
          window.fetch = (u, o) => String(u).includes('/api/quick-add')
            ? new Promise(r => setTimeout(r, 1500)).then(() => f(u, o)) : f(u, o); })();""")
        pg.goto(BASE + "/app")
        ready(pg)
        col = pg.locator("#gbody .col[data-k='2026-11-17']").bounding_box()
        pg.mouse.dblclick(col["x"] + col["width"] / 2, col["y"] + col["height"] - 25)
        pg.wait_for_function("document.getElementById('quickDlg').open")
        pg.fill("#qName", "Piano")
        btn = pg.locator("#qSave").bounding_box()
        for _ in range(3):                                   # impatient: three real clicks
            pg.mouse.click(btn["x"] + btn["width"] / 2, btn["y"] + btn["height"] / 2)
            pg.wait_for_timeout(150)
        ck(pg.evaluate("document.getElementById('qSave').disabled"),
           "while the first Add is on its way, the button is greyed out")
        pg.wait_for_function("!document.getElementById('quickDlg').open", timeout=15000)
        pg.wait_for_timeout(500)
        n = mine().count("- Piano -")
        ck(n == 1, f"three clicks on a slow connection add the event once ({n})")
        ck(not pg.evaluate("document.getElementById('qSave').disabled"), "and the button works again afterwards")

        # the server itself ignores an exact repeat (two requests that did both go out)
        line = "2026-11-18 - Tutor - 16:00-16:45 - cyan"
        r1 = pg.evaluate("l => fetch('/api/quick-add',{method:'POST',headers:{'Content-Type':'application/json'},"
                         "body:JSON.stringify({kind:'event',line:l})}).then(r=>r.json())", line)
        r2 = pg.evaluate("l => fetch('/api/quick-add',{method:'POST',headers:{'Content-Type':'application/json'},"
                         "body:JSON.stringify({kind:'event',line:l})}).then(r=>r.json())", line)
        n = mine().count("- Tutor -")
        ck(r1.get("ok") and r2.get("ok") and r2.get("already") and n == 1,
           f"the server: the same line sent twice is stored once, and the repeat is not an error ({n}, {r2})")
        r3 = pg.evaluate("l => fetch('/api/quick-add',{method:'POST',headers:{'Content-Type':'application/json'},"
                         "body:JSON.stringify({kind:'event',line:l})}).then(r=>r.json())",
                         "2026-11-19 - Tutor - 16:00-16:45 - cyan")
        ck(r3.get("ok") and not r3.get("already") and mine().count("- Tutor -") == 2,
           "a different date is a different event and is added")
        pg.close()

        # ---------------- local mode: the same rule ----------------
        lp = b.new_page(viewport={"width": 1280, "height": 900})
        lp.on("pageerror", lambda e: errs.append(str(e)))
        lp.clock.install(time="2026-11-17T14:00:00Z")
        lp.goto(BASE + "/local/app")
        lp.evaluate("s=>{localStorage.setItem('ssa-local-schedule',s);localStorage.setItem('ssa-local-install','off');"
                    "localStorage.setItem('ssa-local-remind','off');}", SEED)
        lp.reload()
        ready(lp)
        res = lp.evaluate("""async () => { const l = '2026-11-18 - Piano - 15:00-15:30 - pink';
            const a = await api('/api/quick-add', {kind: 'event', line: l});
            const b = await api('/api/quick-add', {kind: 'event', line: l});
            return {a: a.body, b: b.body, n: localStorage.getItem('ssa-local-schedule').split('- Piano -').length - 1}; }""")
        ck(res["a"].get("ok") and res["b"].get("ok") and res["n"] == 1,
           f"local mode: the same line twice is stored once ({res})")
        lp.close()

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
