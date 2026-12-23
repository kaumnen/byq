// Prints src/query/regex_tables.blood from the tables of the Go that runs it.
// yq 4.55.1 is built with Go 1.27, use the same: go run tests/unicode.go > src/query/regex_tables.blood
package main

import (
	"fmt"
	"os"
	"slices"
	"sort"
	"strings"
	"unicode"
)

type pair struct{ lo, hi rune }

// what \p{name} looks a name up by
func canonical(name string) string {
	var b []byte
	for _, c := range []byte(name) {
		switch {
		case c == '_' || c == '-' || c == ' ':
			continue
		case len(b) == 0 && 'a' <= c && c <= 'z':
			c -= 32
		case len(b) > 0 && 'A' <= c && c <= 'Z':
			c += 32
		}
		b = append(b, c)
	}
	return string(b)
}

func pairs(in func(rune) bool) (out []pair) {
	for r := rune(0); r <= unicode.MaxRune; r++ {
		if !in(r) {
			continue
		}
		if n := len(out); n > 0 && out[n-1].hi == r-1 {
			out[n-1].hi = r
		} else {
			out = append(out, pair{r, r})
		}
	}
	return out
}

func set(t *unicode.RangeTable) func(rune) bool {
	return func(r rune) bool { return unicode.Is(t, r) }
}

// 5 bits per letter, low bits first: `0` to `O` end a number, `]` to `|` go on
func number(b *strings.Builder, v uint32) {
	for ; v >= 32; v >>= 5 {
		b.WriteByte(']' + byte(v&31))
	}
	b.WriteByte('0' + byte(v))
}

func line(name string, ps []pair) string {
	var b strings.Builder
	b.WriteString(name + " ")
	next := rune(0)
	for _, p := range ps {
		number(&b, uint32(p.lo-next))
		number(&b, uint32(p.hi-p.lo))
		next = p.hi + 1
	}
	return b.String()
}

func must(ok bool, what ...any) {
	if !ok {
		fmt.Fprintln(os.Stderr, what...)
		os.Exit(1)
	}
}

// what `(?i)` adds to a table has to be all that folds to it
func checkFold(name string, t, fold *unicode.RangeTable) {
	for r := rune(0); r <= unicode.MaxRune; r++ {
		if unicode.Is(t, r) || unicode.SimpleFold(r) == r {
			continue
		}
		hit := false
		for f := unicode.SimpleFold(r); f != r; f = unicode.SimpleFold(f) {
			hit = hit || unicode.Is(t, f)
		}
		must(hit == (fold != nil && unicode.Is(fold, r)) || name == "LC", "fold", name, r)
	}
}

func folds() string {
	type run struct {
		lo, hi, delta rune
	}
	var runs []run
	for r := rune(0); r <= unicode.MaxRune; r++ {
		d := unicode.SimpleFold(r) - r
		if d == 0 {
			continue
		}
		if n := len(runs); n > 0 && runs[n-1].hi == r-1 {
			l := &runs[n-1]
			odd := (r-l.lo)%2 == 1
			if l.delta == d && !(d == 1 || d == -1) {
				l.hi = r
				continue
			}
			if l.delta == 0 && (odd && d == -1 || !odd && d == 1) {
				l.hi = r
				continue
			}
		}
		if d == 1 {
			d = 0
		}
		runs = append(runs, run{r, r, d})
	}
	var b strings.Builder
	next := rune(0)
	for _, l := range runs {
		number(&b, uint32(l.lo-next))
		number(&b, uint32(l.hi-l.lo))
		number(&b, uint32(l.delta<<1)^uint32(l.delta>>31))
		next = l.hi + 1
	}
	return b.String()
}

func main() {
	lines := map[string]string{}
	for name, t := range unicode.Categories {
		checkFold(name, t, unicode.FoldCategory[name])
		if len(name) == 2 {
			lines[canonical(name)] = line(canonical(name), pairs(set(t)))
			continue
		}
		// a class of one letter is all that start with it
		must(slices.Equal(pairs(set(t)), pairs(func(r rune) bool {
			for sub, st := range unicode.Categories {
				if len(sub) == 2 && sub[0] == name[0] && unicode.Is(st, r) {
					return true
				}
			}
			return false
		})), "class", name)
	}
	for name, t := range unicode.Scripts {
		checkFold(name, t, unicode.FoldScript[name])
		must(len(name) > 2 || name == "Yi", "short script", name)
		must(lines[canonical(name)] == "", "twice", name)
		lines[canonical(name)] = line(canonical(name), pairs(set(t)))
	}
	for name, to := range unicode.CategoryAliases {
		must(lines[canonical(name)] == "", "twice", name)
		lines[canonical(name)] = canonical(name) + "=" + canonical(to)
	}
	keys := make([]string, 0, len(lines))
	for k := range lines {
		keys = append(keys, k)
	}
	sort.Strings(keys)
	fmt.Printf("/// Unicode %s as in Go 1.27, printed by tests/unicode.go. Not for editing.\n", unicode.Version)
	fmt.Print(head)
	for _, k := range keys {
		fmt.Println("    " + lines[k])
	}
	fmt.Print(middle, folds(), "\"\n")
}

const head = `namespace byq

// Numbers have 5 bits per letter, low bits first. ` + "`" + `0` + "`" + ` to ` + "`" + `O` + "`" + ` end one, ` + "`" + `]` + "`" + ` to ` + "`" + `|` + "`" + ` go on.

/// A line for each set: its name, then for each range the gap before it and its length minus one.
/// Or ` + "`" + `name=other` + "`" + `. Sets of one letter are not here, they have all that is in the sets that start with it.
priv const RE_SETS: str = """
`

const middle = `    """

/// For each run of characters with another case: the gap before it, its length minus one and how far it is to the
/// other case, sign in the lowest bit. That is 0 for a run of pairs, the first goes one up and the second one down.
priv const RE_FOLDS: str = "`
