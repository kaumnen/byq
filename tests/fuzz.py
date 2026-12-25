#!/usr/bin/env python3
"""Run uq and the real yq on mutated yaml until they differ: fuzz.py BINARY [SECONDS] [SEED] [FILE...]

Without files it mutates the documents from cases.jsonl, with files it mutates pieces of those."""
import collections, json, os, random, subprocess, sys, tempfile, textwrap, time
from concurrent.futures import ThreadPoolExecutor
import fetch
from run import HERE, UNSUPPORTED, alike

COMMENTS = ["# one\n", "# two\n\n", "\n# three\n", "  # four\n", " # five", "#six\n", "    # seven\n", "- # eight\n", "\n\n", "# a\n# b\n"]
TOKENS = ['"', "'", "[", "]", "{", "}", ": ", ":", "- ", "-", "\n", "\n\n", "  ", " ", "&a ", "*a", "*a : ", "|\n", ">\n", "|2-\n",
          ">+\n", "#", " #", "!t ", "!!str ", "! ", "!<x> ", "? ", "?", "%", "%YAML 1.1\n", "%TAG ! tag:x,1:\n", "---\n", "--- ", "...\n",
          "\t", "~", "é", "😀", ",", "\\", "\\n", "\\x41", "\\\n", "0x", "1e3", "null", "<<: ", "\r\n", "\r", "\u0085", "\u2028",
          "\ufeff", "`", "@", "[]", "{}", '""', "''", "- - ", "- a: b\n"]
FLAGS = [[], [], [], ["-I4"], ["-c"], ["-N"], ["-r=false"], ["-0"], ["-e"], ["ea"], ["-c", "-I=9"], ["-C"], ["-C", "-ojson"]]


def seeds(files, rnd):
    if not files:
        with open(os.path.join(HERE, "cases.jsonl"), encoding="utf-8") as f:
            return sorted({c[k] for c in map(json.loads, f) for k in ("doc", "doc2") if c.get(k)})
    found = []
    for name in files:
        with open(name, encoding="utf-8", newline="") as f:
            lines = f.read().split("\n")
        for _ in range(200):
            at = rnd.randrange(len(lines))
            found.append(textwrap.dedent("\n".join(lines[at:at + rnd.randint(3, 16)])) + "\n")
    return found


def mutate(s, rnd, tokens=TOKENS, comments=COMMENTS):
    for _ in range(rnd.choice((0, 1, 1, 1, 2, 3, 5))):
        kind, at = rnd.random(), rnd.randrange(len(s) + 1)
        starts = [0] + [i + 1 for i, c in enumerate(s) if c == "\n"]
        line = rnd.choice(starts)
        if kind < .35:
            s = s[:line] + rnd.choice(comments) + s[line:]
        elif kind < .7:
            s = s[:at] + rnd.choice(tokens) + s[at:]
        elif kind < .8:
            s = s[:at] + s[at + rnd.randint(1, 4):]
        elif kind < .87:
            s = s[:line] + " " * rnd.randint(1, 4) + s[line:]
        elif kind < .94:
            s = s[:at] + s[max(0, at - 12):at] + s[at:]
        else:
            other = rnd.choice(starts)
            s = s[:line] + s[other:other + rnd.randint(5, 60)] + s[line:]
    return s


def execute(binary, args, text):
    env = {"PATH": "/usr/bin:/bin"}
    r = subprocess.run([binary, *args], input=text.encode(), env=env, capture_output=True, timeout=60)
    return r.returncode, r.stdout, r.stderr


def compare(binary, job, seconds, seed, alike=alike, for_yq=lambda args, text: text):
    """Runs what `job(rnd)` makes, arguments and input, with both until the time is up. `for_yq` is the input yq gets."""
    uq, yq = os.path.abspath(binary), fetch.yq()
    rnd, count, wrong = random.Random(seed), collections.Counter(), []

    def check(job):
        args, text = job
        return args, text, execute(yq, args, for_yq(args, text)), execute(uq, args, text)

    end = time.time() + seconds
    with ThreadPoolExecutor(os.cpu_count()) as pool:
        while time.time() < end and len(wrong) < 10:
            for args, text, want, got in pool.map(check, [job(rnd) for _ in range(500)]):
                kind = "same" if want[:2] == got[:2] else "unsupported" if got[0] == UNSUPPORTED else "wrong"
                if kind == "wrong" and want[0] == got[0]:
                    texts = [x[1].decode("utf-8", "replace") for x in (want, got)]
                    kind = "different on purpose" if alike(*texts, " ".join(args), text) else kind
                count[kind] += 1
                if kind == "wrong":
                    wrong.append((args, text, want, got))
    for args, text, want, got in wrong[:10]:
        print(f"{' '.join(args)} on {text!r}")
        print(f"  yq   exit {want[0]} {want[1]!r}")
        print(f"  uq  exit {got[0]} {got[1]!r} {got[2].decode('utf-8', 'replace').strip()[:200]}")
    print(f"seed {seed}: {count['same']} same, {count['unsupported']} unsupported, {count['wrong']} wrong, "
          f"{count['different on purpose']} different on purpose")
    sys.exit(1 if wrong else 0)


def main():
    if len(sys.argv) < 2:
        sys.exit(__doc__)
    seconds, seed = float((sys.argv[2:] or ["30"])[0]), int((sys.argv[3:] or ["1"])[0])
    texts = seeds(sys.argv[4:], random.Random(seed))
    compare(sys.argv[1], lambda rnd: ([*rnd.choice(FLAGS), "."], mutate(rnd.choice(texts), rnd)), seconds, seed)


if __name__ == "__main__":
    main()
