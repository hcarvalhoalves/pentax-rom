#!/bin/sh
# Check the board's H.264 encoder (hw/arm/pentax/codec.c) against macOS's
# decoder, without running the emulator:
#     sh prime-iv/emulator/h264check.sh [qemu/hw/arm/pentax/codec.c]
# Compiles pentax_h264_frame on its own, encodes a synthetic 1920x1088 frame
# (noise, edges, gradients), decodes it with VideoToolbox and requires the
# decode to equal the encoder's reconstruction (deblocking is off). Also
# requires the board's own decoder (pentax_h264_dec_frame, movie playback)
# to give that same picture.
set -e
C=$(cd "$(dirname "${1:-qemu/hw/arm/pentax/codec.c}")" && pwd)/$(basename "${1:-codec.c}")
D=$(mktemp -d); trap 'rm -rf "$D"' EXIT; cd "$D"
awk '/^typedef struct \{/{f=1} /^\/\* One-entry decode FIFO/{f=0} f' "$C" |
  sed 's/    g_free(r);/    keep = r;/' > frame.inc
cat > t.c <<'C_EOF'
#include <stdio.h>
#include <stdlib.h>
#include <stdint.h>
#include <stdbool.h>
#include <string.h>
#include <math.h>
#define MIN(a,b) ((a)<(b)?(a):(b))
#define MAX(a,b) ((a)>(b)?(a):(b))
#define g_malloc malloc
#define g_malloc0(n) calloc(1,n)
#define g_free free
static void freep(void *p){free(*(void**)p);}
#define g_autofree __attribute__((cleanup(freep)))
static uint8_t *keep;
#define H264_QP 24
static int clz32(uint32_t v){return v?__builtin_clz(v):32;}
static void stl_be_p(void *p,uint32_t v){uint8_t*b=p;b[0]=v>>24;b[1]=v>>16;b[2]=v>>8;b[3]=v;}
static uint32_t pentax_h264_idr;
#include "frame.inc"
int main(int c,char**v){int w=atoi(v[4]),h=atoi(v[5]);size_t fs=w*h*3/2;
 uint8_t*in=malloc(fs);FILE*f=fopen(v[1],"rb");fread(in,1,fs,f);fclose(f);
 uint8_t*o=malloc(w*h/256*240+4096);uint32_t sz[4];size_t n=pentax_h264_frame(in,w,h,o,sz);
 f=fopen(v[2],"wb");fwrite(o,1,n,f);fclose(f);
 f=fopen(v[3],"wb");fwrite(keep,1,fs,f);fclose(f);
 uint8_t*d=calloc(1,fs);if(!pentax_h264_dec_frame(o,n,d,w,h)||memcmp(d,keep,fs)){fprintf(stderr,"board decoder FAIL\n");return 1;}
 fprintf(stderr,"board decoder: the reconstruction\n");
 fprintf(stderr,"%zu bytes\n",n);return 0;}
C_EOF
cat > dec.swift <<'SWIFT_EOF'
import Foundation
import VideoToolbox
import CoreMedia
let a = CommandLine.arguments
let d = [UInt8](try! Data(contentsOf: URL(fileURLWithPath: a[1])))
var nals: [[UInt8]] = []; var i = 0; var starts: [Int] = []
while i + 4 <= d.count { if d[i] == 0 && d[i+1] == 0 && d[i+2] == 0 && d[i+3] == 1 { starts.append(i + 4); i += 4 } else { i += 1 } }
for (k, s) in starts.enumerated() { let e = k + 1 < starts.count ? starts[k+1] - 4 : d.count; nals.append(Array(d[s..<e])) }
let sps = nals[1], pps = nals[2], slice = nals[3]
var fd: CMFormatDescription?
sps.withUnsafeBufferPointer { s in pps.withUnsafeBufferPointer { p in
  let ptrs = [s.baseAddress!, p.baseAddress!]; let sizes = [sps.count, pps.count]
  let st = CMVideoFormatDescriptionCreateFromH264ParameterSets(allocator: nil, parameterSetCount: 2, parameterSetPointers: ptrs, parameterSetSizes: sizes, nalUnitHeaderLength: 4, formatDescriptionOut: &fd)
  if st != 0 { print("fd err \(st)"); exit(1) } } }
