"""Waiting for the right thing instead of for a while.

The suite used to spend about 60% of its time asleep: time.sleep(3) after
starting each test's server (it is up in well under a second), and a fixed
wait_for_timeout(300..1500) after most clicks. Fixed waits are also the
flaky kind -- on a busy machine 400 ms is sometimes not enough.

These wait for the event itself:
  wait_up(port)          the test's server answers
  ready(page)            app.html finished starting up (its first render)
  renders(page)          how many times app.html has rendered so far
  settle(page, n)        wait for a render after n (the click redrew the page)

They rely on two lines in app.html: window.__ssa.ready (set at the end of
init) and window.__ssa.renders (counted at the end of render). Both are
inert in normal use.
"""
import os
import shutil
import time
import urllib.error
import urllib.request

_OPENER = urllib.request.build_opener(urllib.request.ProxyHandler({}))


def wait_up(port, timeout=30):
    """Return as soon as the server on `port` answers any HTTP request."""
    url = f"http://127.0.0.1:{port}/login"
    t0 = time.time()
    while time.time() - t0 < timeout:
        try:
            _OPENER.open(url, timeout=2).read()
            return
        except urllib.error.HTTPError:
            return                      # a 4xx/5xx is still an answer: it is up
        except Exception:
            time.sleep(0.1)
    raise SystemExit(f"the test server on port {port} did not start within {timeout}s")


def ready(page, timeout=15000):
    """app.html has finished init(): data loaded and the first render done."""
    page.wait_for_function("() => window.__ssa && window.__ssa.ready === true", timeout=timeout)


def renders(page):
    return page.evaluate("() => (window.__ssa && window.__ssa.renders) || 0")


def settle(page, before, timeout=4000):
    """Wait until app.html has rendered again since `before` (from renders()).

    For actions that redraw the page: Save, a view switch, Today. If no render
    comes (the action was refused, say), it gives up quietly after `timeout`
    -- the old fixed wait would have carried on too, just blind."""
    try:
        page.wait_for_function("n => window.__ssa && window.__ssa.renders > n",
                               arg=before, timeout=timeout)
    except Exception:
        pass
    # a render can be followed by a second one in the same tick (an axis refit,
    # reloadMine after a save); let the frame finish
    page.evaluate("() => new Promise(r => requestAnimationFrame(() => requestAnimationFrame(r)))")


# The cloud machine these tests were written on has Chromium at a fixed path;
# a laptop has Playwright's own download instead (python3 -m playwright install
# chromium). launch(**CHROMIUM) works on both.
_CLOUD_CHROMIUM = "/opt/pw-browsers/chromium"
CHROMIUM = {"executable_path": _CLOUD_CHROMIUM} if os.path.exists(_CLOUD_CHROMIUM) else {}

# Sample Veracross PDFs (real students -- private repo only, never in the
# cloud copy): SSA_PDFS, or /tmp/pdfs.
PDF_DIR = os.environ.get("SSA_PDFS", "/tmp/pdfs")


# What a test's private copy of the app leaves out. On the cloud machine the
# app folder holds just the app; on the laptop it is the whole Smart Schedule
# folder -- .git, the public clone (ss-fresh), the old broken one, _to_delete,
# Claude outputs -- and copying all that made some tests take 30-80 s there.
NOT_APP = ("push", "push.zip", "__pycache__", "*.db", ".git", "ss-fresh", "smart-schedule*",
           "_to_delete", "_unz", "Claude outputs", "tests.zip", "*.bak", ".test_times", ".DS_Store")


def copy_app(src, dst, ignore=None):
    """shutil.copytree for the app, minus NOT_APP (plus the caller's own ignore)."""
    base = shutil.ignore_patterns(*NOT_APP)
    def ign(d, names):
        out = set(base(d, names))
        if ignore:
            out |= set(ignore(d, names))
        return out
    shutil.copytree(src, dst, ignore=ign)
