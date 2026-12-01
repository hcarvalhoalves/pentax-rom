#!/usr/bin/env python3
"""Search a Ghidra C export (e.g. the K-1 II image-B decompile) with ripgrep.

  decomp.py fn NAME...         whole body of each function (FUN_x, 0xADDR or a hex address)
  decomp.py callers NAME       lines that use NAME, outside its own body
  decomp.py refs ADDR          DAT_/PTR_/s_/FUN_/LAB_ labels ending in ADDR, and the 0xADDR constant
  decomp.py str TEXT [RGOPT]   fixed-string, case-insensitive
  decomp.py search [RGOPT] RE  ripgrep regex (Rust syntax: | not \\|, ( not \\()
  decomp.py at LINE...         function that holds each line
  decomp.py selftest

Hits print as LINE:FUNCTION: text.  The file is $PENTAX_DECOMP, or
.wip/k1ii_all.c at the repo root.  Each command is one or two rg passes
(0.05-0.2 s warm on the 39 MB export, Python start included), so ask for
several names at once instead of looping.  fn prints in file order.
"""
import bisect
import os
import re
import subprocess
import sys

RG = os.environ.get("RG", "/opt/local/bin/rg")  # full path: the shell may wrap rg
HDR = r"^[A-Za-z_][^;]*\)$"  # Ghidra puts each definition's header alone on a line
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
FILE = os.environ.get("PENTAX_DECOMP", os.path.join(ROOT, ".wip", "k1ii_all.c"))


def rg(*args):
    r = subprocess.run([RG, "-n", "--no-heading", "-a", *args, FILE],
                       capture_output=True, text=True, errors="replace")
    if r.returncode > 1:
        sys.exit(r.stderr.strip())
    for line in r.stdout.splitlines():
        n, _, text = line.partition(":")
        yield int(n), text


def headers():
    lines, names = [], []
    for n, text in rg(HDR):
        m = re.search(r"([\w:~]+)\s*\(", text)
        lines.append(n)
        names.append(m.group(1) if m else text)
    return lines, names, set(lines)


def owner(hdr, n):
    i = bisect.bisect_right(hdr[0], n) - 1
    return hdr[1][i] if i >= 0 else "-"


def annotated(*args, skip=None):
    hdr = headers()
    for n, text in rg(*args):
        f = owner(hdr, n)
        if text[:1] not in ("", " ", "{", "}") and n not in hdr[2]:
            f = "-"  # a global declared between two functions
        if f != skip:
            print(f"{n}:{f}: {text}")


def fname(a):
    m = re.fullmatch(r"(?i)(?:0x|fun_)?([0-9a-f]{8})", a)
    return "FUN_" + m.group(1).lower() if m else a


def fn(names):
    pats = sum([["-e", rf"^[A-Za-z_][^;]*\b{re.escape(fname(x))}\(.*\)$"] for x in names], [])
    hits = [(n, int(t.partition(":")[0])) for n, t in rg("-b", *pats)]
    if not hits:
        sys.exit("no definition of " + " ".join(names))
    with open(FILE, "rb") as fh:
        for n, off in hits:
            fh.seek(off)
            body = b""
            while not body.endswith(b"\n}\n"):
                chunk = fh.read(65536)
                if not chunk:
                    break
                body += chunk
                end = body.find(b"\n}\n")
                if end >= 0:
                    body = body[:end + 3]
            print(f"// {FILE}:{n}")
            print(body.decode("utf-8", "replace"))


def main(argv):
    if not argv:
        sys.exit(__doc__)
    cmd, args = argv[0], argv[1:]
    if cmd == "fn":
        fn(args)
    elif cmd == "callers":
        x = fname(args[0])
        annotated(rf"\b{re.escape(x)}\b", skip=x)
    elif cmd == "refs":
        h = args[0].lower().split("_")[-1].removeprefix("0x")
        annotated("-i", rf"(_|0x)0*{h}\b")
    elif cmd == "str":
        annotated("-F", "-i", *args[1:], "--", args[0])
    elif cmd == "search":
        annotated(*args)
    elif cmd == "at":
        hdr = headers()
        for a in args:
            print(f"{a}:{owner(hdr, int(a))}")
    elif cmd == "selftest":
        selftest()
    else:
        sys.exit(__doc__)


def selftest():
    import contextlib
    import io
    import tempfile
    global FILE
    src = ("undefined4 DAT_41203e5c;\n\n"
           "void FUN_40000010(void)\n\n{\n  DAT_41203e5c = 1;\n  return;\n}\n\n\n\n"
           "int thunk_FUN_40000010(int param_1)\n\n{\n  FUN_40000010();\n"
           "  FUN_4067ca30(0,\"false\",\"Spec.cpp\",0x10,s_Is_40ae7a1e);\n  return 0x41203e5c;\n}\n\nchar DAT_40000099;\n")
    with tempfile.NamedTemporaryFile("w", suffix=".c", delete=False) as t:
        t.write(src)
    FILE = t.name

    def run(*a):
        b = io.StringIO()
        with contextlib.redirect_stdout(b):
            main(list(a))
        return b.getvalue()
    try:
        assert run("fn", "40000010").splitlines()[1:6] == [
            "void FUN_40000010(void)", "", "{", "  DAT_41203e5c = 1;", "  return;"], run("fn", "40000010")
        assert "thunk_FUN_40000010(int" in run("fn", "thunk_FUN_40000010")
        assert run("callers", "FUN_40000010") == "15:thunk_FUN_40000010:   FUN_40000010();\n"
        assert [l.split(":")[0] for l in run("refs", "DAT_41203e5c").splitlines()] == ["1", "6", "17"]
        assert run("refs", "0x40000099") == "20:-: char DAT_40000099;\n"
        assert run("str", "spec.CPP").startswith("16:thunk_FUN_40000010:")
        assert run("search", r"FUN_4067ca30\(0,").startswith("16:")
        assert run("at", "1", "7", "13") == "1:-\n7:FUN_40000010\n13:thunk_FUN_40000010\n"
    finally:
        os.unlink(t.name)
    print("selftest ok")


if __name__ == "__main__":
    main(sys.argv[1:])
