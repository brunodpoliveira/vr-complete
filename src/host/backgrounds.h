// Hi-res stage skies: <dir>/stage_<name>.png or .jpg (the names of the background export), loaded
// at their full size and handed to the machine. A game's other pictures use load_picture too
// (Virtua Fighter's: src/games/vf/art.h).
#pragma once
#include "../machine/model1.h"
#include "../../third_party/stb/stb_image.h"
#include <array>
#include <cstdio>
#include <cstring>
#include <filesystem>
#include <string>
#include <vector>

// <path> as 0RGB pixels; false if it isn't there or isn't a picture
inline bool load_picture(const std::string &path, std::vector<uint32_t> &xrgb, int &w, int &h)
{
	int comp = 0;
	unsigned char *px = stbi_load(path.c_str(), &w, &h, &comp, 4);
	if (!px) return false;
	xrgb.assign(size_t(w) * h, 0);
	for (size_t i = 0; i < xrgb.size(); i++)
		xrgb[i] = uint32_t(px[4 * i]) << 16 | uint32_t(px[4 * i + 1]) << 8 | px[4 * i + 2];
	stbi_image_free(px);
	return true;
}

// The first of <dir>/<name>.png, .jpg, .jpeg there is, handed to `use`; how many it took (0 or 1)
template <class F>
int load_background(const std::string &dir, const std::string &name, F use)
{
	for (const char *ext : { ".png", ".jpg", ".jpeg" }) {
		const std::string path = dir + "/" + name + ext;
		std::vector<uint32_t> xrgb;
		int w = 0, h = 0;
		if (!load_picture(path, xrgb, w, h)) continue;
		if (!use(std::move(xrgb), w, h)) return 0;
		fprintf(stderr, "background: %s (%dx%d)\n", path.c_str(), w, h);
		return 1;
	}
	return 0;
}

// Returns how many were found.
inline int load_backgrounds(model1 &m, const std::string &dir)
{
	int n = 0;
	for (const std::string &name : m.sky_names())
		n += load_background(dir, "stage_" + name, [&](std::vector<uint32_t> xrgb, int w, int h) {
			return m.load_sky(name, std::move(xrgb), w, h);
		});
	return n;
}

