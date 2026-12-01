"""Quota counting for the panel (Bilendi): who may start the interview, and who is
sent to the "quota full" link.

Bilendi counts nothing on its side: the study must decide, from the profile
answers, whether this participant still fits a quota, and send them to the
quota-full redirect if not. This module does the counting. It is deliberately
small and boring.

HOW IT WORKS
A ledger file (one JSON line per event) lives next to the session records, on the
persistent /home mount. Each participant has a latest state in it:
  reserved   the participant passed the quota check and is doing the interview.
             Holds a place for RESERVATION_SECS, then is released automatically,
             so someone who walks away does not block a place for ever.
  completed  the interview was verified finished (see app._finish_gate). Counts
             for good.
A participant counts against a quota if their latest state is completed, or
reserved and still within RESERVATION_SECS.

WHY RESERVATIONS: without them, many participants could pass the check at the
same moment, all before any of them finishes, and the quota would be exceeded.
Reserving at the start of the interview, and counting reservations, prevents
that.

SAFE UNDER CONCURRENCY: every check-and-write happens while holding an exclusive
lock on a lock file, so two participants arriving together cannot both take the
last place. This relies on fcntl, i.e. Linux (Azure App Service on Linux) and a
single app instance, or at least one shared /home mount that supports file
locks. If the app is scaled out to several instances, check this again.

The quotas themselves (targets per category) live in config.QUOTA_TARGETS, empty
until they are decided: with no targets, nothing is counted and nobody is sent to
quota full.

KEYED BY PARTICIPANT ID, not by browser session, so a participant who reloads the
page and starts again does not take a second place.
"""
import json
import math
import os
import time
from pathlib import Path

try:
    import fcntl
except ImportError:            # not Linux: no locking, fine for local tests only
    fcntl = None

LEDGER = Path(os.environ.get("QUOTA_LEDGER", "/home/interviews/quota_ledger.jsonl"))

# MANUAL SOFTNESS. The quotas are strict by default and relax only when the person
# running the study says so, from the admin panel. The choice is stored here, per
# quota variable, and read at every reservation, so a change applies at once to
# every new participant. A variable absent from the file follows the automatic
# schedule (strict). Values: a tolerance (0.0 = strict, 0.1 = ceilings 10 % above
# the targets, ...) or null = no limit at all on that variable.
SETTINGS = Path(os.environ.get("QUOTA_SETTINGS",
                               "/home/interviews/quota_settings.json"))
LEVELS = [("Strict", 0.0), ("+10 %", 0.10), ("+20 %", 0.20), ("+30 %", 0.30),
          ("Libre (aucune limite)", None)]

# A started interview holds its place this long. Longer than the interview (about
# 20 minutes) plus the time to answer the final questions.
RESERVATION_SECS = 90 * 60


class _Lock:
    def __enter__(self):
        LEDGER.parent.mkdir(parents=True, exist_ok=True)
        self.f = open(str(LEDGER) + ".lock", "a")
        if fcntl:
            fcntl.flock(self.f, fcntl.LOCK_EX)
        return self

    def __exit__(self, *exc):
        if fcntl:
            fcntl.flock(self.f, fcntl.LOCK_UN)
        self.f.close()


def _read():
    out = []
    if LEDGER.exists():
        for line in LEDGER.read_text(encoding="utf-8").splitlines():
            try:
                out.append(json.loads(line))
            except ValueError:
                continue
    return out


def _append(entry):
    with open(LEDGER, "a", encoding="utf-8") as f:
        f.write(json.dumps(entry, ensure_ascii=False) + "\n")
        f.flush()
        os.fsync(f.fileno())


def _active(entries, now):
    """Participants who currently hold a place: pid -> their latest entry."""
    latest = {}
    for e in entries:
        latest[e.get("pid")] = e
    return {pid: e for pid, e in latest.items()
            if e.get("status") == "completed"
            or (e.get("status") == "reserved"
                and now - e.get("t", 0) < RESERVATION_SECS)}


def phase_of(n_active, total, phases):
    """(phase number, tolerance) for the current progress. phases is a list of
    (progress, tolerance) sorted by progress, e.g. [(0, 0), (0.75, 0.2),
    (0.95, None)]: from that share of `total` onwards the tolerance applies. A
    tolerance of 0 means strict targets, 0.2 means ceilings 20 % above the
    targets, None means no category limit at all (only the total counts)."""
    progress = n_active / total if total else 0
    number, tol = 1, 0.0
    for i, (start, t) in enumerate(phases or []):
        if progress >= start:
            number, tol = i + 1, t
    return number, tol


