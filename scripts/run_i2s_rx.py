"""ModelSim I2S regression and evidence export. Run from the repository root."""

import argparse
from pathlib import Path
import re
import shutil
import subprocess
import tempfile

from run_smoke import MEM, ROOT, run, verify_mem
from render_i2s_rx import verify_and_render


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--archive", action="store_true", help="Update docs/w2-t02 evidence")
    args = parser.parse_args()
    for tool in ("vlib", "vlog", "vsim"):
        if not shutil.which(tool):
            raise SystemExit(f"Missing {tool} on PATH")
    build = ROOT / "build"
    build.mkdir(exist_ok=True)
    folder = Path(tempfile.mkdtemp(prefix="i2s-", dir=build))
    print(f"Run directory: {folder}")
    log = []
    for cmd in (("vlog", "-version"), ("vsim", "-version"), ("vlib", "work"),
                ("vlog", "-work", "work", "../../rtl/i2s_rx.v", "../../tb/tb_i2s_rx.v"),
                ("vsim", "-c", "-onfinish", "stop", "work.tb_i2s_rx", "-do",
                 "do ../../scripts/i2s_rx.do")):
        output = run(folder, *cmd)
        log.extend(["$ " + subprocess.list2cmdline(cmd), output])
    text = "\n".join(log)
    if (not re.search(r"(?m)^#\s+PASS$", output)
            or "frames=1035 checks=66240 pulses=1032 golden=1024" not in output
            or "mismatch=0 missed=0 extra=0 errors=0" not in output
            or re.search(r"(?im)^#\s+(FAIL|ERROR|\*\* (Error|Fatal))\b|Errors:\s*[1-9]", text)):
        raise RuntimeError("Missing clean scoreboard verdict")
    checks = [verify_mem(folder), verify_and_render(folder, MEM)]
    print(*checks, sep="\n")
    text = re.sub(r"(?m)^Reading .*/tcl/vsim/pref.tcl$", "Reading <ModelSim>/tcl/vsim/pref.tcl", text)
    (folder / "simulation.log").write_text("\n".join([text, *checks, ""]), encoding="utf-8",
                                           newline="\n")
    if args.archive:
        target = ROOT / "docs/w2-t02"
        target.mkdir(parents=True, exist_ok=True)
        for name in ("simulation.log", "i2s_rx.vcd", "waveform.png"):
            shutil.copyfile(folder / name, target / name)


if __name__ == "__main__":
    main()
