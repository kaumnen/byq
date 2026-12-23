#!/usr/bin/env python3
"""Rebuild cases.jsonl: take the scenarios from yq's Go tests, record what the real yq prints. Needs git and go."""
import collections, json, os, re, shutil, subprocess, sys
from concurrent.futures import ThreadPoolExecutor
import fetch
from run import HERE, execute

SRC = os.path.join(fetch.CACHE, f"yq-src-{fetch.VERSION}")
START = "func testScenario(t *testing.T, s *expressionScenario) {"
# some tests set preferences in Go, the command line needs the matching flag
HOOK = """
	if out := os.Getenv("BYQ_CASES"); out != "" {
		flags := strings.Fields(s.yqFlags)
		for flag, on := range map[string]bool{
			"--yaml-fix-merge-anchor-to-spec":   ConfiguredYamlPreferences.FixMergeAnchorToSpec,
			"--security-disable-env-ops":        ConfiguredSecurityPreferences.DisableEnvOps,
			"--security-disable-file-ops":       ConfiguredSecurityPreferences.DisableFileOps,
			"--security-enable-system-operator": ConfiguredSecurityPreferences.EnableSystemOps,
		} {
			if on && !strings.Contains(s.yqFlags, flag) {
				flags = append(flags, flag)
			}
		}
		sort.Strings(flags)
		f, err := os.OpenFile(out, os.O_APPEND|os.O_CREATE|os.O_WRONLY, 0600)
		if err != nil {
			t.Fatal(err)
		}
		defer f.Close()
		line, _ := json.Marshal(map[string]interface{}{"test": t.Name(), "about": s.description, "doc": s.document,
			"doc2": s.document2, "expr": s.expression, "env": s.environmentVariables, "flags": strings.Join(flags, " ")})
		fmt.Fprintln(f, string(line))
		return
	}
"""


def scenarios():
    if not os.path.isdir(SRC):
        subprocess.run(["git", "-c", "advice.detachedHead=false", "clone", "-q", "--depth", "1", "-b", f"v{fetch.VERSION}",
                        "https://github.com/mikefarah/yq", SRC], check=True)
    path = os.path.join(SRC, "pkg/yqlib/operators_test.go")
    with open(path, encoding="utf-8") as f:
        original = f.read()
    if START not in original:
        sys.exit("yq's test helper moved, update START and HOOK")
    out = os.path.join(fetch.CACHE, "scenarios.jsonl")
    if os.path.exists(out):
        os.remove(out)
    try:
        with open(path, "w", encoding="utf-8") as f:
            f.write(original.replace(START, START + HOOK, 1).replace("import (", 'import (\n\t"encoding/json"', 1))
        run = subprocess.run(["go", "test", "-count=1", "./pkg/yqlib"], cwd=SRC, capture_output=True, text=True,
                             env={**os.environ, "BYQ_CASES": out})
    finally:
        subprocess.run(["git", "-C", SRC, "checkout", "-q", "--", "."], check=True)
    if not os.path.exists(out):
        sys.exit(run.stdout[-2000:] + run.stderr[-2000:])
    with open(out, encoding="utf-8") as f:
        return [json.loads(line) for line in f]


def error_line(stderr):
    # skips yq's log lines, they carry a timestamp
    return next((line for line in stderr.splitlines() if line.startswith("Error:")), "")


def main():
    yq, raw = fetch.yq(), scenarios()
    unique = {}
    for s in raw:
        if re.search(r"\b(now|shuffle)\b", s["expr"]):
            continue  # different output every run
        unique.setdefault(json.dumps([s["doc"], s["doc2"], s["expr"], s["env"], s["flags"]], sort_keys=True), s)
    cases = list(unique.values())
    examples = os.path.join(SRC, "examples")
    with ThreadPoolExecutor(os.cpu_count()) as pool:
        results = list(pool.map(lambda c: execute(yq, c, examples), cases))
    kept, count = [], collections.Counter()
    for case, (code, stdout, stderr) in zip(cases, results):
        group = re.sub(r"^Test|(Operator|Operators)?Scenarios?$", "", case.pop("test"))
        count[group] += 1
        row = {"id": f"{group}-{count[group]}", **{k: v for k, v in case.items() if v}, "exit": code, "stdout": stdout}
        if code:
            row["stderr"] = error_line(stderr)
        kept.append(row)
    with open(os.path.join(HERE, "cases.jsonl"), "w", encoding="utf-8") as f:
        for row in kept:
            f.write(json.dumps(row, ensure_ascii=False) + "\n")
    used = set(re.findall(r"\.\./\.\./examples/([\w./-]+)", " ".join(c["expr"] for c in cases)))
    shutil.rmtree(os.path.join(HERE, "examples"), ignore_errors=True)
    for name in sorted(used):
        if os.path.isfile(os.path.join(examples, name)):
            os.makedirs(os.path.dirname(os.path.join(HERE, "examples", name)), exist_ok=True)
            shutil.copy(os.path.join(examples, name), os.path.join(HERE, "examples", name))
    shutil.copy(os.path.join(SRC, "LICENSE"), os.path.join(HERE, "LICENSE-yq"))
    print(f"{len(raw)} scenarios, {len(kept)} cases, {sum(1 for r in kept if r['exit'])} expect an error")


if __name__ == "__main__":
    main()
