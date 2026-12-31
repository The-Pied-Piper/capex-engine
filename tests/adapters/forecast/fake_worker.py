"""A worker process that misbehaves in a chosen way, for the tests of the worker-process
dispatcher. Run as `python -m tests.adapters.forecast.fake_worker <folder>` from the repository
root: the last part of `<folder>` names the behaviour, and its parent holds the files the
workers leave for the test (`pids/<pid>`, `live/<pid>`, `widest.txt`).

- `real`: records its pid, then is the real worker (the folder is the real store's folder).
- `noisy`: writes 300,000 characters to standard error, then answers normally.
- `noisyfirst`: writes 300,000 characters to standard error before it reads its packet.
- `crash`: exits with code 3 after writing a complaint.
- `empty`: exits cleanly without an answer.
- `garbage`: answers text that is not JSON.
- `refuse`: answers a refusal that speaks version 4.
- `newer`: answers a stage 1 result in version 4.
- `count`: records how many workers are alive at once and answers every stage 1 packet.
- `threads`: records the thread-pool variables it was started with in `threads.txt`, and answers
  every stage 1 packet.
- `slowcrash`: the worker given the asset `crash` crashes, the others wait a long time (and must
  be killed).
"""

from __future__ import annotations

import os
import sys
import time
from pathlib import Path

from capex_engine.composition import worker_main

STAGE1_ANSWER = '{"version":3,"type":"stage1_result","body":{"key":"k","error":null}}'


def main(folder: str) -> int:
    path = Path(folder)
    mode, parent = path.name, path.parent
    pids = parent / "pids"
    pids.mkdir(exist_ok=True)
    (pids / str(os.getpid())).write_text("")
    if mode == "real":
        return worker_main.main([folder])
    if mode == "noisyfirst":  # fills standard error before it reads its packet
        sys.stderr.write("x" * 300_000)
        sys.stdin.buffer.read()
        sys.stdout.write(STAGE1_ANSWER)
        return 0
    packet = sys.stdin.buffer.read().decode()
    if mode == "crash":
        sys.stderr.write("boom: the worker fell over\n")
        return 3
    if mode == "empty":
        return 0
    if mode == "garbage":
        sys.stdout.write("this is not json")
    elif mode == "refuse":
        sys.stdout.write('{"version":4,"type":"refusal","body":{"reason":"too new for me"}}')
    elif mode == "newer":
        sys.stdout.write(STAGE1_ANSWER.replace('"version":3', '"version":4'))
    elif mode == "count":
        live = parent / "live"
        live.mkdir(exist_ok=True)
        (live / str(os.getpid())).write_text("")
        time.sleep(0.5)
        with (parent / "widest.txt").open("a") as record:
            record.write(f"{len(list(live.iterdir()))}\n")
        (live / str(os.getpid())).unlink()
        sys.stdout.write(STAGE1_ANSWER)
    elif mode == "threads":
        names = ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS")
        (parent / "threads.txt").write_text(",".join(os.environ.get(n, "") for n in names))
        sys.stdout.write(STAGE1_ANSWER)
    elif mode == "noisy":
        sys.stderr.write("x" * 300_000)  # far more than a pipe holds
        sys.stdout.write(STAGE1_ANSWER)
    elif mode == "slowcrash":
        if '"id":"crash"' not in packet:
            time.sleep(120)
        time.sleep(1)
        return 3
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1]))
