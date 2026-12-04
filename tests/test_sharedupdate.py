# -*- coding: utf-8 -*-
"""One-click updates to the server's schedule.txt (shared_updates/).

schedule.txt is edited on the server and never shipped, so a change that
comes with the code used to mean hand-editing /admin/shared. Now it ships as
a "replace these lines with these" file and /admin/shared applies it -- but
only when the old lines are still there exactly once. This checks that a
good one applies and touches nothing else (server-only lines stay), and that
every way it can go wrong changes nothing at all: lines edited by hand, lines
that appear twice, a result that would break the timetable, a broken update
file, a stale preview, a path outside the folder, not being logged in, and
applying twice."""
import os, re, shutil, subprocess, sys, tempfile, time, glob
from ssa_testkit import copy_app, wait_up
import urllib.request, urllib.parse, http.cookiejar, html

APP_DIR = os.environ.get("SSA_APP") or os.path.abspath(
    os.path.join(os.path.dirname(os.path.abspath(__file__)), os.pardir))
sys.path.insert(0, APP_DIR)

FAIL = []
def ck(c, l):
    print(("  PASS  " if c else "  FAIL  ") + l)
    if not c:
        FAIL.append(l)

# A copy of the app, so the test can write schedule.txt freely.
WORK = tempfile.mkdtemp(prefix="ssa_su_")
CODE = os.path.join(WORK, "code")
copy_app(APP_DIR, CODE, ignore=shutil.ignore_patterns("push", "push.zip", "*.db", "__pycache__", "tests", "samples"))
SCHED = os.path.join(CODE, "schedule.txt")
UPD = os.path.join(CODE, "shared_updates")

# ---- the shipped update files themselves must all parse ----
import shared_update
shipped = sorted(glob.glob(os.path.join(APP_DIR, "shared_updates", "*")))
errs = [(os.path.basename(p), shared_update.parse(open(p, encoding="utf-8").read())[2]) for p in shipped]
ck(shipped and not [e for e in errs if e[1]], f"every shipped file in shared_updates/ parses ({errs})")

# ---- and build_push.py refuses to ship a broken one ----
BW = tempfile.mkdtemp(prefix="ssa_su_build_")
copy_app(APP_DIR, os.path.join(BW, "c"), ignore=shutil.ignore_patterns("push", "push.zip", "*.db", "__pycache__", "tests", "samples"))
open(os.path.join(BW, "c", "shared_updates", "2099-01-01-broken.txt"), "w").write("<<<<<<< replace\n@x\n>>>>>>>\n")
r = subprocess.run([sys.executable, "build_push.py"], cwd=os.path.join(BW, "c"), capture_output=True, text=True)
ck(r.returncode != 0 and "2099-01-01-broken.txt" in (r.stdout + r.stderr) and not os.path.exists(os.path.join(BW, "c", "push.zip")),
   "build_push.py refuses to build with a broken update file in shared_updates/")

# ---- a server's schedule.txt: the repo's, plus lines only the server has ----
base = open(SCHED, encoding="utf-8").read().rstrip("\n")
SERVER_ONLY = "# server-only: dated note the admin typed in on 2026-10-16"
TEST_LINE = "@finals 06.01 | ALL | Test Paper - 08:30-10:00"
START = base + "\n\n" + SERVER_ONLY + "\n" + TEST_LINE + "\n# twice\n# twice\n"
open(SCHED, "w", encoding="utf-8").write(START)
shutil.rmtree(UPD, ignore_errors=True)
os.makedirs(UPD)
def upd(name, body):
    open(os.path.join(UPD, name), "w", encoding="utf-8").write(body)
upd("2026-01-01-good.txt", f"""# Move the test paper
<<<<<<< replace
{TEST_LINE}
=======
@finals 06.01 | ALL | Test Paper - 09:00-10:30
@finals 06.02 | ALL | Second Paper - 11:00-12:00
>>>>>>>
""")
upd("2026-01-02-gone.txt", """# Lines nobody has
<<<<<<< replace
@finals 07.07 | ALL | Not There - 08:30-10:00
=======
@finals 07.07 | ALL | Whatever - 08:30-10:00
>>>>>>>
""")
upd("2026-01-03-dup.txt", """# Lines that are there twice
<<<<<<< replace
# twice
=======
# once
>>>>>>>
""")
upd("2026-01-04-badresult.txt", f"""# Would break the rotation
<<<<<<< replace
{SERVER_ONLY}
=======
@day 9 = A:08:15-09:05
>>>>>>>
""")
upd("2026-01-05-broken.txt", f"""# Missing its separator
<<<<<<< replace
{TEST_LINE}
>>>>>>>
""")