// A course pack's backdrops (report 20 of docs/ROADMAP.md). The pack's builder puts each converted
// course's panorama in the program as an image with the tag "VRBG" before its directory
// (extended/vrtools/arcade/backdrop.py, encode_panorama: ten window pointers, the second to the
// palette block, the last eight to the panorama's eight blocks of 32 columns), and writes the band
// as one picture beside the set: <pack>/backdrops/<SHA-1 of the tile map>.png (tencourse.py,
// write_backdrops). The tile map's 4-bit tiles in 16-colour palettes made the pictures blotchy;
// the picture is drawn in their place above 1x (model1::add_sky).
namespace pack_backdrops {

// SHA-1 (FIPS 180-1) as 40 hex digits: the builder names each picture by its tile map's.
inline std::string sha1_hex(const uint8_t *data, size_t n)
{
	uint32_t h[5] = { 0x67452301, 0xEFCDAB89, 0x98BADCFE, 0x10325476, 0xC3D2E1F0 };
	std::vector<uint8_t> m(data, data + n);
	m.push_back(0x80);
	while (m.size() % 64 != 56) m.push_back(0);
	for (int i = 7; i >= 0; i--) m.push_back(uint8_t(uint64_t(n) * 8 >> (8 * i)));
	auto rol = [](uint32_t v, int k) { return v << k | v >> (32 - k); };
	for (size_t at = 0; at < m.size(); at += 64) {
		uint32_t w[80];
		for (int i = 0; i < 16; i++) w[i] = uint32_t(m[at + 4 * i]) << 24 | m[at + 4 * i + 1] << 16 | m[at + 4 * i + 2] << 8 | m[at + 4 * i + 3];
		for (int i = 16; i < 80; i++) w[i] = rol(w[i - 3] ^ w[i - 8] ^ w[i - 14] ^ w[i - 16], 1);
		uint32_t a = h[0], b = h[1], c = h[2], d = h[3], e = h[4];
		for (int i = 0; i < 80; i++) {
			const uint32_t f = i < 20 ? (b & c) | (~b & d) : i < 40 ? b ^ c ^ d : i < 60 ? (b & c) | (b & d) | (c & d) : b ^ c ^ d;
			const uint32_t k = i < 20 ? 0x5A827999 : i < 40 ? 0x6ED9EBA1 : i < 60 ? 0x8F1BBCDC : 0xCA62C1D6;
			const uint32_t t = rol(a, 5) + f + e + k + w[i];
			e = d; d = c; c = rol(b, 30); b = a; a = t;
		}
		h[0] += a; h[1] += b; h[2] += c; h[3] += d; h[4] += e;
	}
	std::string out;
	char buf[9];
	for (uint32_t v : h) { snprintf(buf, sizeof buf, "%08x", v); out += buf; }
	return out;
}

struct panorama
{
	std::string key;                  // the SHA-1 of the tile map (rows x 256 entries, little-endian words, row by row)
	int rows = 0;
	std::vector<uint16_t> entries;
	int ref_line = 0;                 // the palette block: its first line and its colours as the board shows them
	std::vector<uint32_t> ref;
};

// Each "VRBG" image in the program whose directory, palette block and eight panorama blocks read
// as the builder writes them. Pointers are window addresses; the image's own is its directory's
// first pointer less 44 (the tag and the ten pointers come first), so every place is found from
// the tag's place in the ROM.
inline std::vector<panorama> find(const std::vector<uint8_t> &rom)
{
	std::vector<panorama> out;
	const size_t size = rom.size();
	auto rd16 = [&](size_t o) { return o + 1 < size ? uint16_t(rom[o] | rom[o + 1] << 8) : uint16_t(0); };
	auto rd32 = [&](size_t o) { return uint32_t(rd16(o)) | uint32_t(rd16(o + 2)) << 16; };
	for (size_t o = 0; o + 48 <= size; o += 2) {
		if (memcmp(&rom[o], "VRBG", 4)) continue;
		const uint32_t window = rd32(o + 4) - 44;
		if (window < 0x100000 || window >= 0x200000) continue;
		auto at = [&](uint32_t ptr, size_t bytes, size_t &place) {
			if (ptr < window || ptr >= 0x200000) return false;
			place = o + (ptr - window);
			return place + bytes <= size;
		};
		panorama p;
		size_t blk[8], pal = 0;
		bool ok = at(rd32(o + 8), 8, pal);
		for (int b = 0; b < 8 && ok; b++) {
			ok = at(rd32(o + 12 + 4 * b), 12, blk[b]) && rd16(blk[b]) == 0 && rd16(blk[b] + 2) == 1 && rd32(blk[b] + 8) == 32;
			const int rows = ok ? int(rd32(blk[b] + 4)) : 0;
			ok = ok && rows > 0 && rows <= 48 && (b == 0 || rows == p.rows) && blk[b] + 12 + size_t(rows) * 64 <= size;
			p.rows = rows;
		}
		const uint32_t dst = ok ? rd32(pal) : 0, colours = ok ? rd32(pal + 4) : 0;
		if (!ok || dst < 0x900000 || dst >= 0x904000 || (dst & 31) || colours == 0 || colours > 2048 || pal + 8 + 2 * colours > size) continue;
		p.entries.resize(size_t(256) * p.rows);
		std::vector<uint8_t> bytes(p.entries.size() * 2);
		for (int y = 0; y < p.rows; y++)
			for (int b = 0; b < 8; b++)
				for (int x = 0; x < 32; x++) {
					const size_t i = size_t(y) * 256 + b * 32 + x;
					p.entries[i] = rd16(blk[b] + 12 + 2 * (size_t(y) * 32 + x));
					bytes[2 * i] = uint8_t(p.entries[i]);
					bytes[2 * i + 1] = uint8_t(p.entries[i] >> 8);
				}
		p.key = sha1_hex(bytes.data(), bytes.size());
		p.ref_line = int((dst - 0x900000) / 32);
		for (uint32_t k = 0; k < colours; k++) {      // as the board shows them (model1_paletteram_w)
			const uint16_t v = rd16(pal + 8 + 2 * k);
			auto c8 = [&](int c) { const int x = (c << 3) | (c >> 2); return uint32_t(v & 0x8000 ? x : x >> 1); };
			p.ref.push_back(c8(v & 31) << 16 | c8(v >> 5 & 31) << 8 | c8(v >> 10 & 31));
		}
		out.push_back(std::move(p));
	}
	return out;
}

// The pictures of `folder` (a pack's backdrops folder) for the panoramas of the machine's program,
// handed to the machine. Returns how many it took.
inline int load(model1 &m, const std::string &folder)
{
	std::error_code ec;
	if (folder.empty() || !std::filesystem::is_directory(folder, ec)) return 0;
	int n = 0;
	for (panorama &p : find(m.program_rom()))
		n += load_background(folder, p.key, [&](std::vector<uint32_t> xrgb, int w, int h) {
			return m.add_sky(p.key, std::move(p.entries), p.rows, p.ref_line, std::move(p.ref), std::move(xrgb), w, h);
		});
	return n;
}

} // namespace pack_backdrops