def ceiling(target, tolerance):
    """The most places a category may hold at this tolerance: the target itself,
    or the target plus the tolerance rounded up, never less than the target."""
    if not tolerance:
        return target
    return max(target, math.ceil(target * (1 + tolerance)))


def load_settings():
    """{variable: tolerance or None} set by hand in the admin panel; {} when none
    (everything strict) or when the file cannot be read."""
    try:
        return json.loads(SETTINGS.read_text(encoding="utf-8")).get("tolerance", {})
    except Exception:
        return {}


def save_settings(tolerance, now=None):
    """Store the manual softness: {variable: tolerance or None}. Keeps a short
    history of changes in the same file. Written to a temporary file then renamed,
    so a participant arriving at that moment never reads half a file."""
    now = time.time() if now is None else now
    with _Lock():
        try:
            history = json.loads(SETTINGS.read_text(encoding="utf-8")).get("history", [])
        except Exception:
            history = []
        history.append({"t": now, "tolerance": tolerance})
        tmp = SETTINGS.with_name(SETTINGS.name + ".tmp")
        tmp.write_text(json.dumps({"tolerance": tolerance, "history": history[-30:]},
                                  ensure_ascii=False, indent=1), encoding="utf-8")
        tmp.replace(SETTINGS)


def effective_tolerance(var, n_active, total, phases, manual):
    """The tolerance in force for one variable: the manual setting if there is one,
    otherwise the automatic phase."""
    if var in manual:
        return manual[var]
    return phase_of(n_active, total, phases)[1]


def try_reserve(pid, cats, targets, now=None, total=None, phases=None,
                relative=None, min_stated=30, overrides=None):
    """Take a place for this participant, or report the quota is full.

    cats: {variable: category} for this participant, e.g. {"gender": "Femme"}.
    targets: {variable: {category: maximum}}. A category with no target is not
    limited (a variable or category absent from targets never blocks anyone).
    total: the number of participants wanted. Nobody is admitted once that many
    hold a place (completed or in progress), whatever their profile.
    phases: how the category limits relax as the total fills (see phase_of);
    without it the targets are strict.
    relative: {variable: {category: percent}} for variables answered by only part
    of the sample (such as the party a person feels closest to: some say "none").
    A target in percent cannot be turned into a number of places in advance, so
    the limit is a SHARE of those who have answered with one of the listed
    categories: a category is full when taking one more participant would push its
    share above its percent (plus the tolerance of the current phase, and rounded
    up). Not applied until min_stated participants have answered, so the first
    few cannot lock anything.
    overrides: {variable: tolerance or None}, the manual softness; read from the
    settings file when not given (see load_settings).
    Returns ("ok", note) or ("full", reason)."""
    now = time.time() if now is None else now
    with _Lock():
        active = _active(_read(), now)
        if pid in active:
            return "ok", "already counted"
        n_active = len(active)
        if total and n_active >= total:
            _append({"pid": pid, "t": now, "status": "refused", "var": "total"})
            return "full", f"total ({n_active}/{total})"
        number, tol = phase_of(n_active, total, phases)
        manual = overrides if overrides is not None else load_settings()
        for var, table in targets.items():
            t_var = manual[var] if var in manual else tol
            if t_var is None:
                continue
            value = cats.get(var)
            target = table.get(value)
            if target is None:
                continue
            cap = ceiling(target, t_var)
            n = sum(1 for e in active.values()
                    if (e.get("cats") or {}).get(var) == value)
            if n >= cap:
                _append({"pid": pid, "t": now, "status": "refused", "var": var,
                         "value": value})
                return "full", f"{var}={value} ({n}/{cap})"
        if tol is not None:
            for var, table in (relative or {}).items():
                share = table.get(cats.get(var))
                if share is None:
                    continue
                stated = [e for e in active.values()
                          if (e.get("cats") or {}).get(var) in table]
                if len(stated) < min_stated:
                    continue
                mine = sum(1 for e in stated if e["cats"].get(var) == cats.get(var))
                cap = math.ceil(share / 100 * (1 + (tol or 0)) * (len(stated) + 1))
                if mine + 1 > cap:
                    return "full", (f"{var}={cats.get(var)} ({mine} of "
                                    f"{len(stated)} answered, ceiling {cap})")
        _append({"pid": pid, "t": now, "status": "reserved", "cats": cats})
        return "ok", f"reserved (phase {number}, {n_active + 1} places)"