PORT = "5247"
env = dict(os.environ, DB_PATH=os.path.join(WORK, "d", "s.db"), SECRET_KEY="su",
           ADMIN_PASSWORD="hunter2-admin", FLASK_RUN_PORT=PORT)
for k in ("SMTP_HOST", "SMTP_USER", "SMTP_PASS", "ADMIN_EMAIL"):
    env.pop(k, None)
srv = subprocess.Popen([sys.executable, "-c", f"import app; app.app.run(port={PORT}, debug=False)"],
                       cwd=CODE, env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
wait_up(PORT)
B = "http://127.0.0.1:" + PORT

def opener():
    return urllib.request.build_opener(urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))
def get(o, path):
    r = o.open(B + path); return r.geturl(), r.read().decode("utf-8", "replace")
def post(o, path, data):
    r = o.open(urllib.request.Request(B + path, data=urllib.parse.urlencode(data).encode()))
    return r.geturl(), r.read().decode("utf-8", "replace")
def now():
    return open(SCHED, encoding="utf-8").read()
def status(page, name):
    m = re.search(r'id="upd-' + re.escape(name) + r'".*?class="upd-status"[^>]*>\s*(.*?)</span>', page, re.S)
    return html.unescape(m.group(1).strip()) if m else None
def base_of(page):
    m = re.search(r'name="base" value="([0-9a-f]+)"', page)
    return m.group(1) if m else ""

