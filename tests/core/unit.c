// Unit checks of the rgcore exports against stdin cases: lines "g\tPAT\tTEXT" (expect from
// the caller: prints the result), "n\tTEXT" (newline count), "s\tTEXT\tP" (line start), "x\tTEXT\tP" (next newline).
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "testapi.h"
static int unesc(const char *s, char *o) { int n = 0; for (; *s; s++) { if (*s == '\\' && s[1] == 'n') { o[n++] = '\n'; s++; } else o[n++] = *s; } return n; }
int main(void) {
  static char line[1 << 20], a[1 << 19], b[1 << 19];
  while (fgets(line, sizeof line, stdin)) {
    line[strcspn(line, "\n")] = 0;
    char *f1 = strchr(line, '\t'); if (!f1) continue; *f1++ = 0;
    char *f2 = strchr(f1, '\t'); if (f2) *f2++ = 0;
    if (line[0] == 'g') printf("%llu\n", (unsigned long long)t_glob((uint8_t *)f1, strlen(f1), (uint8_t *)f2, strlen(f2)));
    else if (line[0] == 'n') { int n = unesc(f1, a); printf("%llu\n", (unsigned long long)t_count_nl((uint8_t *)a, n)); }
    else if (line[0] == 's') { int n = unesc(f1, a); printf("%llu\n", (unsigned long long)t_line_start((uint8_t *)a, n, atoll(f2))); }
    else if (line[0] == 'x') { int n = unesc(f1, a); printf("%llu\n", (unsigned long long)t_next_nl((uint8_t *)a, n, atoll(f2))); }
  }
}
