"""NO-OP REPACK: change nothing, only package again (any PRIME IV body).

The module both k1/noop_repack.py and kp/noop_repack.py import (the patch
names each body offers).

    ./patch.py kp_v131.zip noop_repack      # -> kp_v131_noop_repack.zip

The output runs the whole apply.py pipeline with no edit. apply.py copies
every factory stream block a patch does not reach, so the update file is the
factory's byte for byte (same sha256): it checks the pipeline itself, and on
a real body it is a stock reflash. See README.md, "Flashing a real body", and
PATCHING.md at the repository root.
"""

NAME = "noop-repack"
MODEL = b"PENTAX "
DESCRIPTION = "no edit: the pipeline's output is the factory update file itself"

EDITS = {}
