"""Compile, run, independently check the MEM and VCD, then publish evidence."""

import argparse
import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile

from render_smoke import render

ROOT = Path(__file__).resolve().parents[1]
MEM = ROOT / "test_vectors/e2e/sine440/pcm.mem"


def run(folder, *cmd):
    # Keep simulator scratch files local, including on restricted Windows hosts.
    env = dict(os.environ, TEMP=str(folder), TMP=str(folder), TMPDIR=str(folder))
    proc = subprocess.run(cmd, cwd=folder, env=env, stdout=subprocess.PIPE,
                          stderr=subprocess.STDOUT, text=True, errors="replace", timeout=90)
    output = "\n".join(line.rstrip() for line in proc.stdout.splitlines())
    print(output)
    if proc.returncode:
        raise RuntimeError(f"{cmd[0]} returned {proc.returncode}")
    return output


def verify_mem(folder):
    words = MEM.read_text("ascii").splitlines()
    if len(words) != 1024 or any(not re.fullmatch("[0-9a-fA-F]{6}", s) for s in words):
        raise ValueError("Expected exactly 1024 six-digit PCM words")
    dumped = (folder / "pcm_signed.txt").read_text("ascii").splitlines()
    for i, (word, text) in enumerate(zip(words, dumped, strict=True)):
        expected = int.from_bytes(bytes.fromhex(word), "big", signed=True)
        if int(text) != expected:
            raise ValueError(f"Address {i}: {word} expected {expected}, got {text}")
    return "MEM CHECK: 1024/1024 signed words matched"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--archive", action="store_true", help="Update docs/w2-t01 evidence")
    args = parser.parse_args()
    for tool in ("vlib", "vlog", "vsim"):
        if not shutil.which(tool):
            raise SystemExit(f"Missing {tool} on PATH. See docs/w2-t01/README.md")
    build = ROOT / "build"
    build.mkdir(exist_ok=True)
    # Fresh library and output files on each invocation. Retain failed runs for diagnosis.
    folder = Path(tempfile.mkdtemp(prefix="smoke-", dir=build))
    print(f"Run directory: {folder}")
    commands = [
        ("vlog", "-version"), ("vsim", "-version"), ("vlib", "work"),
        ("vlog", "-work", "work", "../../rtl/signed_smoke.v", "../../tb/tb_signed_smoke.v"),
        ("vsim", "-c", "-onfinish", "stop", "work.tb_signed_smoke", "-do",
         "do ../../scripts/smoke.do"),
    ]
    log = []
    for cmd in commands:
        output = run(folder, *cmd)
        log.extend(["$ " + subprocess.list2cmdline(cmd), output])
    if (not re.search(r"(?m)^#\s+PASS$", output)
            or "cycles=10 errors=0" not in output
            or re.search(r"(?im)^#\s+(FAIL|ERROR|\*\* (Error|Fatal))\b", output)
            or re.search(r"Errors:\s*[1-9]", output)):
        raise RuntimeError("Missing clean testbench verdict")
    end = re.search(r"Time:\s*(\d+)\s*ns\b", output)
    if not end or int(end[1]) != 109:
        raise RuntimeError("Unexpected simulation end time")
    checks = [verify_mem(folder), render(folder, int(end[1]))]
    print(*checks, sep="\n")
    # Strip machine-specific installation prefixes, keep all simulator diagnostics.
    text = "\n".join(log + checks) + "\n"
    text = re.sub(r"(?m)^Reading .*/tcl/vsim/pref.tcl$", "Reading <ModelSim>/tcl/vsim/pref.tcl", text)
    (folder / "simulation.log").write_text(text, encoding="utf-8", newline="\n")
    if args.archive:
        target = ROOT / "docs/w2-t01"
        target.mkdir(parents=True, exist_ok=True)
        for name in ("simulation.log", "smoke.vcd", "waveform.png"):
            shutil.copyfile(folder / name, target / name)


if __name__ == "__main__":
    main()
