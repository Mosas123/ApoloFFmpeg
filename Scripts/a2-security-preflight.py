"""A2 source-only compatibility preflight; never publishes binaries.

Run against a disposable checkout of exact FFmpeg n8.1.3. VP9 is the
unmodified upstream diff; Vorbis is a version-specific semantic backport.
EXIF uses the exact maintenance-release file, including its prerequisite
entry budget, chain guard and cleanup changes. No other source is upgraded.
"""
import hashlib
import pathlib
import subprocess
import sys

ROOT = pathlib.Path(sys.argv[1]).resolve()
PIN = "1041abdc962f4cc4f394aa8de9dc5236c0c3b9e7"
EXIF_PIN = "b591b1fc0f69af869a2462963b96ef8aeeb456b6"
EXIF_BLOB = "8e6be4b24b1b8e31826ed016aa0655a42e4ef7e4"
EXIF_PATH = "libavcodec/exif.c"
EXIF_HEADERS = {
    "libavcodec/exif.h": "1824a38d1cbd1092356191cf18b6828471594a3f",
    "libavcodec/exif_internal.h": "c0d2b3ef62c175a7ecd3a23e05fe522cff5dfb86",
    "libavcodec/tiff_common.h": "67f23bd4fac1186363f4f5196e030f3c2b1c1444",
    "libavcodec/bytestream.h": "9c13a2791b1dab7d244927074c7d54a071535133",
}
BLOBS = {
    "libavcodec/vorbis_parser.c": "88b81fcb53cd2e2a4d39199dc1debb37556c0ae1",
    "libavcodec/exif.c": "e422b28b8dc2c20a388769b0eda599d2100842fa",
    "libavcodec/vp9.c": "f8289bbaba990c9669af7f2439f484d38d460df0",
}
VP9_PATCH = "diff --git a/libavcodec/vp9.c b/libavcodec/vp9.c\n--- a/libavcodec/vp9.c\n+++ b/libavcodec/vp9.c\n@@ -1702,13 +1702,13 @@ static int vp9_decode_frame(AVCodecContext *avctx, AVFrame *frame,\n         const FFHWAccel *hwaccel = ffhwaccel(avctx->hwaccel);\n         ret = hwaccel->start_frame(avctx, pkt->buf, pkt->data, pkt->size);\n         if (ret < 0)\n-            return ret;\n+            goto fail;\n         ret = hwaccel->decode_slice(avctx, pkt->data, pkt->size);\n         if (ret < 0)\n-            return ret;\n+            goto fail;\n         ret = hwaccel->end_frame(avctx);\n         if (ret < 0)\n-            return ret;\n+            goto fail;\n \n         for (i = 0; i < 8; i++) {\n             vp9_frame_replace(&s->s.ref_frames[i],\n@@ -1736,7 +1736,7 @@ static int vp9_decode_frame(AVCodecContext *avctx, AVFrame *frame,\n     if ((ret = update_block_buffers(avctx)) < 0) {\n         av_log(avctx, AV_LOG_ERROR,\n                \"Failed to allocate block buffers\\n\");\n-        return ret;\n+        goto fail;\n     }\n     if (s->s.h.refreshctx && s->s.h.parallelmode) {\n         int j, k, l, m;\n@@ -1794,13 +1794,17 @@ static int vp9_decode_frame(AVCodecContext *avctx, AVFrame *frame,\n                         data += 4;\n                         size -= 4;\n                     }\n-                    if (tile_size > size)\n-                        return AVERROR_INVALIDDATA;\n+                    if (tile_size > size) {\n+                        ret = AVERROR_INVALIDDATA;\n+                        goto fail;\n+                    }\n                     ret = ff_vpx_init_range_decoder(&s->td[tile_col].c_b[tile_row], data, tile_size);\n                     if (ret < 0)\n-                        return ret;\n-                    if (vpx_rac_get_prob_branchy(&s->td[tile_col].c_b[tile_row], 128)) // marker bit\n-                        return AVERROR_INVALIDDATA;\n+                        goto fail;\n+                    if (vpx_rac_get_prob_branchy(&s->td[tile_col].c_b[tile_row], 128)) { // marker bit\n+                        ret = AVERROR_INVALIDDATA;\n+                        goto fail;\n+                    }\n                     data += tile_size;\n                     size -= tile_size;\n                 }\n"

