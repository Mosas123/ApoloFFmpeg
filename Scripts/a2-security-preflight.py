"""A2 source-only compatibility preflight; never publishes binaries.

Run against a disposable checkout of exact FFmpeg n8.1.3. VP9 is the
unmodified upstream diff; Vorbis is a version-specific semantic backport.
EXIF is deliberately blocked until prerequisite differences are resolved.
"""
import hashlib
import pathlib
import subprocess
import sys

ROOT = pathlib.Path(sys.argv[1]).resolve()
PIN = "1041abdc962f4cc4f394aa8de9dc5236c0c3b9e7"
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
git("diff", "--check")
expected = {"libavcodec/vorbis_parser.c", "libavcodec/vp9.c"}
if set(git("diff", "--name-only").splitlines()) != expected:
    raise RuntimeError("Unexpected changed files")
for path in sorted(expected):
    data = (ROOT / path).read_bytes()
    print(f"A2_SOURCE path={path} blob={git('hash-object', path)} sha256={hashlib.sha256(data).hexdigest()}")
print("A2_EXIF status=BLOCKED prerequisites=IFD-entry-budget-and-call-site-drift")
print("A2_READY_FOR_APPLE_REBUILD=0")
