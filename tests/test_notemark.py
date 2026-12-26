"""The "has a note" mark never costs the name any room.

"Email... & Carnegie ILL" fitted its block exactly, yet showed "ILL...": the
mark was text after the name, wrapped to a second line, and got the name
clamped. Same event with and without a note, at many widths: same result.
Likewise homework chips and all-day bars, which are cut with an ellipsis."""
import os, subprocess, sys, tempfile
from ssa_testkit import CHROMIUM, ready, wait_up

APP_DIR = os.environ.get("SSA_APP") or os.path.abspath(
    os.path.join(os.path.dirname(os.path.abspath(__file__)), os.pardir))
WORK = tempfile.mkdtemp(prefix="ssa_nm_")
PORT = "5275"
env = dict(os.environ, DB_PATH=os.path.join(WORK, "d", "s.db"), SECRET_KEY="nm", ADMIN_PASSWORD="apw")
srv = subprocess.Popen([sys.executable, "-c", f"import app; app.app.run(port={PORT}, debug=False)"],
                       cwd=APP_DIR, env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
wait_up(PORT)
FAIL = []
def ck(c, l):
    print(("  PASS  " if c else "  FAIL  ") + l)
    if not c:
        FAIL.append(l)

NAME = "Email\u8ddf\u8fdb & Carnegie ILL"
def seed(note):
    n = "\n  > a note" if note else ""
    return f"""Jane Doe
27 - Senior

@term Fall 2026 = 08.25-01.15
A - Game Design - CS300 - 4 - Ms. Rivera - GH 043 - orange - Ea

@event 2027-01-03 - {NAME} - 08:10-08:40 - gray{n}
@event 2027-01-02 - {NAME} - allday - pink{n}
@event 2027-01-02 - Host - 12:00-14:00 - blue
@hw event: Host - before - {NAME} - 2027-01-02{n}
"""
PROBE = """() => { const cut = e => e.scrollWidth > e.clientWidth + 1 || e.scrollHeight > e.clientHeight + 1;
  const blk = document.querySelector("#gbody .col[data-k='2027-01-03'] .block");
  const m = getComputedStyle(blk, '::after'), pad = parseFloat(getComputedStyle(blk).paddingRight);
  return {cut: [cut(blk.querySelector('.bname')), cut(document.querySelector('#gbody .hw')),
                cut(document.querySelector('#allday .pbar.adev'))],
          mark: m.content, inPad: parseFloat(m.width) + parseFloat(m.right) <= pad + 0.5}; }"""
try:
    from playwright.sync_api import sync_playwright
    with sync_playwright() as pw:
        b = pw.chromium.launch(**CHROMIUM)
        errs, got = [], {}
        widths = list(range(1100, 1760, 20))
        for note in (False, True):
            pg = b.new_page(viewport={"width": 1440, "height": 900})
            pg.on("pageerror", lambda e: errs.append(str(e)))
            pg.clock.install(time="2026-12-30T15:00:00Z")
            pg.goto(f"http://127.0.0.1:{PORT}/local/app")
            pg.evaluate("s=>{localStorage.setItem('ssa-local-schedule',s);localStorage.setItem('ssa-days','7');"
                        "localStorage.setItem('ssa-local-install','off');localStorage.setItem('ssa-local-remind','off');}", seed(note))
            pg.reload()
            ready(pg)
            got[note] = []
            for w in widths:
                pg.set_viewport_size({"width": w, "height": 900})
                pg.evaluate("render()")
                got[note].append(pg.evaluate(PROBE))
            pg.close()
        for i, what in enumerate(("event block", "homework chip", "all-day bar")):
            diff = [w for w, x, y in zip(widths, got[False], got[True]) if x["cut"][i] != y["cut"][i]]
            states = {x["cut"][i] for x in got[False]}
            ck(not diff and states == {True, False},
               f"{what}: a note never changes whether the name is cut (differs at {diff}; both cases seen: {len(states) == 2})")
        ck(all("\u2261" in x["mark"] for x in got[True]) and all("\u2261" not in x["mark"] for x in got[False]),
           "the mark is there exactly when there is a note")
        ck(all(x["inPad"] for x in got[True]), "and stays inside the block's right-hand padding")
        ck(not errs, f"no page errors: {errs}")
        b.close()
finally:
    srv.terminate()
    srv.wait()
print(f"\n{'ALL PASS' if not FAIL else str(len(FAIL)) + ' FAILED'}")
sys.exit(1 if FAIL else 0)
