"""Staged A2 ABI-symbol and shipped dSYM audit, not ABI certification."""
import json
import pathlib
import plistlib
import re
import subprocess
import sys

ROOT = pathlib.Path(".").resolve()
MODE = sys.argv[1]
OUT = pathlib.Path("a2-abi-baseline.json")
REPORT = pathlib.Path("a2-apple-extra.json")

def run(*args):
    return subprocess.check_output(args, text=True)

def require(condition, message):
    if not condition:
        raise RuntimeError(message)

def uuids(path):
    pairs = re.findall(r"UUID:\s+([0-9A-Fa-f-]+)\s+\(([^)]+)\)", run("xcrun", "dwarfdump", "--uuid", str(path)))
    require(bool(pairs), f"missing UUIDs: {path}")
    return {arch: uid.lower() for uid, arch in pairs}

def audit():
    exports = {}
    symbols = []
    xcfs = sorted((ROOT / "Sources").glob("Aether*.xcframework"))
    require(len(xcfs) == 9, "expected nine frameworks")
    for xc in xcfs:
        with (xc / "Info.plist").open("rb") as handle:
            libraries = plistlib.load(handle)["AvailableLibraries"]
        require(len(libraries) == 7, f"expected seven slices: {xc.name}")
        for item in libraries:
            directory = xc / item["LibraryIdentifier"]
            binary = directory / item["BinaryPath"]
            key = xc.name + "/" + item["LibraryIdentifier"]
            for arch in item["SupportedArchitectures"]:
                names = run("xcrun", "nm", "-arch", arch, "-gjU", str(binary)).splitlines()
                names = sorted(set(n.strip() for n in names if n.strip()))
                require(bool(names), f"empty exports {key}/{arch}")
                exports[key + "/" + arch] = names
            if MODE == "verify" and item.get("SupportedPlatformVariant") != "simulator":
                dsym = list(directory.rglob("*.dSYM/Contents/Resources/DWARF/*"))
                dsym = [p for p in dsym if p.is_file()]
                require(len(dsym) == 1, f"expected one shipped dSYM DWARF file: {key}")
                actual, debug = uuids(binary), uuids(dsym[0])
                require(actual == debug, f"UUID mismatch {key}")
                require(set(actual) == set(item["SupportedArchitectures"]), f"UUID arch mismatch {key}")
                symbols.append({"slice": key, "uuids": actual})
    require(len(exports) == 90, "expected 90 architecture export sets")
    return exports, symbols

exports, symbols = audit()
if MODE == "capture":
    OUT.write_text(json.dumps(exports, sort_keys=True))
    print("A2_ABI_BASELINE architecture_sets=90")
elif MODE == "verify":
    before = json.loads(OUT.read_text())
    require(set(before) == set(exports), "architecture set drift")
    removed = {k: sorted(set(before[k]) - set(exports[k])) for k in before}
    added = {k: sorted(set(exports[k]) - set(before[k])) for k in before}
    report = {"architecture_sets": len(exports), "removed": {k:v for k,v in removed.items() if v},
              "added": {k:v for k,v in added.items() if v}, "dsym_slices": symbols}
    REPORT.write_text(json.dumps(report, indent=2, sort_keys=True))
    require(len(symbols) == 36, "expected 36 device/macOS dSYM slices")
    require(not any(removed.values()), "exported symbols removed; review required")
    print("A2_ABI_EXPORT_GATE=PASS architecture_sets=90")
    print("A2_DSYM_UUID_GATE=PASS slices=36")
else:
    raise RuntimeError("unknown mode")
