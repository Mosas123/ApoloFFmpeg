#!/usr/bin/env python3
"""Compare exported symbols, architectures and minimum OS of two A2 builds."""
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

def run(cmd, **kw):
    return subprocess.run(cmd, check=True, text=True, capture_output=True, **kw).stdout

def archive(sha, dest):
    dest = Path(dest)
    dest.mkdir(parents=True, exist_ok=True)
    data = subprocess.run(
        ["git", "archive", "--format=tar", sha, "Sources"],
        check=True, stdout=subprocess.PIPE
    ).stdout
    subprocess.run(["tar", "-x", "-C", str(dest)], input=data, check=True)

def binaries(root):
    result = {}
    for path in Path(root, "Sources").rglob("*"):
        if not path.is_file() or not os.access(path, os.X_OK):
            continue
        parts = path.parts
        if ".framework" not in "/".join(parts):
            continue
        if any(part in {"Headers", "Modules", "dSYMs"} for part in parts):
            continue
        if path.name in {"Info.plist", "module.modulemap"}:
            continue
        result[str(path.relative_to(root))] = path
    return result

def archs(path):
    return run(["lipo", "-archs", str(path)]).split()

def thin(path, arch, dest):
    run(["lipo", str(path), "-thin", arch, "-output", str(dest)])
    return dest

def exports(path):
    output = run(["nm", "-gU", str(path)])
    result = set()
    for line in output.splitlines():
        fields = line.split()
        if fields:
            result.add(fields[-1])
    return sorted(result)

def minos(path):
    output = run(["otool", "-l", str(path)])
    for line in output.splitlines():
        if "minos " in line:
            return line.split("minos", 1)[1].strip()
    return ""

def main(base, candidate):
    with tempfile.TemporaryDirectory() as tmp:
        base_root = Path(tmp, "base")
        cand_root = Path(tmp, "candidate")
        archive(base, base_root)
        archive(candidate, cand_root)
        base_bins = binaries(base_root)
        cand_bins = binaries(cand_root)
        report = {
            "base": base, "candidate": candidate,
            "path_changes": [], "export_changes": [], "minos": [],
            "hash_changes": 0, "platform_errors": []
        }
        added = sorted(set(cand_bins) - set(base_bins))
        removed = sorted(set(base_bins) - set(cand_bins))
        report["path_changes"] = {"added": added, "removed": removed}
        for rel in sorted(set(base_bins) & set(cand_bins)):
            b_path = base_bins[rel]
            c_path = cand_bins[rel]
            b_archs = archs(b_path)
            c_archs = archs(c_path)
            if b_archs != c_archs:
                report["platform_errors"].append(
                    {"path": rel, "base_archs": b_archs, "candidate_archs": c_archs}
                )
                continue
            for arch in b_archs:
                with tempfile.TemporaryDirectory() as thin_dir:
                    b_thin = thin(b_path, arch, Path(thin_dir, "base"))
                    c_thin = thin(c_path, arch, Path(thin_dir, "candidate"))
                    b_exp = exports(b_thin)
                    c_exp = exports(c_thin)
                    if b_exp != c_exp:
                        report["export_changes"].append({
                            "path": rel, "arch": arch,
                            "only_base": sorted(set(b_exp) - set(c_exp)),
                            "only_candidate": sorted(set(c_exp) - set(b_exp))
                        })
                    b_min = minos(b_thin)
                    c_min = minos(c_thin)
                    if b_min != c_min:
                        report["minos"].append(
                            {"path": rel, "arch": arch, "base": b_min, "candidate": c_min}
                        )
                    if run(["shasum", "-a", "256", str(b_thin)]).split()[0] != \
                       run(["shasum", "-a", "256", str(c_thin)]).split()[0]:
                        report["hash_changes"] += 1
        out = Path("a2-abi-report.json")
        out.write_text(json.dumps(report, indent=2) + "\n")
        print(out.read_text())
        failures = bool(report["path_changes"]["added"] or report["path_changes"]["removed"]
                        or report["export_changes"] or report["platform_errors"])
        return 1 if failures else 0

if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1], sys.argv[2]))
