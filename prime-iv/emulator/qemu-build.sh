#!/bin/sh
# Build the fork's qemu-system-arm and the k1hle plugin, recompiling only what
# changed, and print the QEMU_DIR to hand to launch.sh.
#   qemu-build.sh FORK_DIR [BUILD_DIR]     (BUILD_DIR default: FORK_DIR/build)
# Configures only when BUILD_DIR has no build.ninja; after that ninja (and
# meson, when a meson.build changes) rebuilds incrementally. Keep one clone and
# build dir per lane and reuse them (git fetch/rebase/checkout rewrite only the
# files that change); a fresh clone recompiles everything, but through ccache
# (when installed), which then serves the objects from other clones.
# The configure options live here only: ccache hits need identical options.
set -e
[ -f "$1/configure" ] || { echo "usage: $0 FORK_DIR [BUILD_DIR]" >&2; exit 2; }
F=$(cd "$1" && pwd -P)
B=${2:-$F/build}
mkdir -p "$B" && B=$(cd "$B" && pwd -P)
case $(uname) in Darwin) SO=dylib ;; *) SO=so ;; esac
WRAP=
if command -v ccache >/dev/null 2>&1; then
    WRAP="ccache "
    # Paths under the clone's parent are hashed relative to the build dir, so
    # clones in different directories share hits (same layout: FORK/build).
    export CCACHE_BASEDIR="${CCACHE_BASEDIR:-$(dirname "$F")}"
    # ponytail: -g objects from another clone keep its DW_AT_comp_dir; lldb
    # source lookup may point there. Add -fdebug-prefix-map if that matters.
    export CCACHE_NOHASHDIR=1
    # decodetree's output order follows Python's string hash; a fixed seed
    # gives every clone the same decode-*.c.inc, so translate*.c hit too.
    export PYTHONHASHSEED=0
fi
if [ ! -f "$B/build.ninja" ]; then
    echo "qemu-build: configuring $B (compiler: ${WRAP}cc)" >&2
    (cd "$B" && "$F/configure" --cc="${WRAP}cc" --cxx="${WRAP}c++" --objcc="${WRAP}clang" \
        --target-list=arm-softmmu --disable-werror --disable-docs \
        --disable-gtk --disable-sdl --disable-tools --disable-guest-agent \
        --disable-spice --disable-opengl --disable-curl --disable-libusb \
        --disable-slirp >configure.log 2>&1) \
        || { tail -20 "$B/configure.log" >&2; rm -f "$B/build.ninja"; exit 1; }
fi
ninja -C "$B" qemu-system-arm contrib/plugins/libk1hle.$SO >"$B/ninja.log" 2>&1 \
    || { tail -30 "$B/ninja.log" >&2; exit 1; }
echo "qemu-build: $(grep -c '^\[' "$B/ninja.log") ninja steps, log $B/ninja.log" >&2
echo "QEMU_DIR=$B"
