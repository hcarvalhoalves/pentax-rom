"""NO-OP REPACK: change nothing, only package again (any PRIME IV body).

The module both k1/noop_repack.py and kp/noop_repack.py import (the patch
names each body offers).

    ./patch.py kp_v131.zip noop_repack      # -> kp_v131_noop_repack.zip

The output is the factory image recompressed with pcomp, reassembled and
checksummed exactly as a real patch would be, with no edit. Flash it first on
a real body: it tests only our packaging (the camera's update checks, our
LZ77 stream through the boot loader's decompressor) with the stock code, so a
failure there cannot be a patch's fault. See README.md, "Flashing a real body",
and PATCHING.md at the repository root.
"""

NAME = "noop-repack"
MODEL = b"PENTAX "
DESCRIPTION = "no edit: recompress, reassemble and checksum the factory firmware"

EDITS = {}
