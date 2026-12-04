"""A local single-slot relay. No subprocesses, sockets, or scheduler calls."""
import argparse
from contextlib import closing
from decimal import Decimal, InvalidOperation
import json
from pathlib import Path
import sqlite3
import sys
import time
import uuid


class Refused(ValueError):
    pass


def require(condition, reason):
    if not condition:
        raise Refused(reason)


def nonempty(*args):
    require(all(isinstance(x, str) and x.strip() for x in args), "missing value")


def pending(tag):
    require(tag.startswith("pending:") and len(tag) > 13, "use a unique pending: identifier")


def budget(remaining, floor, estimated):
    """Use the same user-selected window; block at floor or on unknown."""
    try:
        r, f, e = map(Decimal, (remaining, floor, estimated))
    except (InvalidOperation, ValueError, TypeError):
        return False
    return (all(x.is_finite() and 0 <= x <= 100 for x in (r, f, e))
            and r > f and r >= f + e)


def step(db, verb, *args, wake=None, now=None):
    """Transitions and history are committed together, with a 15-minute lease."""
    now = time.time() if now is None else now
    with closing(sqlite3.connect(db, timeout=8, isolation_level=None)) as con:
        con.row_factory = sqlite3.Row
        con.execute("BEGIN IMMEDIATE")
        con.execute("""CREATE TABLE IF NOT EXISTS slot (
            slot INTEGER PRIMARY KEY CHECK(slot=1), task TEXT, owner TEXT,
            state TEXT NOT NULL, wake TEXT, token TEXT, expires REAL,
            evidence TEXT, note TEXT)""")
        con.execute("""CREATE TABLE IF NOT EXISTS events (
            id INTEGER PRIMARY KEY, at REAL NOT NULL, verb TEXT NOT NULL, payload TEXT NOT NULL)""")
        con.execute("INSERT OR IGNORE INTO slot(slot,state) VALUES (1,'idle')")
        current = dict(con.execute("SELECT * FROM slot WHERE slot=1").fetchone())
        state = current["state"]
        task = current["task"]
        changes = {}
        result_only = {}
        nonempty(*args)
        if verb == "status":
            require(not args, "status does not take arguments")
        elif verb in ("queue", "advance", "finish", "skip"):
            if verb == "queue":
                nxt, owner, tag = args
                require(state in ("idle", "finished"), "work already active or reserved")
                require(nxt != task, "use a unique task instance ID")
            elif verb in ("advance", "skip"):
                expected, note, nxt, owner, tag = args
                want = "review" if verb == "advance" else "blocked"
                require(state == want and expected == task, "unexpected task or state")
                require(nxt != task, "use a unique task instance ID")
            else:
                expected, note = args
                require(state == "review" and expected == task, "no matching task in review")
            if verb == "finish":
                changes.update(state="finished", note=note, token=None, wake=None, expires=None)
            else:
                pending(tag)
                changes.update(task=nxt, owner=owner, state="queued", wake=tag, token=None,
                               expires=None, evidence=None, note=None)
        elif verb == "bind":
            tag, actual = args
            pending(tag)
            require(state == "queued" and current["wake"] == tag, "wrong pending request")
            require(not actual.startswith("pending:"), "not a confirmed scheduler ID")
            changes.update(wake=actual)
        elif verb == "reject-wake":
            tag, note = args
            require(state == "queued" and current["wake"] == tag, "unmatched wake")
            changes.update(wake=None, note=note)
        elif verb == "reserve":
            expected, tag = args
            pending(tag)
            require(state == "queued" and expected == task and current["wake"] is None,
                    "wake already reserved or task not ready")
            changes.update(wake=tag)
        elif verb == "claim":
            expected, owner, worker = args
            require(state == "queued" and expected == task and owner == current["owner"],
                    "not this task's queued owner")
            if wake is not None:
                nonempty(wake)
                require(not wake.startswith("pending:") and wake == current["wake"],
                        "stale or superseded wake")
            result_only["consumed_wake"] = current["wake"]
            changes.update(state="working", wake=None, token=worker + ":" + uuid.uuid4().hex,
                           expires=now + 900, note=None)
        elif verb in ("beat", "submit", "block"):
            require(state == "working" and current["token"] == args[0], "stale or foreign worker")
            require(now < current["expires"], "expired lease; verify quiescence before recovery")
            if verb == "beat":
                (token,) = args
                changes.update(expires=now + 900)
            elif verb == "submit":
                token, evidence = args
                changes.update(state="review", evidence=evidence, expires=None, token=None)
            else:
                token, note = args
                changes.update(state="blocked", note=note, expires=None, token=None)
        elif verb in ("recover", "resume"):
            expected, note = args
            require(expected == task and (state == "blocked" if verb == "resume"
                    else state == "working" and now >= current["expires"]),
                    "wrong task, still leased, or not blocked")
            changes.update(state="queued", wake=None, token=None, expires=None, note=note)
        else:
            raise Refused("unknown command")
        if changes:
            sql = ", ".join(k + " = ?" for k in changes)
            con.execute("UPDATE slot SET " + sql + " WHERE slot=1", tuple(changes.values()))
            # Store transition details and evidence, but not the live worker token.
            payload = dict(previous_task=task, previous_evidence=current["evidence"],
                           previous_note=current["note"], observed_wake=wake,
                           changes={k: v for k, v in changes.items() if k != "token"})
            if verb in ("advance", "finish", "skip"):
                payload["review_note"] = note
            con.execute("INSERT INTO events(at,verb,payload) VALUES(?,?,?)",
                        (now, verb, json.dumps(payload, ensure_ascii=False)))
        con.commit()
        return dict(current, **changes, **result_only)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--db", type=Path, default=Path("relay.sqlite3"))
    parser.add_argument("verb")
    parser.add_argument("args", nargs="*")
    parser.add_argument("--wake", help="confirmed ID for a scheduled claim")
    opts = parser.parse_args()
    try:
        if opts.verb == "budget":
            admitted = budget(*opts.args)
            print(json.dumps({"admit": admitted}))
            return 0 if admitted else 2
        require(opts.wake is None or opts.verb == "claim", "--wake applies only to claim")
        print(json.dumps(step(opts.db, opts.verb, *opts.args, wake=opts.wake),
                         ensure_ascii=False, indent=2))
        return 0
    except (ValueError, TypeError, IndexError, sqlite3.Error) as exc:
        print(str(exc), file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
