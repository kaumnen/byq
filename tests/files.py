#!/usr/bin/env python3
"""Compare what uq and the real yq leave on disk with -i and -s: files.py BINARY"""
import os, stat, subprocess, sys, tempfile
import fetch
from run import UNSUPPORTED

DOC = "# about\na: 1 # one\nb: [x, y]\n"
FRONT = "---\na: 1 # one\n---\n# Title\n\n- text\n"


def put(name, text=DOC, mode=0o644):
    with open(name, "w", newline="") as f:
        f.write(text)
    os.chmod(name, mode)


def one(mode=0o644, text=DOC):
    return lambda: put("a.yml", text, mode)


def linked():
    put("real.yml")
    os.symlink("real.yml", "a.yml")


def read_only_behind_link():
    put("real.yml", mode=0o444)
    os.symlink("real.yml", "a.yml")


def hard_linked():
    put("a.yml")
    os.link("a.yml", "other.yml")


def two():
    put("a.yml")
    put("b.yml", "c: 3\n", 0o600)


def in_folder():
    os.mkdir("dir")
    put("dir/a.yml")


def locked_folder():
    in_folder()
    os.chmod("dir", 0o555)


def docs():
    put("in.yml", "# about\na: one\nn: {x: 1}\n---\na: two\n---\na: three.txt\n")


def docs_and_files():
    docs()
    put("one.yml", "old", 0o600)
    put("target.yml", "old")
    os.symlink("target.yml", "two.yml")
    put("three.txt", "old", 0o666)
    os.link("three.txt", "hard.txt")


def docs_and_read_only():
    docs()
    put("two.yml", "old", 0o444)


def docs_and_folders():
    docs()
    os.mkdir("two.yml")
    os.mkdir("real")
    os.symlink("real", "link")


def owned():
    put("a.yml", mode=0o664)
    os.chown("a.yml", 1234, 2345)


def mounted():
    """Like a file that is mounted into a container: it can't be replaced."""
    put("a.yml")
    subprocess.run(["mount", "--bind", "a.yml", "a.yml"], check=True)


CASES = [
    (one(), "-i .a=2 a.yml"),
    (one(), "ea -i .a=2 a.yml"),
    (one(), "--inplace .a=2 a.yml"),
    (one(), "-i=false .a=2 a.yml"),
    (one(), "-ij .a=2 a.yml"),
    (one(), "-i -C .a=2 a.yml"),
    (one(), "-i . a.yml"),
    (one(), "-i del(.) a.yml"),
    (one(), "-i empty a.yml"),
    (one(text=""), "-i .a=2 a.yml"),
    (one(text=DOC.replace("\n", "\r\n")), "-i .a=2 a.yml"),
    (one(text="a: 1\r\n---\r\na: |\r\n  x\r\n  y\r\n"), "-i .b=2 a.yml"),
    (one(text="a: 1\n---\na: 2\n"), "-i .[]=3 a.yml"),
    (one(text="a: 1\n---\na: [\n"), "-i .a=2 a.yml"),
    (one(text=FRONT), "-i -f process .a=2 a.yml"),
    (one(text=FRONT), "-i -f extract .a=2 a.yml"),
    (one(text=FRONT), "ea -i -f process .a=2 a.yml"),
    (one(text=FRONT), "-i -f process empty a.yml"),
    (one(0o600), "-i .a=2 a.yml"),
    (one(0o777), "-i .a=2 a.yml"),
    (one(0o666), "-i .a=2 a.yml"),
    (one(0o4755), "-i .a=2 a.yml"),
    (one(0o444), "-i .a=2 a.yml"),
    (one(0o464), "-i .a=2 a.yml"),
    (one(), "-i .a.b.c a.yml"),
    (one(), "-i .b.c a.yml"),
    (one(), "-i .a[ a.yml"),
    (one(), "-i -e .c a.yml"),
    (one(), "-i -e .a a.yml"),
    (one(), "-i .a=2 no.yml"),
    (one(), "-i .a=2"),
    (one(), "-i .a=2 -"),
    (one(), "-n -i .a=2"),
    (one(), "-n -i .a=2 a.yml"),
    (linked, "-i .a=2 a.yml"),
    (read_only_behind_link, "-i .a=2 a.yml"),
    (hard_linked, "-i .a=2 a.yml"),
    (two, "-i .a=2 a.yml b.yml"),
    (two, "ea -i select(fi==0)*select(fi==1) a.yml b.yml"),
    (two, "-i .a=2 a.yml no.yml"),
    (in_folder, "-i .a=2 dir/a.yml"),
    (in_folder, "-i .a=2 ./dir/../dir/a.yml"),
    (in_folder, "-i .a=2 dir"),
    (locked_folder, "-i .a=2 dir/a.yml"),
    (docs, "-s .a in.yml"),
    (docs, "-s .a . in.yml"),
    (docs, "ea -s .a . in.yml"),
    (docs, "-s $index . in.yml"),
    (docs, "-s $index .a in.yml"),
    (docs, "-s .a -o json . in.yml"),
    (docs, "-s .a -0 . in.yml"),
    (docs, "-s .a -C . in.yml"),
    (docs, "-s .a -N . in.yml"),
    (docs, "-s .n.x . in.yml"),
    (docs, "-s .new.key . in.yml"),
    (docs, "-s . . in.yml"),
    (docs, "-s empty . in.yml"),
    (docs, "-s same . in.yml"),
    (docs, "-s .a[ . in.yml"),
    (docs, "-s .a[0] . in.yml"),
    (docs, "-s \"x/y/\\(.a)\" . in.yml"),
    (docs, "-s \"./x/../y//\\(.a)\" . in.yml"),
    (docs, "-s \"../\\(.a)\" . in.yml"),
    (docs, "-s \"x/../../\\(.a)\" . in.yml"),
    (docs, "-s \"x/y/\\(.a)\" --security-allow-write-any-path . in.yml"),
    (docs, "-s \"x/.\\(.a)\" . in.yml"),
    (docs, "-s \"{here}/\\(.a)\" . in.yml"),
    (docs, "-s \"{here}/x/../y//./\\(.a)\" . in.yml"),
    (docs, "-s \"{here}/../\\(.a)\" . in.yml"),
    (docs, "-s \"{here}.d/\\(.a)\" . in.yml"),
    (docs, "-s \"{here}/.\" . in.yml"),
    (docs, "-s \"/\\(.a)\" . in.yml"),
    (docs, "-s \"x.\" . in.yml"),
    (docs, "-s \"x/\" . in.yml"),
    (docs, "-i -s .a . in.yml"),
    (docs, "-s .a -e .n in.yml"),
    (docs, "--split-exp-file in.yml . in.yml"),
    (docs, "--split-exp-file no.yml . in.yml"),
    (docs_and_files, "-s .a . in.yml"),
    (docs_and_files, "-s .a --security-allow-write-any-path . in.yml"),
    (docs_and_read_only, "-s .a . in.yml"),
    (docs_and_folders, "-s .a . in.yml"),
    (docs_and_folders, "-s \"link/\\(.a)\" . in.yml"),
    (docs_and_folders, "-s \"link/\\(.a)\" --security-allow-write-any-path . in.yml"),
    (docs_and_folders, "-s \"in.yml/\\(.a)\" . in.yml"),
]
if os.name == "nt":
    CASES += [
        (in_folder, "-i .a=2 dir\\a.yml"),
        (in_folder, "-i .a=2 .\\dir\\..\\dir/a.yml"),
        (in_folder, "-i .a=2 {native}\\dir\\a.yml"),
        (in_folder, "-i .a=2 {here}/dir/a.yml"),
        (docs, "-s \"x\\\\y\\\\\\(.a)\" . in.yml"),
        (docs, "-s \"..\\\\\\(.a)\" . in.yml"),
        (docs, "-s \"x/..\\\\..\\\\\\(.a)\" . in.yml"),
        (docs, "-s \"\\\\\\(.a)\" . in.yml"),
        (docs, "-s \"C:\\(.a)\" . in.yml"),
        (docs, "-s \"Q:/\\(.a)\" . in.yml"),
        (docs, "-s \"x\\\\y\\\\\\(.a)\" --security-allow-write-any-path . in.yml"),
        (docs, "-s \"{here}/x/\\(.a)\" --security-allow-write-any-path . in.yml"),
    ]
