"""Read one bounded, repository-specific receipt dispatched by the watchdog App."""
import base64
from datetime import datetime, timedelta, timezone
import json
import os
from pathlib import Path
import zlib

ACTOR = "jsdyer-coolcode-watchdog[bot]"
MAXIMUM = 2_000_000


def unique(items):
    result = dict(items)
    if len(result) != len(items):
        raise ValueError("Duplicate evidence key")
    return result


def reject_number(value):
    raise ValueError("Invalid evidence number")


def decode(encoded, repo, now):
    if not isinstance(encoded, str) or not 1 <= len(encoded) <= 60_000:
        raise ValueError("Receipt size outside limits")
    decoder = zlib.decompressobj(31)
    body = decoder.decompress(base64.b64decode(encoded, validate=True), MAXIMUM + 1)
    if not decoder.eof or decoder.unused_data or len(body) > MAXIMUM:
        raise ValueError("Invalid, oversized or concatenated evidence")
    obj = json.loads(body.decode("utf-8"), object_pairs_hook=unique, parse_constant=reject_number)
    if (not isinstance(obj, dict) or set(obj) != {"v", "repo", "checked_at", "evidence"}
            or type(obj["v"]) is not int or obj["v"] != 1 or obj["repo"] != repo
            or not isinstance(obj["evidence"], dict) or not obj["evidence"]):
        raise ValueError("Unexpected collector or receipt schema")
    at = datetime.strptime(obj["checked_at"], "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)
    if at.strftime("%Y-%m-%dT%H:%M:%SZ") != obj["checked_at"] or not now - timedelta(minutes=90) <= at <= now:
        raise ValueError("Receipt expired or dated in the future")
    return obj["evidence"], obj["checked_at"]


def receive(env, now):
    repo = env["GITHUB_REPOSITORY"]
    if (not repo.startswith("jsdyer/") or env["GITHUB_EVENT_NAME"] != "workflow_dispatch"
            or env["GITHUB_REF"] != "refs/heads/main" or env["GITHUB_RUN_ATTEMPT"] != "1"
            or env["GITHUB_ACTOR"] != ACTOR or env["GITHUB_TRIGGERING_ACTOR"] != ACTOR):
        raise ValueError("Only a fresh watchdog dispatch on main is supported")
    event = json.loads(Path(env["GITHUB_EVENT_PATH"]).read_text())
    return decode(event["inputs"]["receipt"], repo, now)


if __name__ == "__main__":
    from vps_recovery import apply
    apply(*receive(os.environ, datetime.now(timezone.utc)))
