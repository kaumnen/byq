// Prints src/query/shell_names.blood. Run it in the source of yq 4.55.1 with Go 1.27, that has the right x/text:
// go run .../tests/ascii.go > .../src/query/shell_names.blood
package main

import (
	"fmt"
	"strings"

	"golang.org/x/text/unicode/norm"
)

// what yq leaves of a character in the name of a variable
func name(r rune) string {
	return strings.Map(func(c rune) rune {
		switch {
		case c < 32 || c > 126:
			return -1
		case '0' <= c && c <= '9', 'A' <= c && c <= 'Z', 'a' <= c && c <= 'z':
			return c
		}
		return '_'
	}, norm.NFKD.String(string(r)))
}

// 5 bits per letter, low bits first: `0` to `O` end a number, `]` to `|` go on
func number(b *strings.Builder, v rune) {
	for ; v >= 32; v >>= 5 {
		b.WriteByte(']' + byte(v&31))
	}
	b.WriteByte('0' + byte(v))
}

func main() {
	var b strings.Builder
	next := rune(128)
	for r := next; r <= 0x10ffff; r++ {
		text := name(r)
		if text == "" {
			continue
		}
		lo, up := r, rune(0)
		if len(text) == 1 && text != "_" {
			up = 1
		}
		for n := name(r + 1); n == text && up == 0 || up == 1 && n == string(rune(text[0])+r+1-lo); n = name(r + 1) {
			r++
		}
		number(&b, lo-next)
		number(&b, r-lo)
		b.WriteString(text + " ")
		next = r + 1
	}
	fmt.Printf(file, norm.Version, b.String())
}

const file = `/// Unicode %s as in golang.org/x/text, printed by tests/ascii.go. Not for editing.
namespace byq

/// What is left of characters in names of shell variables. For each run of them: the gap before it, its length minus
/// one, the text and a space. One letter or digit is for the first in the run, the others have those after it.
priv const SHELL_NAMES: str = "%s"
`
