/* Benign linked EXIF and TIFF metadata regression; no malformed fixtures. */
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "libavcodec/exif.h"
#include "libavcodec/tiff_common.h"
#include "libavutil/intreadwrite.h"

#define CHECK(x) do { if (!(x)) { fprintf(stderr, "check failed line %d: %s\n", __LINE__, #x); exit(1); } } while (0)

static void exif_case(const char *path) {
    uint8_t bytes[4096];
    FILE *f = fopen(path, "rb");
    CHECK(f);
    size_t n = fread(bytes, 1, sizeof(bytes), f);
    CHECK(n > 0 && n < sizeof(bytes) && feof(f) && !ferror(f));
    fclose(f);
    for (int i = 0; i < 20; i++) {
        AVExifMetadata ifd = {0};
        AVExifEntry *e = NULL;
        AVDictionary *dict = NULL;
        CHECK(av_exif_parse_buffer(NULL, bytes, n, &ifd, AV_EXIF_TIFF_HEADER) >= 0);
        CHECK(av_exif_get_entry(NULL, &ifd, 0x112, 0, &e) > 0);
        CHECK(e && e->type == AV_TIFF_SHORT && e->count == 1 && e->value.uint[0] == 1);
        CHECK(av_exif_ifd_to_dict(NULL, &ifd, &dict) >= 0);
        const AVDictionaryEntry *make = av_dict_get(dict, "Make", NULL, 0);
        CHECK(make && !strcmp(make->value, "Apolo"));
        if (i == 0) {
            const AVDictionaryEntry *item = NULL;
            while ((item = av_dict_iterate(dict, item)))
                printf("EXIF %s=%s\n", item->key, item->value);
        }
        av_dict_free(&dict);
        CHECK(av_exif_remove_entry(NULL, &ifd, 0x112, 0) > 0);
        e = NULL;
        CHECK(av_exif_get_entry(NULL, &ifd, 0x112, 0, &e) == 0);
        uint64_t orientation = 1;
        CHECK(av_exif_set_entry(NULL, &ifd, 0x112, AV_TIFF_SHORT, 1, NULL, 0, &orientation) >= 0);
        e = NULL;
        CHECK(av_exif_get_entry(NULL, &ifd, 0x112, 0, &e) > 0);
        CHECK(e && e->value.uint[0] == 1);
        av_exif_free(&ifd);
    }
    puts("EXIF cycles=20 PASS");
}

static void tiff_case(void) {
    uint8_t bytes[16];
    GetByteContext gb;
    AVDictionary *dict = NULL;
    AV_WL64(bytes, UINT64_C(0x3ff4000000000000)); /* 1.25 */
    AV_WL64(bytes + 8, UINT64_C(0x4004000000000000)); /* 2.5 */
    bytestream2_init(&gb, bytes, sizeof(bytes));
    CHECK(ff_tadd_doubles_metadata(2, "doubles", ",", &gb, 1, &dict) >= 0);
    AV_WL16(bytes, 12);
    AV_WL16(bytes + 2, 34);
    bytestream2_init(&gb, bytes, 4);
    CHECK(ff_tadd_shorts_metadata(2, "shorts", ",", &gb, 1, 0, &dict) >= 0);
    const AVDictionaryEntry *d = av_dict_get(dict, "doubles", NULL, 0);
    const AVDictionaryEntry *s = av_dict_get(dict, "shorts", NULL, 0);
    CHECK(d && s && strstr(d->value, "1.25") && strstr(d->value, "2.5"));
    CHECK(strstr(s->value, "12") && strstr(s->value, "34"));
    printf("TIFF doubles=%s shorts=%s\n", d->value, s->value);
    av_dict_free(&dict);
    puts("TIFF benign helpers PASS");
}

int main(int argc, char **argv) {
    CHECK(argc == 3);
    exif_case(argv[1]);
    exif_case(argv[2]);
    tiff_case();
    return 0;
}
