/*
 * Native match-finder + encoder for the newer PENTAX LZ77 stream, so a whole
 * image re-packs in seconds instead of minutes. Identical output to the pure
 * Python compress() in pcomp.py (greedy hash-chain over the 13-bit window);
 * pcomp.py compiles this on demand with cc and falls back to Python if cc is
 * absent. See pdecomp.py for the format.
 */
#include <stdint.h>
#include <stdlib.h>
#include <string.h>

#define WINMAX   0x1FFF     /* 13-bit offset window (8191) */
#define MINMATCH 3
#define MAXMATCH 0x800      /* cap a match -> bounds token and block size */
#define MAXBLOCK 0x7C00     /* cut a block near here (payload must stay < 0x8000) */
#define CHAIN    128        /* hash-chain walk depth */
#define HSIZE    (1 << 24)  /* exact 3-byte key */

/* Returns the stream length, or -1 if out_cap is too small, -2 on OOM. */
int pentax_compress(const uint8_t *mv, int n, uint8_t *out, int out_cap)
{
    int *head = (int *)malloc((size_t)HSIZE * sizeof(int));
    int *prev = (int *)malloc((size_t)(n > 0 ? n : 1) * sizeof(int));
    if (!head || !prev) { free(head); free(prev); return -2; }
    for (int i = 0; i < HSIZE; i++) head[i] = -1;

    uint8_t block[0x8200];
    int blen = 0;
    uint16_t flags = 0;
    int fcount = 0;
    uint8_t toks[16 * 12];
    int tlen = 0;
    int outp = 0;
    int rc = 0;

    #define FLUSH_GROUP() do { \
        if (fcount) { \
            block[blen++] = flags >> 8; block[blen++] = flags & 0xFF; \
            memcpy(block + blen, toks, tlen); blen += tlen; \
            flags = 0; fcount = 0; tlen = 0; \
        } \
    } while (0)

    #define END_BLOCK() do { \
        FLUSH_GROUP(); \
        block[blen++] = 0; block[blen++] = 0; \
        if (outp + 2 + blen > out_cap) { rc = -1; goto done; } \
        out[outp++] = blen >> 8; out[outp++] = blen & 0xFF; \
        memcpy(out + outp, block, blen); outp += blen; blen = 0; \
    } while (0)

    int pos = 0;
    while (pos < n) {
        int best_len = 0, best_off = 0;
        if (pos + MINMATCH <= n) {
            uint32_t key = (mv[pos] << 16) | (mv[pos + 1] << 8) | mv[pos + 2];
            int cand = head[key];
            int lo = pos - WINMAX; if (lo < 0) lo = 0;
            int hi = pos + MAXMATCH; if (hi > n) hi = n;
            int depth = 0;
            while (cand >= lo && depth < CHAIN) {
                int a = cand, b = pos;
                while (b < hi && mv[a] == mv[b]) { a++; b++; }
                int length = a - cand;
                if (length > best_len) { best_len = length; best_off = pos - cand; }
                cand = prev[cand];
                depth++;
            }
        }
        if (best_len >= MINMATCH) {
            int length = best_len, off = best_off;
            if (length < 10) {
                toks[tlen++] = (((off >> 8) & 0x1F) << 3) | (length - 3);
                toks[tlen++] = off & 0xFF;
            } else {
                toks[tlen++] = (((off >> 8) & 0x1F) << 3) | 7;
                toks[tlen++] = off & 0xFF;
                int rem = length - 10;
                for (;;) {
                    int bb = rem < 0xFF ? rem : 0xFF;
                    toks[tlen++] = bb; rem -= bb;
                    if (bb != 0xFF) break;
                }
            }
            flags |= 0x8000 >> fcount;
            fcount++;
            int end = pos + best_len;
            while (pos < end) {
                if (pos + 2 < n) {
                    uint32_t k = (mv[pos] << 16) | (mv[pos + 1] << 8) | mv[pos + 2];
                    prev[pos] = head[k]; head[k] = pos;
                }
                pos++;
            }
        } else {
            toks[tlen++] = mv[pos];
            fcount++;
            if (pos + 2 < n) {
                uint32_t k = (mv[pos] << 16) | (mv[pos + 1] << 8) | mv[pos + 2];
                prev[pos] = head[k]; head[k] = pos;
            }
            pos++;
        }
        if (fcount == 16) {
            FLUSH_GROUP();
            if (blen >= MAXBLOCK) END_BLOCK();
        }
    }
    END_BLOCK();
    if (outp + 2 > out_cap) { rc = -1; goto done; }
    out[outp++] = 0; out[outp++] = 0;   /* end-of-stream marker */
    rc = outp;
done:
    free(head); free(prev);
    return rc;
}
