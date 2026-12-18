#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Collect Orbis CLI's Windows dependency license evidence at the pinned tag."""
import json
import pathlib
import re
import shutil
import subprocess
import sys

repo, dest = map(pathlib.Path, sys.argv[1:])
repo = repo.resolve()
dest = dest.resolve()
dest.mkdir(parents=True, exist_ok=True)
target = "x86_64-pc-windows-msvc"
def cargo(*args):
    return subprocess.check_output(["cargo", *args], cwd=repo, text=True)
tree = cargo("tree", "--locked", "-p", "orbis-cli", "--target", target,
             "--edges", "normal,build", "--prefix", "none", "--format", "{p}")
(dest / "dependency-tree.txt").write_text(tree)
selected = set()
for line in tree.splitlines():
    if not line or line.startswith("["):
        continue
    match = re.match(r"^(\S+) v(\S+)", line)
    if not match:
        raise SystemExit(f"Unrecognized cargo tree row: {line!r}")
    selected.add(match.groups())
metadata = json.loads(cargo("metadata", "--locked", "--format-version", "1", "--filter-platform", target))
rows = []
found = set()
for pkg in sorted(metadata["packages"], key=lambda p: (p["name"], p["version"])):
    pair = (pkg["name"], pkg["version"])
    if pair not in selected:
        continue
    found.add(pair)
    root = pathlib.Path(pkg["manifest_path"]).parent
    target_dir = dest / "notices" / (pkg["name"] + "-" + pkg["version"])
    paths = {p for p in root.iterdir() if p.is_file() and p.name.upper().startswith(
        ("LICENSE", "LICENCE", "COPYING", "COPYRIGHT", "NOTICE", "AUTHORS"))}
    if pkg["license_file"]:
        license_path = root / pkg["license_file"]
        if license_path.is_file():
            paths.add(license_path)
    if pkg["name"].startswith("orbis-") and pkg["source"] is None:
        paths.update(repo.glob("LICENSE-*"))
    if pair == ("number_prefix", "0.4.0") and not paths:
        paths.add(pathlib.Path(__file__).with_name("number_prefix-0.4.0.LICENCE"))
    target_dir.mkdir(parents=True, exist_ok=True)
    for p in sorted(paths):
        shutil.copyfile(p, target_dir / p.name)
    rows.append({"name":pair[0], "version":pair[1], "license":pkg["license"], "license_file":pkg["license_file"],
                 "repository":pkg["repository"], "source":pkg["source"], "notices":sorted(p.name for p in paths)})
if found != selected:
    raise SystemExit(f"Unmapped tree packages: {selected-found}")
(dest / "inventory.json").write_text(json.dumps(rows, indent=2) + "\n")
print("PACKAGE\tVERSION\tDECLARED LICENSE\tNOTICE FILES")
for row in rows:
    print(row["name"],row["version"],row["license"],",".join(row["notices"]),sep="\t")
# Exact expressions reviewed against the locked v0.6.0 Windows dependency graph.
accepted = ["0BSD OR MIT OR Apache-2.0","MIT OR Apache-2.0","Apache-2.0 WITH LLVM-exception OR Apache-2.0 OR MIT","Apache-2.0 OR MIT","Unlicense OR MIT","MIT","MIT/Apache-2.0","MIT OR Zlib OR Apache-2.0","BSD-3-Clause","(MIT OR Apache-2.0) AND Unicode-3.0","Apache-2.0 WITH LLVM-exception","BSD-2-Clause OR Apache-2.0 OR MIT"]
unreviewed = [r for r in rows if r["license"] not in accepted or not r["notices"]]
if unreviewed:
    raise SystemExit(f"Unreviewed license expression or missing notice: {unreviewed}")
print(f"Resolved {len(rows)} packages; all have reviewed license expressions and notice files. Binary/toolchain review is separate.")
