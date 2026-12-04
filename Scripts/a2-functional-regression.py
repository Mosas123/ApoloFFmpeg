"""Generate once, then compare identical benign inputs on two linked builds."""
import hashlib
import pathlib
import struct
import subprocess
import sys

ROOT = pathlib.Path(sys.argv[2]).resolve()
ROOT.mkdir(parents=True, exist_ok=True)
def run(*args):
    subprocess.run([str(a) for a in args], check=True, timeout=90)
def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()
def require(ok, message):
    if not ok:
        raise RuntimeError(message)

def generate():
    # Host encoders only author inputs; candidate and baseline receive same bytes.
    run("ffmpeg", "-version")
    for name, rate, channels in [("mono48", 48000, 1), ("stereo44", 44100, 2)]:
        run("ffmpeg", "-hide_banner", "-loglevel", "error", "-y", "-f", "lavfi",
            "-i", f"sine=frequency=440:sample_rate={rate}:duration=2",
            "-ac", channels, "-c:a", "libvorbis", "-q:a", "4", ROOT / f"{name}.ogg")
    for name, size in [("small", "128x96"), ("medium", "256x144")]:
        run("ffmpeg", "-hide_banner", "-loglevel", "error", "-y", "-f", "lavfi",
            "-i", f"testsrc2=size={size}:rate=8:duration=2", "-c:v", "libvpx-vp9",
            "-threads", "2", "-pix_fmt", "yuv420p", ROOT / f"{name}.webm")
    # Ordinary TIFF-header EXIF: Make string, orientation, XResolution.
    for order, mark, name in [("<", b"II", "le"), (">", b"MM", "be")]:
        def pack(fmt, *args):
            return struct.pack(order + fmt, *args)
        offset = 8 + 2 + 3 * 12 + 4
        data = mark + pack("HI", 42, 8) + pack("H", 3)
        data += pack("HHII", 0x10f, 2, 6, offset)
        data += pack("HHI", 0x112, 3, 1) + pack("H", 1) + b"\0\0"
        data += pack("HHII", 0x11a, 5, 1, offset + 6)
        data += pack("I", 0) + b"Apolo\0" + pack("II", 72, 1)
        (ROOT / f"exif-{name}.bin").write_bytes(data)
    files = sorted(p for p in ROOT.iterdir() if p.suffix in {".ogg", ".webm", ".bin"})
    require(len(files) == 6, "fixture count")
    manifest = "".join(f"{sha(p)}  {p.name}\n" for p in files)
    (ROOT / "inputs.sha256").write_text(manifest)
    print("A2_INPUTS\n" + manifest, flush=True)

def compare():
    baseline, candidate = map(lambda x: pathlib.Path(x).resolve(), sys.argv[3:5])
    for line in (ROOT / "inputs.sha256").read_text().splitlines():
        expected, name = line.split("  ", 1)
        require(sha(ROOT / name) == expected, "fixture drift " + name)
    for name in ["mono48", "stereo44", "small", "medium"]:
        audio = name in {"mono48", "stereo44"}
        fixture = ROOT / (name + (".ogg" if audio else ".webm"))
        for threads in (1, 2):
            outputs = []
            for mode, tree in [("base", baseline), ("a2", candidate)]:
                path = ROOT / f"{name}-{threads}-{mode}.framehash"
                run(tree / "ffmpeg", "-nostdin", "-hide_banner", "-loglevel", "error",
                    "-xerror", "-y", "-threads", threads, "-i", fixture,
                    "-map", "0:a:0" if audio else "0:v:0",
                    "-c:a" if audio else "-c:v", "pcm_s16le" if audio else "rawvideo",
                    "-threads", "1", "-f", "framehash", "-hash", "sha256", path)
                rows = [r for r in path.read_text().splitlines() if r and not r.startswith("#")]
                require(len(rows) > 0 if audio else len(rows) == 16, "unexpected frame count")
                outputs.append(path.read_bytes())
            require(outputs[0] == outputs[1], f"framehash mismatch {name}/{threads}")
            rows = [r for r in outputs[0].decode().splitlines() if r and not r.startswith("#")]
            duration = sum(int(row.split(",")[3]) for row in rows)
            require(duration > 0, "empty duration")
            print(f"A2_FUNCTIONAL case={name} threads={threads} frames={len(rows)} ticks={duration} sha256={hashlib.sha256(outputs[0]).hexdigest()} exact=1", flush=True)
    reports = []
    for tree in (baseline, candidate):
        reports.append(subprocess.check_output([str(tree / "a2-metadata"),
            str(ROOT / "exif-le.bin"), str(ROOT / "exif-be.bin")], timeout=60))
    require(reports[0] == reports[1], "metadata output mismatch")
    print(reports[0].decode(), end="")
    print("A2_METADATA exact=1 exif_cases=2 cycles_per_case=20 tiff_helpers=2")
    print("A2_FUNCTIONAL_PASS=8; APPLE_REBUILD_READY=0")

if sys.argv[1] == "generate":
    generate()
elif sys.argv[1] == "compare":
    compare()
else:
    raise RuntimeError("unknown mode")