def progress(total, phases, now=None):
    """(places held, phase number, tolerance) for the admin panel. Read-only."""
    now = time.time() if now is None else now
    with _Lock():
        n = len(_active(_read(), now))
    number, tol = phase_of(n, total, phases)
    return n, number, tol


def mark_completed(pid, now=None):
    """The participant's interview was verified finished: their place is now
    permanent. Does nothing if they never held a place (quotas off)."""
    now = time.time() if now is None else now
    with _Lock():
        entries = _read()
        mine = [e for e in entries if e.get("pid") == pid]
        if not mine:
            return False
        _append({"pid": pid, "t": now, "status": "completed",
                 "cats": mine[-1].get("cats") or {}})
        return True


def counts(targets, now=None):
    """{variable: {category: (taken, target)}} for display. Read-only."""
    now = time.time() if now is None else now
    with _Lock():
        active = _active(_read(), now)
    out = {}
    for var, table in targets.items():
        out[var] = {}
        for value, target in table.items():
            n = sum(1 for e in active.values()
                    if (e.get("cats") or {}).get(var) == value)
            out[var][value] = (n, target)
    return out


def summary(now=None):
    """Numbers for the admin panel: participants who completed, who hold a place
    in progress, and whose reservation has expired (released). Read-only."""
    now = time.time() if now is None else now
    with _Lock():
        entries = _read()
    latest = {}
    for e in entries:
        latest[e.get("pid")] = e
    out = {"completed": 0, "in_progress": 0, "expired": 0}
    for e in latest.values():
        if e.get("status") == "completed":
            out["completed"] += 1
        elif e.get("status") == "reserved":
            if now - e.get("t", 0) < RESERVATION_SECS:
                out["in_progress"] += 1
            else:
                out["expired"] += 1
    return out


def recent(n=15, now=None):
    """The latest n participants (newest first) with their state and how long ago
    it was set, for the admin panel. Read-only."""
    now = time.time() if now is None else now
    with _Lock():
        entries = _read()
    latest = {}
    for e in entries:
        latest[e.get("pid")] = e
    rows = []
    for pid, e in sorted(latest.items(), key=lambda kv: kv[1].get("t", 0),
                         reverse=True)[:n]:
        status = e.get("status")
        if status == "reserved" and now - e.get("t", 0) >= RESERVATION_SECS:
            status = "expired"
        rows.append({"participant": pid, "state": status,
                     "minutes ago": round((now - e.get("t", 0)) / 60),
                     "categories": json.dumps(e.get("cats") or {},
                                              ensure_ascii=False)})
    return rows


def reset(now=None):
    """Start the counts again from zero. The ledger is not deleted: it is renamed
    to quota_ledger_archive_<date>.jsonl next to it, so nothing is lost. Returns
    the archive's path, or None if there was nothing to archive."""
    now = time.time() if now is None else now
    with _Lock():
        if not LEDGER.exists() or LEDGER.stat().st_size == 0:
            return None
        stamp = time.strftime("%Y%m%dT%H%M%S", time.gmtime(now))
        archive = LEDGER.with_name(f"quota_ledger_archive_{stamp}.jsonl")
        LEDGER.rename(archive)
        return str(archive)


def counts_relative(relative, now=None):
    """{variable: (answered, {category: taken})} for the admin panel: how many
    participants answered with one of the listed categories, and how many in each.
    Read-only."""
    now = time.time() if now is None else now
    with _Lock():
        active = _active(_read(), now)
    out = {}
    for var, table in (relative or {}).items():
        stated = [e for e in active.values()
                  if (e.get("cats") or {}).get(var) in table]
        out[var] = (len(stated),
                    {cat: sum(1 for e in stated if e["cats"].get(var) == cat)
                     for cat in table})
    return out


def refusals(hours=48, now=None):
    """{(variable, category): number of participants refused} over the last
    `hours` hours, so the person running the study can see WHICH quota is turning
    people away before deciding what to relax. Read-only. "total" is the overall
    cap. Each refused attempt counts once, even if the same person tries again."""
    now = time.time() if now is None else now
    with _Lock():
        entries = _read()
    seen, out = set(), {}
    for e in entries:
        if e.get("status") != "refused" or now - e.get("t", 0) > hours * 3600:
            continue
        key = (e.get("pid"), e.get("var"), e.get("value"))
        if key in seen:
            continue
        seen.add(key)
        k = (e.get("var"), e.get("value"))
        out[k] = out.get(k, 0) + 1
    return out