elif os.geteuid() == 0:
    CASES += [(owned, "-i .a=2 a.yml"), (owned, "-s \"a\" . a.yml")]
    if sys.platform == "linux":
        CASES += [(mounted, "-i .a=2 a.yml")]


def look(top):
    found = []
    for folder, dirs, files in os.walk(top):
        for name in dirs + files:
            path = os.path.join(folder, name)
            s = os.lstat(path)
            text = os.readlink(path) if stat.S_ISLNK(s.st_mode) else open(path, newline="").read() if name in files else ""
            links = s.st_nlink if name in files else 0
            found.append((os.path.relpath(path, top), stat.filemode(s.st_mode), s.st_uid, s.st_gid, links, text))
    return sorted(found)


def result(binary, prepare, args):
    with tempfile.TemporaryDirectory() as cwd:
        os.chdir(cwd)
        prepare()
        args = args.replace("{here}", cwd.replace("\\", "/")).replace("{native}", cwd)
        r = subprocess.run([binary, *args.split()], env={**os.environ, "PWD": cwd},
                           stdin=subprocess.DEVNULL, capture_output=True, timeout=20)
        files = look(cwd)
        if prepare is mounted:
            subprocess.run(["umount", "a.yml"], check=True)
        os.chdir("/")
        for folder, dirs, _ in os.walk(cwd):
            for d in dirs:
                os.chmod(os.path.join(folder, d), 0o755)
        return r.returncode, r.stdout, files


def main():
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    ours, yq = os.path.abspath(sys.argv[1]), os.path.abspath(fetch.yq())
    count = {"same": 0, "unsupported": 0, "wrong": 0}
    for prepare, args in CASES:
        want, got = result(yq, prepare, args), result(ours, prepare, args)
        what = "same" if want == got else "unsupported" if got[0] == UNSUPPORTED else "wrong"
        count[what] += 1
        if what == "wrong":
            print(f"{args}\n  yq   {want}\n  uq  {got}")
    print(", ".join(f"{n} {what}" for what, n in count.items()))
    sys.exit(count["wrong"] > 0)


if __name__ == "__main__":
    main()
