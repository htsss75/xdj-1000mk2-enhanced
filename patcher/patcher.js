/* Makes our update file out of Pioneer's, on the computer of whoever has that one: nothing of Pioneer's comes with this.
 *
 * patched(official, patch, say) -> the new XDJ1KMK2.UPD. Both are Uint8Arrays, say(text) tells how far it is.
 * The patch is made by tools/patcher.py: how long its head is (4 bytes), the head as JSON, and the new bytes packed like the
 * firmware's. The head has the SHA-256 of the only file that is taken and of the only one that can come out: it is the one
 * that was tested, to the last byte, or none. The same steps in Python: tools/update.py, tools/image.py, tools/bootscreen.py. */
"use strict";

const PACKED = 0x40000, PACKED_END = 0xF00000;			/* the packed program in the player's flash memory, and its room */
const RING = 4096, FIRST = 4078, LEAST = 3, MOST = 18, FAR = RING - MOST;	/* see tools/lzss.c */
const LINE = 78, HEX = "0123456789ABCDEF";
const breathe = () => new Promise(done => setTimeout(done));	/* the page stays alive */
const text = b => String.fromCharCode(...b);
const u32 = (b, at) => (b[at] | b[at + 1] << 8 | b[at + 2] << 16 | b[at + 3] << 24) >>> 0;

function sha256(b) {
	const k = [], h = [], w = new Int32Array(64);
	const part = x => (x - Math.floor(x)) * 4294967296 | 0;
	for (let n = 2; k.length < 64; n++) {
		let prime = true;
		for (let d = 2; d * d <= n; d++)
			prime = prime && n % d;
		if (prime) {
			if (h.length < 8)
				h.push(part(Math.sqrt(n)));
			k.push(part(Math.cbrt(n)));
		}
	}
	const whole = b.length & ~63, end = new Uint8Array(b.length - whole + 9 + 63 & ~63);
	end.set(b.subarray(whole));
	end[b.length - whole] = 128;
	new DataView(end.buffer).setUint32(end.length - 8, Math.floor(b.length / 536870912));
	new DataView(end.buffer).setUint32(end.length - 4, b.length << 3 >>> 0);
	for (const [from, size] of [[b, whole], [end, end.length]])
		for (let at = 0; at < size; at += 64) {
			for (let i = 0; i < 16; i++) {
				const j = at + i * 4;
				w[i] = from[j] << 24 | from[j + 1] << 16 | from[j + 2] << 8 | from[j + 3];
			}
			for (let i = 16; i < 64; i++) {
				const x = w[i - 15], y = w[i - 2];
				w[i] = w[i - 16] + w[i - 7] + ((x >>> 7 | x << 25) ^ (x >>> 18 | x << 14) ^ x >>> 3) +
					((y >>> 17 | y << 15) ^ (y >>> 19 | y << 13) ^ y >>> 10);
			}
			let [a, c, d, e, f, g, m, n] = h;
			for (let i = 0; i < 64; i++) {
				const s = n + ((f >>> 6 | f << 26) ^ (f >>> 11 | f << 21) ^ (f >>> 25 | f << 7)) + (f & g ^ ~f & m) + k[i] + w[i] | 0;
				const t = ((a >>> 2 | a << 30) ^ (a >>> 13 | a << 19) ^ (a >>> 22 | a << 10)) + (a & c ^ a & d ^ c & d) | 0;
				n = m; m = g; g = f; f = e + s | 0; e = d; d = c; c = a; a = s + t | 0;
			}
			[a, c, d, e, f, g, m, n].forEach((v, i) => { h[i] = h[i] + v | 0; });
		}
	return h.map(v => (v >>> 0).toString(16).padStart(8, "0")).join("");
}

function crc16(b) {						/* CRC-16/XMODEM */
	const table = new Uint16Array(256);
	for (let i = 0; i < 256; i++) {
		let v = i << 8;
		for (let k = 0; k < 8; k++)
			v = v & 0x8000 ? v << 1 ^ 0x1021 : v << 1;
		table[i] = v;
	}
	let v = 0;
	for (let i = 0; i < b.length; i++)
		v = (v << 8 ^ table[v >> 8 ^ b[i]]) & 0xFFFF;
	return v;
}

function unpacked(b, size) {
	const out = new Uint8Array(size);
	let o = 0, i = 0;
	while (i < b.length && o < size)
		for (let flags = b[i++] | 256; flags > 1 && i < b.length && o < size; flags >>= 1)
			if (flags & 1) {
				out[o++] = b[i++];
			} else {
				const at = b[i] | (b[i + 1] & 0xF0) << 4, more = (b[i + 1] & 15) + LEAST;
				const back = (FIRST + o - at & RING - 1) || RING;
				i += 2;
				for (let k = 0; k < more && o < size; k++, o++)
					out[o] = o < back ? 32 : out[o - back];
			}
	return out.subarray(0, o);
}

