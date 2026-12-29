/* Pack the program the way the player's boot loader unpacks it:  lzss IN OUT
 *
 * A flag byte, lowest bit first: 1 a byte as it is, 0 two bytes that say where to copy from and how much, 3 to 18
 * bytes. "Where" is a place in the loader's ring of the last 4096 bytes, and the first byte unpacked goes to its place
 * 4078. Of all the ways to say the same the shortest is taken: from the end to the start, what the rest costs is known. */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

enum { RING = 4096, FIRST = 4078, LEAST = 3, MOST = 18, FAR = RING - MOST };

int main(int argc, char **argv)
{
	FILE *f = argc == 3 ? fopen(argv[1], "rb") : NULL;
	if (!f || fseek(f, 0, SEEK_END))
		return 2;
	long n = ftell(f), i;
	rewind(f);
	unsigned char *in = calloc(n + MOST, 1), *len = calloc(n, 1), *out = malloc(n + n / 8 + 2);
	unsigned short *back = calloc(n, 2);
	int *before = malloc(n * sizeof *before), *last = malloc(sizeof *last << 24);
	unsigned *cost = calloc(n + 1, sizeof *cost);
	if (!in || !len || !out || !back || !before || !last || !cost || fread(in, 1, n, f) != (size_t)n)
		return 2;
	fclose(f);
	memset(last, -1, sizeof *last << 24);
	for (i = 0; i + LEAST <= n; i++) {			/* the longest match, and how far back it is */
		int key = in[i] | in[i + 1] << 8 | in[i + 2] << 16, most = n - i < MOST ? n - i : MOST, p;
		before[i] = last[key];
		last[key] = i;
		for (p = before[i]; p >= 0 && i - p <= FAR && len[i] < most; p = before[p]) {
			int l = LEAST;
			while (l < most && in[p + l] == in[i + l])
				l++;
			if (l > len[i])
				len[i] = l, back[i] = i - p;
		}
	}
	for (i = n - 1; i >= 0; i--) {				/* in bits: 9 for a byte as it is, 17 for a copy */
		int l, best = 1;
		cost[i] = cost[i + 1] + 9;
		for (l = LEAST; l <= len[i]; l++)
			if (cost[i + l] + 17 <= cost[i])
				cost[i] = cost[i + l] + 17, best = l;
		len[i] = best;
	}
	long o = 0, flags = 0;
	int bit = 8;
	for (i = 0; i < n; i += len[i]) {
		if (bit == 8)
			bit = 0, flags = o, out[o++] = 0;
		if (len[i] == 1) {
			out[flags] |= 1 << bit;
			out[o++] = in[i];
		} else {
			int at = (FIRST + i - back[i]) & (RING - 1);
			out[o++] = at;
			out[o++] = (at >> 4 & 0xF0) | (len[i] - LEAST);
		}
		bit++;
	}
	f = fopen(argv[2], "wb");
	return !f || fwrite(out, 1, o, f) != (size_t)o || fclose(f) ? 2 : 0;
}