try:
    adm = opener()
    post(adm, "/admin/login", {"password": "hunter2-admin"})
    _, home = get(adm, "/admin")
    ck('id="updatesReady"' in home and "1 update to schedule.txt" in home,
       "the dashboard says one update is ready")
    _, page = get(adm, "/admin/shared")
    st = {n: status(page, n) for n in ("2026-01-01-good.txt", "2026-01-02-gone.txt", "2026-01-03-dup.txt",
                                       "2026-01-04-badresult.txt", "2026-01-05-broken.txt")}
    ck(st["2026-01-01-good.txt"] == "Ready to apply", f"a matching update is ready ({st})")
    ck(st["2026-01-02-gone.txt"] == st["2026-01-03-dup.txt"] == st["2026-01-04-badresult.txt"] == "Can't apply",
       "lines not there / there twice / a result that fails the check: can't apply")
    ck(st["2026-01-05-broken.txt"] == "Update file is broken", "a malformed file is reported as broken")
    ck("Test Paper - 09:00-10:30" in page and "appear 2 times" in page and "would not pass" in page,
       "the page previews the change and says why the others can't go")
    B0 = base_of(page)

    for name, why in (("2026-01-02-gone.txt", "old lines not there"), ("2026-01-03-dup.txt", "old lines twice"),
                      ("2026-01-04-badresult.txt", "result breaks the rotation"),
                      ("2026-01-05-broken.txt", "broken file"), ("../app.py", "a path outside the folder"),
                      ("2026-01-09-missing.txt", "a file that does not exist")):
        _, p = post(adm, "/admin/shared/update", {"name": name, "base": B0})
        ck(now() == START and ("Not applied" in p or "No such update" in p),
           f"{why}: refused, schedule.txt untouched")

    _, p = post(adm, "/admin/shared/update", {"name": "2026-01-01-good.txt", "base": "0000000000000000"})
    ck(now() == START and "changed since this page was loaded" in p, "a stale preview: refused, untouched")
    _, p = post(opener(), "/admin/shared/update", {"name": "2026-01-01-good.txt", "base": B0})
    ck(now() == START, "not logged in: untouched")

    # ---- the good one ----
    baks = set(glob.glob(SCHED + ".*.bak"))
    _, p = post(adm, "/admin/shared/update", {"name": "2026-01-01-good.txt", "base": B0})
    after = now()
    want = START.replace(TEST_LINE, "@finals 06.01 | ALL | Test Paper - 09:00-10:30\n"
                                    "@finals 06.02 | ALL | Second Paper - 11:00-12:00")
    ck(after == want, "applied: exactly those lines changed, everything else byte-for-byte the same")
    ck(SERVER_ONLY in after, "the server-only lines are still there")
    ck("Applied: Move the test paper" in p, "and the page says so")
    new_baks = set(glob.glob(SCHED + ".*.bak")) - baks
    ck(len(new_baks) == 1 and open(new_baks.pop(), encoding="utf-8").read() == START,
       "the version it replaced is kept as a .bak")
    _, log = get(adm, "/admin/log")
    ck("shared_update" in log and "2026-01-01-good.txt" in log, "and it is in the admin log")

    _, page = get(adm, "/admin/shared")
    ck(status(page, "2026-01-01-good.txt") == "Applied", "afterwards it shows as applied")
    _, p = post(adm, "/admin/shared/update", {"name": "2026-01-01-good.txt", "base": shared_update.fingerprint(now())})
    ck(now() == want and "already applied" in p, "applying it again does nothing")
    _, home = get(adm, "/admin")
    ck('id="updatesReady"' not in home, "and the dashboard notice is gone")

    # ---- an insertion keeps its anchor line: it must still count as applied ----
    anchor = "@finals 06.02 | ALL | Second Paper - 11:00-12:00"
    upd("2026-01-07-insert.txt", f"""# Add a paper after the second one
<<<<<<< replace
{anchor}
=======
{anchor}
@finals 06.03 | ALL | Third Paper - 08:30-10:00
>>>>>>>
""")
    _, page = get(adm, "/admin/shared")
    _, p = post(adm, "/admin/shared/update", {"name": "2026-01-07-insert.txt", "base": base_of(page)})
    ck(now().count("Third Paper") == 1 and "Applied" in p, "an insertion (anchor line kept) applies")
    _, page = get(adm, "/admin/shared")
    ck(status(page, "2026-01-07-insert.txt") == "Applied",
       f"and then shows as applied, though its anchor line is still there ({status(page, '2026-01-07-insert.txt')})")
    _, p = post(adm, "/admin/shared/update", {"name": "2026-01-07-insert.txt", "base": shared_update.fingerprint(now())})
    ck(now().count("Third Paper") == 1, f"so applying it again does not add the lines twice ({now().count('Third Paper')})")

    # ---- a course-only final ("| course: NAME") passes the schedule.txt check ----
    upd("2026-01-08-course.txt", f"""# A final for one course only
<<<<<<< replace
@finals 06.03 | ALL | Third Paper - 08:30-10:00
=======
@finals 06.03 | ALL | Third Paper - 08:30-10:00
@finals 06.03 | ALL | Personal Finance Exam - 13:30-14:30 | course: Personal Finance
>>>>>>>
""")
    _, page = get(adm, "/admin/shared")
    _, p = post(adm, "/admin/shared/update", {"name": "2026-01-08-course.txt", "base": base_of(page)})
    ck("course: Personal Finance" in now() and "Applied" in p,
       f"a final limited to one course is accepted ({status(page, '2026-01-08-course.txt')})")

    # ---- a file saved from the textarea has Windows line endings ----
    open(SCHED, "w", encoding="utf-8", newline="").write(want.replace("\n", "\r\n"))
    upd("2026-01-06-crlf.txt", """# After a textarea save
<<<<<<< replace
@finals 06.02 | ALL | Second Paper - 11:00-12:00
=======
@finals 06.02 | ALL | Second Paper - 13:00-14:00
>>>>>>>
""")
    _, page = get(adm, "/admin/shared")
    _, p = post(adm, "/admin/shared/update", {"name": "2026-01-06-crlf.txt", "base": base_of(page)})
    ck("Second Paper - 13:00-14:00" in now() and "Applied" in p,
       "it still matches a file saved with \\r\\n line endings")
finally:
    srv.terminate()
    try:
        srv.wait(timeout=5)
    except Exception:
        srv.kill()

print(f"\n{'ALL PASS' if not FAIL else str(len(FAIL)) + ' FAILED'}")
sys.exit(1 if FAIL else 0)