async function packed(b, say) {					/* the shortest there is: from the end to the start, what the rest costs is known */
	const n = b.length, len = new Uint8Array(n), back = new Uint16Array(n), before = new Int32Array(RING), cost = new Uint32Array(32);
	const last = new Int32Array(1 << 24).fill(-1);
	for (let i = 0; i + LEAST <= n; i++) {
		const key = b[i] | b[i + 1] << 8 | b[i + 2] << 16, most = Math.min(n - i, MOST);
		let p = before[i % RING] = last[key], best = 0;
		last[key] = i;
		for (; p >= 0 && i - p <= FAR && best < most; p = before[p % RING]) {
			let l = LEAST;
			while (l < most && b[p + l] === b[i + l])
				l++;
			if (l > best) {
				best = l;
				back[i] = i - p;
			}
		}
		len[i] = best;
		if (!(i & 0x7FFFF)) {
			say(`Packing the new program: ${Math.floor(i / n * 100)} %`);
			await breathe();
		}
	}
	for (let i = n - 1; i >= 0; i--) {			/* in bits: 9 for a byte as it is, 17 for a copy */
		let best = 1, least = cost[i + 1 & 31] + 9;
		for (let l = LEAST; l <= len[i]; l++)
			if (cost[i + l & 31] + 17 <= least) {
				least = cost[i + l & 31] + 17;
				best = l;
			}
		cost[i & 31] = least;
		len[i] = best;
	}
	const out = new Uint8Array(n + (n >> 3) + 16);
	let o = 4, flags = 0, bit = 8;
	for (let i = 0; i < n; i += len[i], bit++) {
		if (bit === 8) {
			bit = 0;
			flags = o++;
		}
		if (len[i] === 1) {
			out[flags] |= 1 << bit;
			out[o++] = b[i];
		} else {
			const at = FIRST + i - back[i] & RING - 1;
			out[o++] = at;
			out[o++] = at >> 4 & 0xF0 | len[i] - LEAST;
		}
	}
	new DataView(out.buffer).setUint32(0, o - 4, true);
	let sum = 0;
	for (let i = 0; i < o; i++)
		sum += out[i];
	new DataView(out.buffer).setUint16(o, sum & 0xFFFF, true);
	return out.slice(0, o + 2);
}

function taken(official) {					/* the update apart: [MAIN, PANL] */
	const head = /^(\d+)\r\n(\d+)\r\n/.exec(text(official.subarray(0, 32))), at = head[0].length, middle = at + +head[1];
	return [official.subarray(at, middle), official.subarray(middle)];
}

function program(main) {					/* the packed main program out of the S-records: where its lines are, and itself */
	let from = 32, to, out = new Uint8Array(PACKED_END), end = 0;
	const digit = c => c < 58 ? c - 48 : c - 55;
	while (main[from] !== 83 || text(main.subarray(from, from + 10)) !== "S224040000")
		from = main.indexOf(10, from) + 1;
	for (to = from; main[to + 1] === 50; to += LINE)	/* S2 */
		for (let i = 0; i < 32; i++)
			out[end++] = digit(main[to + 10 + i * 2]) << 4 | digit(main[to + 11 + i * 2]);
	return [from, to, out.subarray(4, 4 + u32(out, 0))];
}

function records(b) {
	const lines = Math.ceil(b.length / 32), out = new Uint8Array(lines * LINE), hex = HEX.split("").map(c => c.charCodeAt(0));
	let o = 0;
	for (let i = 0; i < lines; i++) {
		const at = PACKED + i * 32;
		let sum = 0;
		const put = v => {
			sum += v;
			out[o++] = hex[v >> 4];
			out[o++] = hex[v & 15];
		};
		out[o++] = 83;
		out[o++] = 50;
		[36, at >> 16, at >> 8 & 255, at & 255].forEach(put);
		for (let k = i * 32; k < i * 32 + 32; k++)
			put(k < b.length ? b[k] : 255);
		put(~sum & 255);
		out[o++] = 13;
		out[o++] = 10;
	}
	return out;
}

function joined(...b) {
	const out = new Uint8Array(b.reduce((n, v) => n + v.length, 0));
	b.reduce((at, v) => (out.set(v, at), at + v.length), 0);
	return out;
}

function light(image, logo) {					/* the start-up logo in white, three times, dark to bright: tools/bootscreen.py */
	const n = logo.dots, red = new Uint8Array(n);
	let most = 0;
	for (let i = 0; i < n; i++)
		most = Math.max(most, red[i] = image[logo.from + i * 2 + 1] >> 3);
	for (const [at, bright] of logo.to)
		for (let i = 0; i < n; i++) {
			const v = red[i] / most * bright, r = Math.floor(v * 31 + .5), c = r << 11 | Math.floor(v * 63 + .5) << 5 | r;
			image[at + i * 2] = c & 255;
			image[at + i * 2 + 1] = c >> 8;
		}
}

const headOf = patch => JSON.parse(text(patch.subarray(4, 4 + u32(patch, 0))));

async function patched(official, patch, say = () => {}) {
	const head = headOf(patch), bytes = unpacked(patch.subarray(4 + u32(patch, 0)), head.bytes);
	say("Checking your file");
	await breathe();
	if (sha256(official) !== head.official)
		throw Error("not the official file");
	const [main, panel] = taken(official), [from, to, small] = program(main);
	say("Unpacking the program");
	await breathe();
	const image = new Uint8Array(head.size);
	image.set(unpacked(small, head.size));
	light(image, head.logo);
	let i = 0;
	for (const [at, n] of head.pieces)
		image.set(bytes.subarray(i, i += n), at);
	const lines = records(await packed(image, say));
	say("Checking the new file");
	await breathe();
	const begin = main.slice(0, from), version = text(begin.subarray(0, 32)).indexOf("Ver") + 3;
	begin.set([...head.number].map(c => c.charCodeAt(0)), version);
	const whole = joined(begin, lines, main.subarray(to, main.length - 2), new Uint8Array(2)), sum = crc16(whole.subarray(0, whole.length - 2));
	whole[whole.length - 2] = sum & 255;
	whole[whole.length - 1] = sum >> 8;
	const out = joined(Uint8Array.from(`${whole.length}\r\n${panel.length}\r\n`, c => c.charCodeAt(0)), whole, panel);
	if (sha256(out) !== head.result)
		throw Error("not the file that was tested");
	return out;
}

if (typeof module !== "undefined")
	module.exports = { patched, sha256, headOf };