let attrs = [kCVPixelBufferPixelFormatTypeKey as String: kCVPixelFormatType_420YpCbCr8BiPlanarVideoRange] as CFDictionary
var sess: VTDecompressionSession?
var st = VTDecompressionSessionCreate(allocator: nil, formatDescription: fd!, decoderSpecification: nil, imageBufferAttributes: attrs, outputCallback: nil, decompressionSessionOut: &sess)
if st != 0 { print("sess err \(st)"); exit(1) }
var buf = [UInt8](repeating: 0, count: 4) + slice
let L = UInt32(slice.count).bigEndian; withUnsafeBytes(of: L) { for j in 0..<4 { buf[j] = $0[j] } }
var bb: CMBlockBuffer?
let mem = UnsafeMutableRawPointer.allocate(byteCount: buf.count, alignment: 16); buf.withUnsafeBytes { mem.copyMemory(from: $0.baseAddress!, byteCount: buf.count) }
CMBlockBufferCreateWithMemoryBlock(allocator: nil, memoryBlock: mem, blockLength: buf.count, blockAllocator: kCFAllocatorNull, customBlockSource: nil, offsetToData: 0, dataLength: buf.count, flags: 0, blockBufferOut: &bb)
var sb: CMSampleBuffer?; var sizes = [buf.count]
CMSampleBufferCreateReady(allocator: nil, dataBuffer: bb, formatDescription: fd, sampleCount: 1, sampleTimingEntryCount: 0, sampleTimingArray: nil, sampleSizeEntryCount: 1, sampleSizeArray: &sizes, sampleBufferOut: &sb)
var ok = false
st = VTDecompressionSessionDecodeFrame(sess!, sampleBuffer: sb!, flags: [], infoFlagsOut: nil) { status, _, img, _, _ in
  if status != 0 || img == nil { print("decode err \(status)"); return }
  let pb = img!; CVPixelBufferLockBaseAddress(pb, .readOnly)
  let w = CVPixelBufferGetWidth(pb), h = CVPixelBufferGetHeight(pb)
  var out = Data()
  for pl in 0..<2 { let base = CVPixelBufferGetBaseAddressOfPlane(pb, pl)!.assumingMemoryBound(to: UInt8.self); let bpr = CVPixelBufferGetBytesPerRowOfPlane(pb, pl)
    for y in 0..<(pl == 0 ? h : h / 2) { out.append(base + y * bpr, count: w) } }
  try! out.write(to: URL(fileURLWithPath: a[2])); print("decoded \(w)x\(h)"); ok = true }
if st != 0 { print("decodeframe err \(st)") }
VTDecompressionSessionWaitForAsynchronousFrames(sess!)
exit(ok ? 0 : 1)
SWIFT_EOF
cat > cmp.py <<'PY_EOF'
import numpy as n, sys
w=1920
a=n.fromfile(sys.argv[1],n.uint8); b=n.fromfile(sys.argv[2],n.uint8); src=n.fromfile(sys.argv[3],n.uint8)
ry=a[:w*1088].reshape(1088,w)[:1080]; rc=a[w*1088:].reshape(544,w)[:540]
dy=b[:w*1080].reshape(1080,w); dc=b[w*1080:].reshape(540,w)
sy=src[:w*1088].reshape(1088,w)[:1080].astype(int)
print('luma mismatches',(ry!=dy).sum(),'chroma mismatches',(rc!=dc).sum())
blk=sy.reshape(270,4,480,4).mean((1,3)); rb=ry.astype(int).reshape(270,4,480,4).mean((1,3))
print('mean |4x4 mean err|',abs(blk-rb).mean(), 'max', abs(blk-rb).max())
assert (ry==dy).all() and (rc==dc).all()
print('PASS')
PY_EOF
python3 - <<'PY_EOF'
import numpy as n
w, h = 1920, 1088
r = n.random.default_rng(1)
xx, yy = n.meshgrid(n.arange(w), n.arange(h))
y = 128 + 100 * n.sin(xx / 37.0) * n.cos(yy / 23.0)
y[:400, :600] = r.integers(0, 256, (400, 600))   # noise: big levels
y[600:, 1200:] = (xx[600:, 1200:] // 8 % 2) * 255  # hard edges
y[400:600] = xx[400:600] * 255 / w                # smooth: zeros and runs
c = 128 + 60 * n.sin(xx[:h // 2] / 50.0)
c[:200, :300] = r.integers(0, 256, (200, 300))
open('in.yuv', 'wb').write(n.clip(y, 0, 255).astype(n.uint8).tobytes() +
                           n.clip(c, 0, 255).astype(n.uint8).tobytes())
PY_EOF
cc -O2 -w -o t t.c
swiftc -O -o dec dec.swift
./t in.yuv out.264 rec.yuv 1920 1088
./dec out.264 dec.yuv
python3 cmp.py rec.yuv dec.yuv in.yuv
