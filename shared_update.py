"""One-click updates to the server's schedule.txt, shipped with the code.

schedule.txt is edited ON THE SERVER (/admin/shared) and is deliberately not
in push.zip -- pushing the laptop's copy would undo whatever the admin changed
there. So a change that comes with the code (the school publishes the finals
timetable, say) used to mean hand-editing the textarea: find the old lines,
delete them, paste the new ones, hope nothing else got touched.

Instead, the change ships as a small file in shared_updates/:

    # Fall 2026 finals, the school's schedule
    <<<<<<< replace
    @finals 12.17 | 11,12 | History Assessment - 08:30-10:00
    ...the lines as they are now...
    =======
    @finals 12.16 | ALL | Science Assessment - 08:30-10:00
    ...what they become...
    >>>>>>>

/admin/shared lists these with a preview and an Apply button. Apply only
goes through when every OLD block is in the server's file exactly once; if
someone edited those lines by hand, or they appear twice, nothing changes and
the page says which block did not match. Everything outside the blocks --
the server-only dated entries -- is left exactly as it is.

The first comment line is the title. Blank lines and comments between blocks
are ignored; anything else outside a block is an error (so a half-deleted
marker is caught at build time, not on the server).

Pure functions only: build_push.py imports this to check the files before
they ship, without importing app.py.
"""
import difflib
import hashlib
import re

UPDATE_NAME = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]*\.txt$")
START, MID, END = "<<<<<<< replace", "=======", ">>>>>>>"


def _trim(block):
    """Blank lines at either end of a block are formatting, not content."""
    while block and not block[0].strip():
        block = block[1:]
    while block and not block[-1].strip():
        block = block[:-1]
    return block


def parse(text):
    """-> (title, [(old_lines, new_lines), ...], error or None)."""
    title, hunks, state, old, new = "", [], None, [], []
    for n, raw in enumerate((text or "").replace("\r\n", "\n").split("\n"), 1):
        line = raw.rstrip()
        if state is None:
            if line == START:
                state, old, new = "old", [], []
            elif line.startswith(("<<<<<<<", "=======", ">>>>>>>")):
                return title, [], f"line {n}: {line!r} is outside a block"
            elif line.startswith("#"):
                if not title:
                    title = line.lstrip("#").strip()
            elif line.strip():
                return title, [], f"line {n}: text outside a block ({line[:60]!r})"
        elif state == "old":
            if line == MID:
                state = "new"
            elif line.startswith(("<<<<<<<", ">>>>>>>")):
                return title, [], f"line {n}: expected {MID!r} before {line!r}"
            else:
                old.append(line)
        else:
            if line == END:
                old, new = _trim(old), _trim(new)
                if not old:
                    return title, [], f"line {n}: a block with nothing to replace"
                hunks.append((old, new))
                state = None
            elif line.startswith(("<<<<<<<", "=======")):
                return title, [], f"line {n}: expected {END!r} before {line!r}"
            else:
                new.append(line)
    if state is not None:
        return title, [], "the last block is not closed with " + repr(END)
    if not hunks:
        return title, [], "no <<<<<<< replace blocks in it"
    return title, hunks, None


def _find(lines, block):
    """Every index where `block` starts in `lines` (trailing spaces ignored)."""
    norm, k = [l.rstrip() for l in lines], len(block)
    return [i for i in range(len(lines) - k + 1) if norm[i:i + k] == block]


def fingerprint(text):
    """Short hash of the file as previewed, so Apply can refuse if it changed."""
    return hashlib.sha1((text or "").replace("\r\n", "\n").encode("utf-8")).hexdigest()[:16]


def plan(update_text, current_text):
    """What applying this update to `current_text` would do.

    -> dict(title, status, reasons, result, diff)
       status: "ready"   every block found exactly once; `result` is the new file
               "applied" every block's new lines are there and its old ones gone
               "conflict" anything else -- `reasons` says which block and why
               "broken"  the update file itself does not parse
    """
    title, hunks, err = parse(update_text)
    if err:
        return dict(title=title, status="broken", reasons=[err], result=None, diff=[])
    cur = (current_text or "").replace("\r\n", "\n")
    lines = cur.split("\n")
    def done_(old, new):
        if not new:                      # a deletion: done once the old lines are gone
            return not _find(lines, old)
        if not _find(lines, new):
            return False
        # an insertion keeps its anchor (the old lines are inside the new
        # ones), so the old lines still being there does not mean "not done"
        return not _find(lines, old) or bool(_find(new, old))
    done = [done_(old, new) for old, new in hunks]
    if all(done):
        return dict(title=title, status="applied", reasons=[], result=None, diff=[])

    reasons, out = [], list(lines)
    for i, (old, new) in enumerate(hunks, 1):
        at = _find(out, old)
        if len(at) == 1:
            out[at[0]:at[0] + len(old)] = new
        elif not at:
            reasons.append(f"block {i}: its old lines (starting {old[0][:50]!r}) are not in "
                           "schedule.txt as they are -- edited by hand, or already changed")
        else:
            reasons.append(f"block {i}: its old lines appear {len(at)} times, so which one "
                           "to replace is a guess")
    if reasons:
        return dict(title=title, status="conflict", reasons=reasons, result=None, diff=[])
    result = "\n".join(out)
    diff = [l for l in difflib.unified_diff(lines, out, lineterm="", n=1)][2:]
    return dict(title=title, status="ready", reasons=[], result=result, diff=diff)