def git(*args, input=None):
    return subprocess.check_output(["git", "-C", str(ROOT), *args], input=input).decode().strip()

def replace_once(text, old, new):
    if text.count(old) != 1:
        raise RuntimeError("Vorbis context changed; refuse to apply")
    return text.replace(old, new, 1)

if git("rev-parse", "HEAD") != PIN or git("status", "--porcelain"):
    raise RuntimeError("Require clean disposable pinned FFmpeg checkout")
for path, expected in BLOBS.items():
    if git("hash-object", path) != expected:
        raise RuntimeError("Unexpected upstream blob: " + path)

# Require exact maintenance source and unchanged interfaces, not a moving tag.
if git("rev-parse", EXIF_PIN + ":" + EXIF_PATH) != EXIF_BLOB:
    raise RuntimeError("Unexpected stable EXIF blob")
for path, expected in EXIF_HEADERS.items():
    if git("hash-object", path) != expected or git("rev-parse", EXIF_PIN + ":" + path) != expected:
        raise RuntimeError("EXIF interface differs: " + path)
# tiff_common.c differs in metadata formatting helpers; intentionally keep
# it unchanged for this scoped experiment. Compile/link/runtime follow-up.
if git("hash-object", "libavcodec/tiff_common.c") != "265f843031b6a6eb4fe5d27a8bf8a8953ec9316f":
    raise RuntimeError("Unexpected TIFF implementation")
exif_bytes = subprocess.check_output(["git", "-C", str(ROOT), "cat-file", "blob", EXIF_BLOB])

# n8.1.3 owns a separately allocated parse context. Upstream's newer
# extradata_parsed guard is inside that allocation and cannot survive an
# unsuccessful init here. Store the one-shot attempt on the parser owner.
p = ROOT / "libavcodec/vorbis_parser.c"
original = p.read_text()
changed = replace_once(original,
    "typedef struct VorbisParseContext {\n    AVVorbisParseContext *vp;\n}",
    "typedef struct VorbisParseContext {\n    AVVorbisParseContext *vp;\n    int extradata_attempted;\n}")
changed = replace_once(changed,
    "    if (!s->vp && avctx->extradata && avctx->extradata_size) {\n        s->vp = av_vorbis_parse_init",
    "    if (!s->extradata_attempted && avctx->extradata && avctx->extradata_size) {\n        s->extradata_attempted = 1;\n        s->vp = av_vorbis_parse_init")
git("apply", "--check", "-", input=VP9_PATCH.encode())
p.write_text(changed)
git("apply", "-", input=VP9_PATCH.encode())
(ROOT / EXIF_PATH).write_bytes(exif_bytes)
if git("hash-object", EXIF_PATH) != EXIF_BLOB:
    raise RuntimeError("EXIF copied blob mismatch")
git("diff", "--check")
expected = {"libavcodec/vorbis_parser.c", "libavcodec/vp9.c", EXIF_PATH}
if set(git("diff", "--name-only").splitlines()) != expected:
    raise RuntimeError("Unexpected changed files")
for path in sorted(expected):
    data = (ROOT / path).read_bytes()
    print(f"A2_SOURCE path={path} blob={git('hash-object', path)} sha256={hashlib.sha256(data).hexdigest()}")
print("A2_EXIF status=STABLE_SOURCE_STAGED provenance=" + EXIF_PIN + " blob=" + EXIF_BLOB)
print("A2_READY_FOR_APPLE_REBUILD=0")
