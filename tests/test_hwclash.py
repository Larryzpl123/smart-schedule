"""A homework chip is visible on whatever block it sits in.

The "due" chip is yellow; on a yellow block (History, the History final) it
vanished -- Larry's screenshot of "due: Rome Revolutions" on the History
Assessment. Now a chip whose colour is too close to its block's goes dark
with yellow text. Measured from what is actually painted: every chip, on
every palette colour, in both themes, must stand at least delta E 25 from its
block -- and only the chips that needed it change (the rest stay yellow)."""
import os, subprocess, sys, tempfile, time, math
from ssa_testkit import ready, wait_up

APP_DIR = os.environ.get("SSA_APP") or os.path.abspath(
    os.path.join(os.path.dirname(os.path.abspath(__file__)), os.pardir))
WORK = tempfile.mkdtemp(prefix="ssa_hc_")
PORT = "5261"
env = dict(os.environ, DB_PATH=os.path.join(WORK, "d", "schedule.db"), SECRET_KEY="hctest",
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

def lab(rgb):
    def f(c):
        c /= 255
        return ((c + 0.055) / 1.055) ** 2.4 if c > 0.04045 else c / 12.92
    r, g, b = (f(c) for c in rgb)
    X = (r * .4124 + g * .3576 + b * .1805) / .95047
    Y = r * .2126 + g * .7152 + b * .0722
    Z = (r * .0193 + g * .1192 + b * .9505) / 1.08883
    t = lambda v: v ** (1 / 3) if v > 0.008856 else 7.787 * v + 16 / 116
    return (116 * t(Y) - 16, 500 * (t(X) - t(Y)), 200 * (t(Y) - t(Z)))
def de(a, b):
    return math.dist(lab(a), lab(b))

COLORS = ["red", "green", "blue", "yellow", "purple", "teal", "orange", "pink", "gray", "indigo", "lime", "cyan"]
# one event per palette colour, each with a "due" chip, plus a custom
# near-yellow hex and the History final (yellow, from the student's HI class)
lines = [f"@event 2026-12-19 - Ev {c} - {8 + i // 2:02d}:{(i % 2) * 30:02d}-{8 + i // 2:02d}:{(i % 2) * 30 + 25:02d} - {c}"
         for i, c in enumerate(COLORS)]
lines.append("@event 2026-12-20 - Ev custom - 09:00-10:00 - #ffd84a")
hw = [f"@hw event: Ev {c} - before - Do {c} - 2026-12-19" for c in COLORS]
hw += ["@hw event: Ev custom - before - Do custom - 2026-12-20",
       "@hw final: History Assessment - before - Rome Revolutions - 2026-12-17",
       "@hw final: Math Assessment - before - Linear Algebra - 2026-12-17"]
SEED = """Jane Doe
27 - Junior

@term Fall 2026 = 08.25-01.15
H - Revolution in Ancient Rome - HI445 - 1 - Mr. Lindqvist - R 205 - yellow - Ea
F - Linear Algebra - MA514 - 2 - Mr. Halvorsen - R 202 - red - La

""" + "\n".join(lines + hw) + "\n"

PROBE = """() => Array.from(document.querySelectorAll('#gbody .hw')).map(h => {
  const b = h.closest('.block'), rgb = s => s.match(/[\\d.]+/g).slice(0, 3).map(Number);
  return {text: h.textContent, clash: h.classList.contains('clash'),
          chip: rgb(getComputedStyle(h).backgroundColor), ink: rgb(getComputedStyle(h).color),
          block: rgb(getComputedStyle(b).backgroundColor)}; })"""

try:
    from playwright.sync_api import sync_playwright
    with sync_playwright() as pw:
        br = pw.chromium.launch(executable_path="/opt/pw-browsers/chromium")
        errs = []
        for theme in ("dark", "light"):
            pg = br.new_page(viewport={"width": 1500, "height": 1100})
            pg.on("pageerror", lambda e: errs.append(str(e)))
            pg.clock.install(time="2026-12-16T14:00:00Z")
            pg.goto("http://127.0.0.1:" + PORT + "/local/app")
            pg.evaluate("([s, t]) => { localStorage.setItem('ssa-local-schedule', s); localStorage.setItem('ssa-days', '7');"
                        "localStorage.setItem('ssa-theme', t);"
                        "localStorage.setItem('ssa-local-install','off'); localStorage.setItem('ssa-local-remind','off'); }",
                        [SEED, theme])
            pg.reload()
            pg.wait_for_selector("#gbody .col", timeout=8000)
            ready(pg)
            chips = pg.evaluate(PROBE)
            ck(len(chips) == len(hw), f"{theme}: every chip is drawn ({len(chips)}/{len(hw)})")
            worst = min(chips, key=lambda c: de(c["chip"], c["block"]))
            ck(all(de(c["chip"], c["block"]) >= 25 for c in chips),
               f"{theme}: every chip stands out from its block (closest: {worst['text']!r}, "
               f"delta E {de(worst['chip'], worst['block']):.0f})")
            ck(all(de(c["ink"], c["chip"]) >= 50 for c in chips),
               f"{theme}: and its text stands out from the chip")
            clashed = sorted(c["text"].split("due: ")[-1] for c in chips if c["clash"])
            if theme == "dark":
                ck(clashed == ["Do custom", "Do yellow", "Rome Revolutions"],
                   f"dark: only the chips on yellow blocks go dark (History final, yellow event, a custom #ffd84a) ({clashed})")
            else:
                ck(clashed == [], f"light: no chip needs it ({clashed})")
            pg.close()
        ck(not errs, f"no page errors: {errs}")
        br.close()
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
