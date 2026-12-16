"""The calls ``linecaster.execution.sky`` makes to SkyPilot, run by SkyPilot's own Python.

SkyPilot is installed as a tool of its own (``uv tool install "skypilot[...]"``), not into linecaster's environments:
its pins would move packages the pipelines need. ``linecaster.execution.sky`` runs this file with the Python of the
``sky`` command (``python -I sky_client.py COMMAND``, the arguments as JSON on stdin) and reads its JSON answer from the
line of stdout that starts with ``MARK``. It imports only the standard library and SkyPilot, never linecaster.

Commands: ``health`` (the API server answers; the client must not start one of its own, which would be another
installation's), ``launch`` (``{"task": <task YAML as a dict>, "name": ...}``; the secrets come from the environment,
``LINECASTER_SKY_SECRET_<NAME>``), ``queue`` (``{"job_ids": [...]}`` or ``{"name_match": ...}``), ``cancel``
(``{"job_ids": [...]}``).
"""
import json
import os
import sys
import urllib.request

SECRET_PREFIX = "LINECASTER_SKY_SECRET_"
#: the answer's line on stdout (SkyPilot may print lines of its own)
MARK = "LINECASTER_SKY_ANSWER "


def endpoint() -> str:
    return os.environ.get("SKYPILOT_API_SERVER_ENDPOINT", "http://127.0.0.1:46580").rstrip("/")


def health(_: dict) -> dict:
    try:
        with urllib.request.urlopen(f"{endpoint()}/api/health", timeout=10) as r:
            return {"ok": True, "health": json.loads(r.read().decode() or "{}")}
    except Exception as e:  # noqa: BLE001 - not answering is the answer
        return {"ok": False, "problem": f"{type(e).__name__}: {e}"}


def _plain(record) -> dict:
    out = {}
    for k, v in dict(record).items():
        v = getattr(v, "value", v)
        try:
            json.dumps(v)
        except TypeError:
            v = str(v)
        out[k] = v
    return out


def launch(args: dict) -> dict:
    import sky

    secrets = [(k[len(SECRET_PREFIX):], v) for k, v in os.environ.items() if k.startswith(SECRET_PREFIX)]
    task = sky.Task.from_yaml_config(dict(args["task"]), secrets_overrides=secrets or None)
    job_ids, _ = sky.get(sky.jobs.launch(task, name=args["name"]))
    ids = job_ids if isinstance(job_ids, (list, tuple)) else [job_ids]
    return {"job_ids": [int(i) for i in ids]}


def queue(args: dict) -> dict:
    import sky

    found = sky.get(sky.jobs.queue_v2(refresh=False, skip_finished=False, job_ids=args.get("job_ids") or None,
                                      name_match=args.get("name_match")))
    records = found[0] if isinstance(found, tuple) else found
    return {"jobs": [_plain(r) for r in records]}


def cancel(args: dict) -> dict:
    import sky

    if args.get("job_ids"):
        sky.get(sky.jobs.cancel(job_ids=[int(j) for j in args["job_ids"]]))
    return {"cancelled": args.get("job_ids") or []}


COMMANDS = {"health": health, "launch": launch, "queue": queue, "cancel": cancel}


def main() -> None:
    command = sys.argv[1] if len(sys.argv) > 1 else ""
    if command not in COMMANDS:
        sys.exit(f"usage: sky_client.py {{{','.join(COMMANDS)}}} < ARGS.json")
    if command != "health" and not health({})["ok"]:
        print(MARK + json.dumps({"error": f"SkyPilot's API server does not answer at {endpoint()}: start it "
                                          "first (sky api start)"}))
        sys.exit(3)
    raw = sys.stdin.read()
    try:
        answer = COMMANDS[command](json.loads(raw) if raw.strip() else {})
    except Exception as e:  # noqa: BLE001 - the caller reads the error
        print(MARK + json.dumps({"error": f"{type(e).__name__}: {e}"}))
        sys.exit(1)
    print(MARK + json.dumps(answer))


if __name__ == "__main__":
    main()
