// Hi-res replacements for the stages' sky panoramas.
//
// Each stage's sky is a record in the program's data: 8 blocks of 32 x rows tile map entries,
// 2048 pixels around for the full turn of the camera. As the camera turns, the game streams
// columns of it into tile map 2 (rows 6 on), a 64-column ring, and scrolls the map. To draw a
// replacement picture in its place we need, every frame, which panorama column is where on the
// screen: the map columns the game streamed are matched against the record's own columns (the
// ones that occur once in the panorama), which gives the panorama position of the screen's left
// edge; the rows come from where the tile chip drew each line from. The replacement is then
// drawn across the whole width, so widescreen shows the real panorama to the sides. The records,
// and where the game streams them, are the game's own (game::video_traits).
#include "model1.h"
#include <future>
#include <memory>
#include <thread>

namespace {

// A streamed column's identity: its tiles from the second row down. (Wolf's stage writes over the
// top row of every column it streams, so whole columns never matched his sky's record.)
uint64_t column_hash(const uint16_t *e, int stride, int rows)
{
	e += stride; rows -= 1;
	uint64_t h = 1469598103934665603ull;
	for (int r = 0; r < rows; r++) h = (h ^ e[size_t(r) * stride]) * 1099511628211ull;
	return h;
}

} // namespace

std::vector<std::string> model1::sky_names() const
{
	std::vector<std::string> n;
	for (const auto &r : m_video->skies) n.emplace_back(r.name);
	return n;
}

// Every stage's sky record, read once: the stages' own skies are drawn from these (built with the
// game's palette, see draw_sky) unless a replacement picture is loaded for one.
void model1::init_skies()
{
	if (!m_skies.empty()) return;
	m_skies.reserve(m_video->skies.size());      // stable: the current sky is kept by pointer
	const auto &rom = m_regions.maincpu;
	auto rd16 = [&](uint32_t o) { return o + 1 < rom.size() ? uint16_t(rom[o] | rom[o + 1] << 8) : uint16_t(0); };
	auto rd32 = [&](uint32_t o) { return uint32_t(rd16(o)) | uint32_t(rd16(o + 2)) << 16; };
	for (const auto &rec : m_video->skies) {
		sky_art a;
		a.name = rec.name;
		for (int b = 0; b < 8; b++) {
			uint32_t blk = (rec.rom & ~0xfffffu) + (rd32(rec.rom + 8 + 4 * b) & 0xfffff);
			a.rows = std::max(a.rows, std::min(int(rd32(blk + 4)), 48));
		}
		if (a.rows <= 0) continue;
		a.entries.assign(size_t(256) * a.rows, 0);
		for (int b = 0; b < 8; b++) {
			uint32_t blk = (rec.rom & ~0xfffffu) + (rd32(rec.rom + 8 + 4 * b) & 0xfffff);
			int rows = std::min(int(rd32(blk + 4)), 48), stride = int(rd32(blk + 8));
			for (int y = 0; y < rows; y++)
				for (int x = 0; x < 32; x++)
					a.entries[size_t(y) * 256 + b * 32 + x] = rd16(blk + 12 + 2 * (y * stride + x));
		}
		if (rec.top)                              // the row the game writes over the top one
			for (int b = 0; b < 8; b++) {
				uint32_t blk = (rec.top & ~0xfffffu) + (rd32(rec.top + 8 + 4 * b) & 0xfffff);
				if (rd32(blk + 4) < 1) continue;
				for (int x = 0; x < 32; x++) a.entries[size_t(b) * 32 + x] = rd16(blk + 12 + 2 * x);
			}
		finish_sky(a);
		m_skies.push_back(std::move(a));
	}
}

// A record's panorama, read: where it repeats, its columns that place it, and the palette lines
// and tiles it uses.
void model1::finish_sky(sky_art &a)
{
	// a panorama may repeat (the desert's two halves are the same): placed within one repeat
	a.period = 256;
	while (a.period > 8) {
		const int half = a.period / 2;
		bool same = true;
		for (int y = 0; y < a.rows && same; y++)
			for (int x = 0; x < 256 && same; x++)
				same = a.entries[size_t(y) * 256 + x] == a.entries[size_t(y) * 256 + (x + half) % 256];
		if (!same) break;
		a.period = half;
	}
	// the columns that occur once in a repeat: those place the panorama unambiguously
	std::unordered_map<uint64_t, int> count;
	for (int p = 0; p < a.period; p++) count[column_hash(&a.entries[p], 256, a.rows)]++;
	for (int p = 0; p < a.period; p++) {
		uint64_t hsh = column_hash(&a.entries[p], 256, a.rows);
		if (count[hsh] == 1) a.unique[hsh] = p;
	}
	// the palette lines and tiles it uses, to notice when its colours or pictures change
	for (uint16_t e : a.entries) {
		const int line = (e >> 7) & 0xff;
		if (std::find(a.lines.begin(), a.lines.end(), line) == a.lines.end()) a.lines.push_back(line);
		const uint32_t code = m_tiles.tile_code(e);
		if (std::find(a.codes.begin(), a.codes.end(), code) == a.codes.end()) a.codes.push_back(code);
	}
}

bool model1::add_sky(const std::string &name, std::vector<uint16_t> entries, int rows, int ref_line, std::vector<uint32_t> ref,
					 std::vector<uint32_t> px, int w, int h)
{
	init_skies();
	if (rows <= 0 || rows > 48 || entries.size() != size_t(256) * rows || w <= 0 || h <= 0 || px.size() < size_t(w) * h) return false;
	for (const sky_art &have : m_skies) if (have.name == name) return false;
	sky_art a;
	a.name = name;
	a.rows = rows;
	a.entries = std::move(entries);
	finish_sky(a);
	if (a.unique.size() < 2) return false;           // nothing on it tells where it is (a plain gradient): its tiles are drawn
	a.base_px = px;
	a.px = std::move(px);
	a.w = w;
	a.h = h;
	// A picture that is higher than the tile rows (2048 columns for the full turn): its bottom row is the bottom row of the
	// tiles, and the rest goes above them. Such a picture keeps its shape, so draw_sky does not stretch it (the skies of the
	// 32X courses, GitHub issue 9).
	a.above = std::clamp(int(std::lround(double(h) * 2048 / w)) - rows * 8, 0, 512);
	a.px_gen = ++m_sky_gen_next;
	a.original = false;
	a.identity = false;
	a.ref_line = ref_line;
	// (the pens of its palette block take the colour grade too: a pack backdrop's block need not be the course's first)
	for (size_t k = 0; k < ref.size(); k++) m_grade_sky_pens[size_t(ref_line * 16 + int(k)) & 0x1fff] = true;
	a.ref = std::move(ref);
	if (m_grade_on) regrade_pens();
	// (the art is kept by pointer: none is held yet before the first frame, and none may stay after the vector grows)
	if (m_sky_job.valid()) m_sky_job.wait();
	m_sky_now = m_sky_last = nullptr;
	m_sky_scaled_for = m_sky_job_for = nullptr;
	m_sky_edges_art = nullptr;
	m_skies.push_back(std::move(a));
	return true;
}

void model1::take_pack_skies(const model1 &source)
{
	for (const sky_art &a : source.m_skies)
		if (!a.identity) add_sky(a.name, a.entries, a.rows, a.ref_line, a.ref, a.base_px, a.w, a.h);
}

// add_sky's picture in the game's colours of now. With the palette it goes with, the picture as it
// is. With another (the rain's grey, a fade), once that palette has held still for a few frames
// (the tiles are drawn meanwhile), the picture through the one colour change (3 x 3 and an offset)
// that maps its palette onto the game's best: least squares over the colours the panorama uses.
// The rain's grey of a sky is such a change (extended/vrtools/arcade/weather/rain.py, grey_sky).
bool model1::tint_sky(sky_art &a)
{
	uint64_t sig = 1469598103934665603ull ^ sky_grade_key();   // (a new colour grade builds the picture again)
	for (int line : a.lines)
		for (int i = 0; i < 16; i++) sig = (sig ^ m_pens[(line * 16 + i) & 0x1fff]) * 1099511628211ull;
	if (sig == a.pen_sig && !a.px.empty()) {
		if (a.still < 6 && !m_redrawing) a.still++;
		return a.still >= 6;
	}
	if (m_redrawing) return false;                   // drawing a shown picture again: as it was
	if (sig != a.pending_sig) { a.pending_sig = sig; a.pending_count = 0; }
	// (a sky with `above` is drawn while it waits, sky_small: the first change gives it the new colours at once, and it is
	// scaled when they held still)
	const bool at_once = a.above && a.still >= 6;
	if (++a.pending_count < 6 && !at_once) return false;
	a.still = at_once ? 0 : 6;
	double ata[3][4][4] = {}, atb[3][4] = {};
	bool same = true;
	int n = 0;
	for (int line : a.lines) {
		const int k = line - a.ref_line;
		if (k < 0 || size_t(k + 1) * 16 > a.ref.size()) continue;
		for (int i = 1; i < 16; i++) {
			const uint32_t r = a.ref[size_t(k) * 16 + i] & 0xffffff, g = uint32_t(m_pens[(line * 16 + i) & 0x1fff]) & 0xffffff;
			same &= r == g;
			const double x[4] = { double(r >> 16 & 0xff), double(r >> 8 & 0xff), double(r & 0xff), 1.0 };
			const double y[3] = { double(g >> 16 & 0xff), double(g >> 8 & 0xff), double(g & 0xff) };
			for (int c = 0; c < 3; c++)
				for (int u = 0; u < 4; u++) {
					atb[c][u] += x[u] * y[c];
					for (int v = 0; v < 4; v++) ata[c][u][v] += x[u] * x[v];
				}
			n++;
		}
	}
	if (same || n == 0) a.px = a.base_px;
	else {
		// each channel: (AᵀA + λI) m = Aᵀb + λ m0, m0 the channel itself (a few colours alone do not tie the change down)
		double m[3][4];
		const double lambda = 1e-3 * n * 255.0 * 255.0;
		for (int c = 0; c < 3; c++) {
			double e[4][5];
			for (int u = 0; u < 4; u++) {
				for (int v = 0; v < 4; v++) e[u][v] = ata[c][u][v] + (u == v && u < 3 ? lambda : 0.0);
				e[u][4] = atb[c][u] + (u == c ? lambda : 0.0);
			}
			e[3][3] += 1e-6 * n;
			for (int col = 0; col < 4; col++) {             // Gauss-Jordan with the largest pivot
				int best = col;
				for (int r = col + 1; r < 4; r++) if (std::fabs(e[r][col]) > std::fabs(e[best][col])) best = r;
				std::swap(e[col], e[best]);
				const double d = e[col][col];
				if (std::fabs(d) < 1e-12) continue;
				for (int v = 0; v < 5; v++) e[col][v] /= d;
				for (int r = 0; r < 4; r++) {
					if (r == col) continue;
					const double f = e[r][col];
					for (int v = 0; v < 5; v++) e[r][v] -= f * e[col][v];
				}
			}
			for (int u = 0; u < 4; u++) m[c][u] = e[u][4];
		}
		a.px.resize(a.base_px.size());
		for (size_t i = 0; i < a.base_px.size(); i++) {
			const uint32_t p = a.base_px[i];
			const double x[3] = { double(p >> 16 & 0xff), double(p >> 8 & 0xff), double(p & 0xff) };
			uint32_t o = 0;
			for (int c = 0; c < 3; c++) {
				const double v = m[c][0] * x[0] + m[c][1] * x[1] + m[c][2] * x[2] + m[c][3];
				o |= uint32_t(std::clamp(int(v + 0.5), 0, 255)) << (16 - 8 * c);
			}
			a.px[i] = o;
		}
	}
	grade_sky_rows(a);
	a.pen_sig = sig;
	a.px_gen = ++m_sky_gen_next;
	if (m_sky_scaled_for == &a) m_sky_scaled_for = nullptr;
	if (m_sky_edges_art == &a) m_sky_edges_art = nullptr;
	return !at_once;
}

bool model1::load_sky(const std::string &name, std::vector<uint32_t> px, int w, int h)
{
	init_skies();
	if (w <= 0 || h <= 0 || px.size() < size_t(w) * h) return false;
	for (sky_art &a : m_skies)
		if (a.name == name) {
			if (m_sky_job.valid() && m_sky_job_for == &a) (void)m_sky_job.get();
			if (m_sky_scaled_for == &a) m_sky_scaled_for = nullptr;
			a.px = std::move(px);
			a.w = w;
			a.h = h;
			a.original = false;
			return true;
		}
	return false;
}

// A stage's own sky is drawn from its record with the game's palette and tiles as they are now.
// While either is changing (a fade, a stage loading its tiles) the tile layer is drawn as it is;
// once they have held still for a few frames the panorama is built again.
bool model1::prepare_sky(sky_art &a)
{
	if (!a.original) return a.ref.empty() || tint_sky(a);
	uint64_t sig = 1469598103934665603ull ^ sky_grade_key();   // (a new colour grade builds the picture again)
	for (int line : a.lines)
		for (int i = 0; i < 16; i++) sig = (sig ^ m_pens[(line * 16 + i) & 0x1fff]) * 1099511628211ull;
	for (uint32_t code : a.codes)                    // the tiles' pictures (a stage loads them over frames)
		for (int i = 0; i < 16; i++) sig = (sig ^ m_tiles.char_r(code * 16 + i)) * 1099511628211ull;
	if (sig == a.pen_sig && !a.px.empty()) return true;
	if (m_redrawing && !m_replay_camera_active) return false; // live redraws retain the shown sky
	if (sig != a.pending_sig) { a.pending_sig = sig; a.pending_count = 0; }
	if (++a.pending_count < 6 && !m_replay_camera_active) return false;
	const uint64_t t0 = trace_ns();
	a.w = 2048;
	a.h = a.rows * 8;
	a.px.assign(size_t(a.w) * a.h, 0);
	m_tiles.render_entries(a.entries.data(), 256, a.rows, a.px.data());
	grade_sky_rows(a);
	a.pen_sig = sig;
	if (m_sky_scaled_for == &a) m_sky_scaled_for = nullptr;
	m_work.sky_build++;
	m_work.sky_build_ns += trace_ns() - t0;
	return true;
}

void model1::set_sky_filter(bool smooth)
{
	m_sky_smooth = smooth;
	m_sky_scaled_for = nullptr;                    // scaled again for the next frame
}

// After the sky layer is drawn into m_tile_tmp with m_tile_coord: which sky, and the panorama
// x of the 4:3 picture's left edge.
void model1::find_sky()
{
	m_sky_now = nullptr;
	const int tw = m_tile_tmp.width();
	const uint32_t c0 = m_tile_coord[size_t(SCREEN_H / 2) * tw + m_ext];
	if (c0 == ~0u || (c0 >> 18) != uint32_t(m_video->sky_tile_map)) return;
	const int tx0 = int(c0 & 511);                   // map x at the picture's left edge
	int best_votes = 0, best_base = 0;
	sky_art *best = nullptr;
	for (sky_art &a : m_skies) {
		std::unordered_map<int, int> votes;
		for (int t = 0; t < 64; t++) {
			const int xs = (t * 8 - tx0) & 511;           // where map column t is on the screen
			if (xs > SCREEN_W - 8) continue;              // off screen: may be stale
			uint16_t col[48];
			for (int r = 0; r < a.rows; r++) col[r] = m_tiles.tile_r((m_video->sky_tile_map << 12) | ((m_video->sky_first_row + r) * 64 + t));
			auto it = a.unique.find(column_hash(col, 1, a.rows));
			if (it != a.unique.end()) votes[(it->second * 8 - xs) & (a.period * 8 - 1)]++;
		}
		for (auto &[base, v] : votes)
			if (v > best_votes) { best_votes = v; best = &a; best_base = base; }
	}
	if (best && best->original && !own_sky_panorama()) best_votes = 0;   // (the game's own sky: its tiles now)
	if (best_votes >= 2) {
		m_sky_now = m_sky_last = best;
		m_sky_base = best_base;
		if ((!prepare_sky(*m_sky_now) || !sky_ready(*m_sky_now)) && !m_sky_now->above) m_sky_now = nullptr;   // (above: sky_small)
		m_sky_last_tx0 = tx0;
		return;
	}
	// nothing distinctive in view (open sky): carry on from the last placement by the scroll, as
	// long as the columns on screen are that sky's (not a new stage's, or a screen between)
	if (m_sky_last && m_sky_last->original && !own_sky_panorama()) m_sky_last = nullptr;
	if (m_sky_last) {
		const int d = ((tx0 - m_sky_last_tx0 + 256) & 511) - 256;
		const int base = (m_sky_base + d) & 2047;
		if (!sky_agrees(*m_sky_last, tx0, base)) { m_sky_last = nullptr; return; }
		m_sky_now = (prepare_sky(*m_sky_last) && sky_ready(*m_sky_last)) || m_sky_last->above ? m_sky_last : nullptr;
		m_sky_base = base;
		m_sky_last_tx0 = tx0;
	}
}

// Which stage's sky the map holds now (an index into the records, or -1): from all 64 streamed
// columns, so it needs no drawing and is ready each game frame. For telling a cut between stages
// whose 3D doesn't change at the same moment (the ending's replays) from a camera move.
int model1::sky_identity()
{
	if (m_skies.empty()) init_skies();
	int best = -1, best_n = 0;
	for (size_t k = 0; k < m_skies.size(); k++) {
		const sky_art &a = m_skies[k];
		if (!a.identity) continue;
		int n = 0;
		for (int t = 0; t < 64; t++) {
			uint16_t col[48];
			for (int r = 0; r < a.rows; r++) col[r] = m_tiles.tile_r((m_video->sky_tile_map << 12) | ((m_video->sky_first_row + r) * 64 + t));
			n += a.unique.count(column_hash(col, 1, a.rows)) != 0;
		}
		if (n > best_n) { best_n = n; best = int(k); }
	}
	return best_n >= 4 ? best : -1;
}

// Whether the map's columns on screen are the record's at panorama x `base` (the screen's left).
bool model1::sky_agrees(const sky_art &a, int tx0, int base) const
{
	int checked = 0, same = 0;
	for (int t = 0; t < 64; t++) {
		const int xs = (t * 8 - tx0) & 511;
		if (xs > SCREEN_W - 8 || ((base + xs) & 7)) continue;
		uint16_t col[48];
		for (int r = 0; r < a.rows; r++) col[r] = m_tiles.tile_r((m_video->sky_tile_map << 12) | ((m_video->sky_first_row + r) * 64 + t));
		const int p = ((base + xs) & 2047) / 8;
		checked++;
		same += column_hash(col, 1, a.rows) == column_hash(&a.entries[p], 256, a.rows);
	}
	return checked >= 4 && same * 4 >= checked * 3;
}

// One axis of a resample: each output sample's source pixels and weights. Shrinking averages
// every source pixel the output pixel covers (no shimmer in fine detail); enlarging blends the two
// nearest. `wrap`: the axis is a circle (the panorama's x).
namespace {
struct taps { std::vector<int> first, count; std::vector<float> w; };
enum { TAPS_AREA, TAPS_NEAREST, TAPS_CUBIC };
taps make_taps(int src, int dst, bool wrap, int mode = TAPS_AREA)
{
	taps t;
	t.first.resize(dst); t.count.resize(dst);
	const double k = double(src) / dst;
	auto at = [&](int i) { return float(wrap ? (i % src + src) % src : std::clamp(i, 0, src - 1)); };
	for (int o = 0; o < dst; o++) {
		t.first[o] = int(t.w.size());
		if (mode == TAPS_NEAREST) {                      // the original's pixels, just bigger
			t.w.push_back(1); t.w.push_back(at(int(std::floor((o + 0.5) * k))));
		} else if (mode == TAPS_CUBIC && k <= 1) {       // Catmull-Rom: smooth, edges kept
			const double x = (o + 0.5) * k - 0.5;
			const int i0 = int(std::floor(x));
			const double f = x - i0;
			const double w[4] = {
				((-0.5 * f + 1.0) * f - 0.5) * f, (1.5 * f - 2.5) * f * f + 1.0,
				((-1.5 * f + 2.0) * f + 0.5) * f, (0.5 * f - 0.5) * f * f };
			for (int j = 0; j < 4; j++) { t.w.push_back(float(w[j])); t.w.push_back(at(i0 - 1 + j)); }
		} else if (k > 1) {                              // area: the span [o*k, (o+1)*k)
			const double a = o * k, b = (o + 1) * k;
			for (int i = int(a); i < int(std::ceil(b)); i++) {
				const double cover = std::min(b, i + 1.0) - std::max(a, double(i));
				if (cover <= 0) continue;
				t.w.push_back(float(cover / k));
				t.w.push_back(float(wrap ? (i % src + src) % src : std::min(i, src - 1)));
			}
		} else {                                         // bilinear
			double x = (o + 0.5) * k - 0.5;
			if (!wrap) x = std::clamp(x, 0.0, double(src - 1));
			const int i0 = int(std::floor(x));
			const double f = x - i0;
			const int a0 = wrap ? (i0 % src + src) % src : std::clamp(i0, 0, src - 1);
			const int a1 = wrap ? ((i0 + 1) % src + src) % src : std::clamp(i0 + 1, 0, src - 1);
			t.w.push_back(float(1 - f)); t.w.push_back(float(a0));
			t.w.push_back(float(f)); t.w.push_back(float(a1));
		}
		t.count[o] = (int(t.w.size()) - t.first[o]) / 2;
	}
	return t;
}
}

// A light Gaussian blur (sigma 0.6 pixels; across wraps round, down stops at the edges).
std::vector<uint32_t> model1::soften(const std::vector<uint32_t> &px, int w, int h, const rows_fn &rows)
{
	const float sigma = 0.6f;
	float k[5], sum = 0;
	for (int i = -2; i <= 2; i++) sum += k[i + 2] = std::exp(-0.5f * i * i / (sigma * sigma));
	for (float &v : k) v /= sum;
	auto blur = [&](const std::vector<uint32_t> &in, bool across) {
		std::vector<uint32_t> out(in.size());
		rows(h, [&](int y0, int y1) {
			for (int y = y0; y < y1; y++)
				for (int x = 0; x < w; x++) {
					float r = 0, g = 0, b = 0;
					for (int i = -2; i <= 2; i++) {
						const int xx = across ? ((x + i) % w + w) % w : x, yy = across ? y : std::clamp(y + i, 0, h - 1);
						const uint32_t c = in[size_t(yy) * w + xx];
						r += k[i + 2] * ((c >> 16) & 0xff); g += k[i + 2] * ((c >> 8) & 0xff); b += k[i + 2] * (c & 0xff);
					}
					out[size_t(y) * w + x] = uint32_t(r + 0.5f) << 16 | uint32_t(g + 0.5f) << 8 | uint32_t(b + 0.5f);
				}
		});
		return out;
	};
	return blur(blur(px, true), false);
}

// The replacement resampled to exactly the render scale: 2048 x s by rows x 8 x s, so drawing it
// is copying rows. Made when the stage or the scale changes: on threads of its own, while the
// game goes on (sky_ready).
void model1::scale_sky_px(const sky_art &a, int s, bool smooth, std::vector<uint32_t> &out, const rows_fn &rows)
{
	const int W = 2048 * s, H = (a.rows * 8 + a.above) * s;
	out.assign(size_t(W) * H, 0);
	// the stages' own skies: the pixels as they are (filter off), or softened a touch (the
	// dithering and stair steps blur away) and enlarged with Catmull-Rom; pictures: area / blend
	const int mode = !a.original ? TAPS_AREA : smooth ? TAPS_CUBIC : TAPS_NEAREST;
	const std::vector<uint32_t> *source = &a.px;
	std::vector<uint32_t> soft;
	if (a.original && smooth) {
		soft = soften(a.px, a.w, a.h, rows);
		source = &soft;
	}
	const taps tx = make_taps(a.w, W, true, mode), ty = make_taps(a.h, H, false, mode);
	// across first (to W x a.h, as floats per channel), then down
	std::vector<float> mid(size_t(W) * a.h * 3);
	rows(a.h, [&](int y0, int y1) {
		for (int y = y0; y < y1; y++) {
			const uint32_t *src = &(*source)[size_t(y) * a.w];
			float *d = &mid[size_t(y) * W * 3];
			for (int X = 0; X < W; X++) {
				float r = 0, g = 0, b = 0;
				for (int k = 0; k < tx.count[X]; k++) {
					const float w = tx.w[tx.first[X] + 2 * k];
					const uint32_t c = src[int(tx.w[tx.first[X] + 2 * k + 1])];
					r += w * ((c >> 16) & 0xff); g += w * ((c >> 8) & 0xff); b += w * (c & 0xff);
				}
				d[3 * X] = r; d[3 * X + 1] = g; d[3 * X + 2] = b;
			}
		}
	});
	rows(H, [&](int Y0, int Y1) {
		for (int Y = Y0; Y < Y1; Y++) {
			uint32_t *d = &out[size_t(Y) * W];
			for (int X = 0; X < W; X++) {
				float r = 0, g = 0, b = 0;
				for (int k = 0; k < ty.count[Y]; k++) {
					const float w = ty.w[ty.first[Y] + 2 * k];
					const float *m = &mid[(size_t(ty.w[ty.first[Y] + 2 * k + 1]) * W + X) * 3];
					r += w * m[0]; g += w * m[1]; b += w * m[2];
				}
				auto c8 = [](float v) { return uint32_t(std::clamp(int(v + 0.5f), 0, 255)); };
				d[X] = c8(r) << 16 | c8(g) << 8 | c8(b);
			}
		}
	});
}

// Here and now, on the drawing threads (a picture drawn again that can't wait).
void model1::scale_sky(const sky_art &a)
{
	m_sky_edges_art = nullptr;                      // the edge colours are worked out again
	scale_sky_px(a, m_scale, sky_filter(), m_sky_scaled, [](int n, const std::function<void(int, int)> &f) { parallel_rows(n, f); });
	m_sky_scaled_for = &a;
	m_sky_scaled_s = m_scale;
	m_sky_gen = ++m_sky_gen_next;
}

// Whether the sky is ready at the render scale. A new one (a stage, a scale, the filter) is scaled
// on threads of its own while the game runs on, the stage's tile layer drawn as it is meanwhile, and
// taken from SKY_LEAD game frames after it started (waited for then, if it isn't done: so which
// frames show it doesn't depend on how fast the machine is). Scaling it here and now took 25-35 ms
// at 3x-4x: a picture or two missed at every stage's start.
bool model1::sky_ready(const sky_art &a)
{
	constexpr uint64_t SKY_LEAD = 10;
	if (m_sky_scaled_for == &a && m_sky_scaled_s == m_scale) return true;
	const uint64_t version = a.original || !a.ref.empty() ? a.pen_sig : 0;
	const bool same_job = m_sky_job.valid() && m_sky_job_for == &a && m_sky_job_s == m_scale &&
						  m_sky_job_smooth == sky_filter() && m_sky_job_version == version;
	if (!same_job) {
		if (m_sky_job.valid()) m_sky_job.wait();      // (an old one's, no longer wanted)
		m_sky_job_for = &a; m_sky_job_s = m_scale; m_sky_job_smooth = sky_filter(); m_sky_job_version = version;
		m_sky_job_frame = m_frame;
		m_sky_job_gen = ++m_sky_gen_next;
		if (getenv("M1_DBG_SKY")) fprintf(stderr, "DBG sky job frame %llu art %p s %d smooth %d version %llx\n", (unsigned long long)m_frame, (const void *)&a, m_scale, int(m_sky_smooth), (unsigned long long)version);
		auto art = std::make_shared<sky_art>();
		art->px = a.px; art->w = a.w; art->h = a.h; art->rows = a.rows; art->above = a.above; art->original = a.original;
		const int s = m_scale;
		const bool smooth = sky_filter();
		std::vector<uint32_t> *out = &m_sky_job_px;
		m_sky_job = std::async(std::launch::async, [art, s, smooth, out] {
			const uint64_t t0 = trace_ns();
			// its own threads: the drawing threads' pool takes one caller at a time
			scale_sky_px(*art, s, smooth, *out, [](int n, const std::function<void(int, int)> &f) {
				const int t = std::clamp(int(std::thread::hardware_concurrency()) / 2, 1, 4);
				std::vector<std::thread> th;
				for (int i = 1; i < t; i++) th.emplace_back([&, i] { f(n * i / t, n * (i + 1) / t); });
				f(0, n / t);
				for (auto &x : th) x.join();
			});
			return trace_ns() - t0;
		});
	}
	// the game stopped (paused or in the menu, a new scale or shape chosen): no frames run to wait
	// out, so it's taken as soon as it's done (else the sky stayed black until play went on)
	if (!m_stopped && !m_replay_camera_active && m_frame < m_sky_job_frame + SKY_LEAD) return false;
	m_work.sky_scale_ns += m_sky_job.get();
	m_work.sky_scale++;
	m_sky_scaled.swap(m_sky_job_px);
	m_sky_job_px.clear();
	m_sky_job_px.shrink_to_fit();
	m_sky_edges_art = nullptr;
	m_sky_scaled_for = &a;
	m_sky_scaled_s = m_scale;
	m_sky_gen = m_sky_job_gen;
	return true;
}

bool model1::sky_pending(gpu_image &im) const
{
	if (!m_sky_job.valid() || m_sky_job.wait_for(std::chrono::seconds(0)) != std::future_status::ready) return false;
	const int W = 2048 * m_sky_job_s, H = m_sky_job_px.empty() ? 0 : int(m_sky_job_px.size() / size_t(W));
	if (H == 0) return false;
	im = { m_sky_job_px.data(), W, H, size_t(W), m_sky_job_gen };
	return true;
}

// Over the sky layer's rows, the replacement, across the full width.
void model1::draw_sky(bitmap_rgb32 &bitmap, float sdx, float sdy)
{
	const sky_art &a = *m_sky_now;
	const int s = m_scale, out_w = bitmap.width(), tw = m_tile_tmp.width();
	const bool small = sky_small(a);
	if (!small && (m_sky_scaled_for != &a || m_sky_scaled_s != s)) {   // (not ready: sky_ready said so first)
		const uint64_t t0 = trace_ns();
		scale_sky(a);
		m_work.sky_scale_sync++;
		m_work.sky_scale_ns += trace_ns() - t0;
	}
	const int W = 2048 * s, H = (a.rows * 8 + a.above) * s;
	// the rows: the panorama's row for one line drawn from it, and the rest by the vertical scroll,
	// so the picture's top and bottom carry on over the plain sky and ground around it
	int ref_y = -1, ref_ty = 0;
	for (int y = 0; y < SCREEN_H && ref_y < 0; y++) {
		const uint32_t c = m_tile_coord[size_t(y) * tw + m_ext + SCREEN_W / 2];
		if (c == ~0u || (c >> 18) != uint32_t(m_video->sky_tile_map)) continue;
		const int ty = int((c & 0x3ffff) >> 9) - m_video->sky_first_row * 8;
		if (ty >= 0 && ty < a.rows * 8) { ref_y = y; ref_ty = ty; }
	}
	if (ref_y < 0) return;
	// the picture column at output x 0, and the picture row at output y 0 (smooth motion's shift
	// in arcade pixels, drawn at full resolution)
	const int ox = sky_shift_x(sdx, s), oy = sky_shift_y(sdy, s);
	const bool stretch = sky_stretched() && !a.above;
	const int x_off = (((m_sky_base - (stretch ? 0 : m_ext)) * s + ox) % W + W) % W;
	static const bool log = getenv("M1_LOG_SKY") != nullptr;
	if (log && !m_redrawing) {
		const sky_sample &cs = m_sky_hist[(m_frame - 1) % SKY_HIST];
		fprintf(stderr, "K %.3f base %d dx %.3f x %.3f dy %.3f h %d v %d read %d%d hx %.3f vy %.3f next %d f %llu\n", m_draw_time, m_sky_base, sdx, m_sky_base + sdx, sdy,
				m_tiles.tile_r(0x5002) & 0x1ff, m_tiles.tile_r(0x5006) & 0x3ff, int(m_sky_read_h), int(m_sky_read_v), cs.hx, cs.vy, int(cs.next_h && cs.next_v), (unsigned long long)m_frame);
	}
	const int y_base = (a.above + ref_ty - ref_y) * s + oy;
	// Above and below the panorama (the camera looking up or down past it): its plain top and
	// bottom colours, the commonest along its first and last rows. Repeating those rows instead
	// drew a vertical streak wherever a cloud touched the edge.
	const std::vector<uint32_t> &picture = small ? a.px : m_sky_scaled;
	const int pw = small ? a.w : W, ph = small ? a.h : H;
	if (m_sky_edges_for != &picture || m_sky_edges_s != s || m_sky_edges_art != &a) {
		auto commonest = [&](int row) {
			std::unordered_map<uint32_t, int> n;
			const uint32_t *r = &picture[size_t(row) * pw];
			for (int x = 0; x < pw; x += 4) n[r[x]]++;
			uint32_t best = r[0]; int bn = 0;
			for (auto &[c, k] : n) if (k > bn) { bn = k; best = c; }
			return best;
		};
		m_sky_top_colour = commonest(0);
		m_sky_bottom_colour = commonest(ph - 1);
		m_sky_edges_for = &picture; m_sky_edges_s = s; m_sky_edges_art = &a;
	}
	if (m_parts) { parts_sky(a, x_off, y_base, oy, stretch); return; }   // the GPU copies the rows
	if (small) {
		m_col_src.resize(out_w);
		for (int X = 0; X < out_w; X++) m_col_src[X] = int(((x_off + X) % W + 0.5) * pw / W);
	} else if (stretch) {
		// the 4:3 picture's columns across the width, as the tile layer is stretched in play
		m_col_src.resize(out_w);
		for (int X = 0; X < out_w; X++)
			m_col_src[X] = (x_off + int((X + 0.5f) * SCREEN_W * s / out_w)) % W;
	}
	parallel_rows(SCREEN_H * s, [&](int Y0, int Y1) {
		for (int Yo = Y0; Yo < Y1; Yo++) {
			const int ly = std::clamp(int(std::floor(double(Yo + oy) / s)), 0, SCREEN_H - 1);
			if (m_tile_coord[size_t(ly) * tw + m_ext + SCREEN_W / 2] == ~0u) continue;   // not this layer
			uint32_t *d = &bitmap.pix(Yo);
			const int Y = y_base + Yo;
			if (Y < 0 || Y >= H) {
				std::fill(d, d + out_w, Y < 0 ? m_sky_top_colour : m_sky_bottom_colour);
				continue;
			}
			const uint32_t *src = &picture[(small ? size_t((Y + 0.5) * ph / H) : size_t(Y)) * pw];
			if (small || stretch) {
				for (int X = 0; X < out_w; X++) d[X] = src[m_col_src[X]];
				continue;
			}
			for (int X = 0, x = x_off; X < out_w;) {
				const int n = std::min(out_w - X, W - x);
				memcpy(d + X, src + x, size_t(n) * 4);
				X += n;
				x = 0;
			}
		}
	});
}

bool model1::load_screen(const std::string &name, std::vector<uint32_t> xrgb, int w, int h)
{
	const std::vector<uint32_t> hashes = m_gameplay.screen_hashes ? m_gameplay.screen_hashes(name) : std::vector<uint32_t>{};
	if (hashes.empty() || w <= 0 || h <= 0) return false;
	std::erase_if(m_screens, [&](const screen_art &a) { return a.name == name; });
	m_screens.push_back({ name, std::move(xrgb), w, h });
	m_screen_now = nullptr;
	return true;
}

// The sides of a 4:3 screen in widescreen, from its picture (only its sides are used: the shipped
// ones have nothing in the middle). The game's layer 4 (just drawn into m_tile_tmp) sets the
// brightness: its 8 columns at each edge of the 4:3 picture against the 8 columns of the side
// beside them, so a fade in or out takes the sides with it.
void model1::draw_screen_sides(bitmap_rgb32 &bitmap)
{
	const screen_art &a = *m_screen_now;
	constexpr uint32_t KEY = 0xff000000;
	const double k = double(a.h) / SCREEN_H;                     // picture pixels per arcade pixel
	auto pic_x = [&](double ax) { return std::clamp(int(a.w / 2.0 + (ax - SCREEN_W / 2.0) * k), 0, a.w - 1); };
	auto pic_y = [&](double ay) { return std::clamp(int(ay * k), 0, a.h - 1); };
	// per side, the game's colour over the replacement's at its 8 edge columns
	float gain[2][3];
	for (int side = 0; side < 2; side++) {
		double game[3] = {}, pic[3] = {};
		int n = 0;
		for (int y = 0; y < SCREEN_H; y += 2)
			for (int i = 0; i < 8; i++) {
				const int ax = side ? SCREEN_W - 1 - i : i;
				const uint32_t g = m_tile_tmp.pix(y, m_ext + ax);
				if (g == KEY) continue;
				const double px = side ? SCREEN_W + i + 0.5 : -1 - i + 0.5;
				const uint32_t p = a.px[size_t(pic_y(y + 0.5)) * a.w + pic_x(px)];
				for (int c = 0; c < 3; c++) {
					game[c] += (g >> (16 - 8 * c)) & 0xff;
					pic[c] += (p >> (16 - 8 * c)) & 0xff;
				}
				n++;
			}
		for (int c = 0; c < 3; c++) {
			float r = pic[c] > 0 ? float(game[c] / pic[c]) : 1.0f;
			if (std::fabs(r - 1.0f) < 0.08f) r = 1.0f;           // not fading: as it is
			gain[side][c] = std::clamp(r, 0.0f, 2.0f);
		}
		// A fade takes the colours down (or up) together. Far apart, the backdrop isn't the picture's
		// yet: the select's first frame from the title has it all one blue, its palette not set, under
		// the game's black. Black sides, as the picture.
		float lo = 2, hi = 0;
		for (int c = 0; c < 3; c++)
			if (n && pic[c] / n >= 16) { lo = std::min(lo, gain[side][c]); hi = std::max(hi, gain[side][c]); }
		if (hi - lo > 0.5f)
			gain[side][0] = gain[side][1] = gain[side][2] = 0.0f;
	}
	const int s = m_scale, left = m_ext * s, right = (m_ext + SCREEN_W) * s, out_w = bitmap.width();
	if (&bitmap == &m_sides) {                     // (the GPU's copy: painted again only when it changes)
		if (m_sides_art == &a && !memcmp(m_sides_gain, gain, sizeof m_sides_gain)) return;
		m_sides_art = &a;
		memcpy(m_sides_gain, gain, sizeof m_sides_gain);
		m_sides_gen++;
	}
	parallel_rows(SCREEN_H * s, [&](int Y0, int Y1) {
		for (int Y = Y0; Y < Y1; Y++) {
			const uint32_t *row = &a.px[size_t(pic_y((Y + 0.5) / s)) * a.w];
			uint32_t *d = &bitmap.pix(Y);
			for (int X = 0; X < out_w; X++) {
				if (X == left) X = right;
				if (X >= out_w) break;
				const uint32_t p = row[pic_x((X + 0.5) / s - m_ext)];
				const float *g = gain[X >= right];
				uint32_t o = 0;
				for (int c = 0; c < 3; c++)
					o |= uint32_t(std::min(255.0f, ((p >> (16 - 8 * c)) & 0xff) * g[c] + 0.5f)) << (16 - 8 * c);
				d[X] = o;
			}
		}
	});
}

// The colour grade (model1.h, set_colour_grade; docs/STUDY-SKY.md, part 2). The matrix is the saturation times the game's
// grade. The saturation keeps the Rec. 709 luma of a colour: S = L + s (I - L).
void model1::rebuild_grade()
{
	const float s = float(m_saturation) / 100.0f;
	static constexpr float W[3] = { 0.2126f, 0.7152f, 0.0722f };
	float S[9];
	for (int r = 0; r < 3; r++)
		for (int c = 0; c < 3; c++) S[r * 3 + c] = W[c] * (1.0f - s) + (r == c ? s : 0.0f);
	float M[9];
	for (int r = 0; r < 3; r++)
		for (int c = 0; c < 3; c++) {
			M[r * 3 + c] = 0;
			for (int k = 0; k < 3; k++) M[r * 3 + c] += S[r * 3 + k] * m_grade.m[k * 3 + c];
		}
	bool identity = true;
	for (int k = 0; k < 9; k++) identity &= std::fabs(M[k] - (k % 4 == 0 ? 1.0f : 0.0f)) < 1e-4f;
	m_grade_horizon = m_grade.horizon;
	for (float h : m_grade_horizon) identity &= std::fabs(h - 1.0f) < 1e-4f;
	identity &= m_grade.stars <= 0;
	for (float f : m_grade.sky) identity &= std::fabs(f - 1.0f) < 1e-4f;
	for (int k = 0; k < 9; k++)                       // the 3D
		for (int v = 0; v < 256; v++) m_grade_t[k][v] = int32_t(std::lround(M[k] * float(v) * 256.0f));
	for (int r = 0; r < 3; r++)                       // the backdrop pens: M with each row times the sky factor
		for (int c = 0; c < 3; c++) M[r * 3 + c] *= m_grade.sky[size_t(r)];
	for (int k = 0; k < 9; k++)
		for (int v = 0; v < 256; v++) m_grade_sky_t[k][v] = int32_t(std::lround(M[k] * float(v) * 256.0f));
	// the inverse of that matrix (the stars test the sky colour before the grade); the identity when it has none
	const float det = M[0] * (M[4] * M[8] - M[5] * M[7]) - M[1] * (M[3] * M[8] - M[5] * M[6]) + M[2] * (M[3] * M[7] - M[4] * M[6]);
	if (std::fabs(det) > 1e-6f)
		m_grade_inverse = { (M[4] * M[8] - M[5] * M[7]) / det, (M[2] * M[7] - M[1] * M[8]) / det, (M[1] * M[5] - M[2] * M[4]) / det,
			(M[5] * M[6] - M[3] * M[8]) / det, (M[0] * M[8] - M[2] * M[6]) / det, (M[2] * M[3] - M[0] * M[5]) / det,
			(M[3] * M[7] - M[4] * M[6]) / det, (M[1] * M[6] - M[0] * M[7]) / det, (M[0] * M[4] - M[1] * M[3]) / det };
	else m_grade_inverse = { 1, 0, 0, 0, 1, 0, 0, 0, 1 };
	m_grade_on = !identity;
	++m_grade_gen;
	regrade_pens();
	m_sky_scaled_for = nullptr;
}

void model1::regrade_pens()
{
	for (int at = 0; at < 0x2000; at++)
		if (m_grade_sky_pens[size_t(at)] || (m_video && unsigned(at - m_video->grade_pen_first) < unsigned(m_video->grade_pen_count)))
			model1_paletteram_w(offs_t(at), m_paletteram16[at], 0xffff);
}

void model1::grade_sky_rows(sky_art &a) const
{
	if (!m_grade_on || !m_grade_scene || a.h <= 1 || a.px.size() < size_t(a.w) * a.h) return;
	const auto &h = m_grade_horizon;
	if (!(h[0] == 1.0f && h[1] == 1.0f && h[2] == 1.0f)) {
		for (int y = 0; y < a.h; y++) {
			const float t = float(y) / float(a.h - 1), w = t * t;   // 0 at the top row (it meets the flat sky colour), 1 at the bottom
			int f[3];
			for (int c = 0; c < 3; c++) f[c] = int(std::lround((1.0f + (h[c] - 1.0f) * w) * 256.0f));
			uint32_t *row = a.px.data() + size_t(y) * a.w;
			for (int x = 0; x < a.w; x++) {
				const uint32_t p = row[x];
				uint32_t o = p & 0xff000000u;
				for (int c = 0; c < 3; c++)
					o |= uint32_t(std::min(255, int((p >> (16 - 8 * c) & 0xff) * f[c] >> 8))) << (16 - 8 * c);
				row[x] = o;
			}
		}
	}

	// The night skybox (a grade with stars, docs/STUDY-NIGHT.md): each pixel of blue sky (its colour before the grade has
	// blue well above red and green: not a cloud, a hill, a building or the sea) becomes a night sky, a gradient from
	// near black at the top to a dim blue at the bottom, with stars and a moon. A pixel between sky and land mixes the
	// two. The clouds and the land keep the night grade.
	if (m_grade.stars <= 0) return;
	const auto &v = m_grade_inverse;
	std::vector<float> mask(size_t(a.w) * a.h);
	for (size_t i = 0; i < mask.size(); i++) {
		const uint32_t p = a.px[i];
		const float r = float(p >> 16 & 0xff), g = float(p >> 8 & 0xff), b = float(p & 0xff);
		const float r0 = v[0] * r + v[1] * g + v[2] * b, g0 = v[3] * r + v[4] * g + v[5] * b, b0 = v[6] * r + v[7] * g + v[8] * b;
		mask[i] = std::clamp((b0 - std::max(r0, g0) - 16.0f) / 48.0f, 0.0f, 1.0f);
	}
	static constexpr float TOP[3] = { 3, 5, 16 }, BOTTOM[3] = { 22, 30, 62 };
	for (int y = 0; y < a.h; y++) {
		const float t = float(y) / float(a.h - 1), u = t * t;
		float night[3];
		for (int c = 0; c < 3; c++) night[c] = TOP[c] + (BOTTOM[c] - TOP[c]) * u;
		for (int x = 0; x < a.w; x++) {
			const size_t i = size_t(y) * a.w + x;
			if (mask[i] <= 0) continue;
			const uint32_t p = a.px[i];
			uint32_t o = p & 0xff000000u;
			for (int c = 0; c < 3; c++) {
				const float old = float(p >> (16 - 8 * c) & 0xff);
				o |= uint32_t(std::lround(old + (night[c] - old) * mask[i])) << (16 - 8 * c);
			}
			a.px[i] = o;
		}
	}
	// a star is one pixel of the game's sky (2048 of them across the panorama), so a wide picture has wide stars, which
	// the scale of the drawing (area filter) keeps. Each place has its star or none by a hash of the place, so the stars
	// stay still. One star in 16 is twice as wide. They fade to the bottom of the band.
	const uint32_t share = uint32_t(std::clamp(m_grade.stars, 0.0f, 1.0f) * 65536.0f);
	const int n = std::max(1, int(std::lround(float(a.w) / 2048.0f)));
	const int last = a.h * 3 / 4;
	const auto put = [&](int x, int y, float add_r, float add_g, float add_b, float k) {
		if (x < 0 || x >= a.w || y < 0 || y >= a.h) return;
		const size_t i = size_t(y) * a.w + x;
		const float m = mask[i] * k;
		if (m <= 0) return;
		const uint32_t p = a.px[i];
		a.px[i] = (p & 0xff000000u) | uint32_t(std::min(255.0f, float(p >> 16 & 0xff) + add_r * m)) << 16 |
			uint32_t(std::min(255.0f, float(p >> 8 & 0xff) + add_g * m)) << 8 | uint32_t(std::min(255.0f, float(p & 0xff) + add_b * m));
	};
	for (int cy = 0; (cy + 2) * n <= last; cy++)
		for (int cx = 0; (cx + 2) * n <= a.w; cx++) {
			uint32_t k = uint32_t(cx) * 0x9e3779b1u ^ uint32_t(cy) * 0x85ebca77u;
			k ^= k >> 15; k *= 0x2c1b3c6du; k ^= k >> 12;
			if ((k & 0xffff) >= share) continue;
			const float level = float(96 + (k >> 16 & 0x9f)) * (1.0f - 0.7f * float(cy * n) / float(last));
			const int size = (k >> 28) == 0 ? 2 * n : n;
			for (int y = 0; y < size; y++)
				for (int x = 0; x < size; x++) put(cx * n + x, cy * n + y, level, level, level + 16, 1.0f);
		}
	// The moon: one large full moon in the panorama, with dark seas and a halo (GitHub issue 7). The shadows of the ray
	// tracer come from it (moon_light in model1_video.cpp).
	const float mx = MOON_COLUMN / 2048.0f * float(a.w), my = 0.24f * float(a.h), radius = 15.0f * float(n);
	// (In widescreen the game's own skies are stretched: the moon is narrower on the panorama then, and round on the screen.)
	const float wide = sky_stretched() && !a.above ? float(SCREEN_W + 2 * m_ext) / float(SCREEN_W) : 1.0f;
	// The moon shines through the clouds, not through the land: a cloud has blue sky below it in its column.
	const auto moon_at = [&](int x, int y, float r, float g, float b, float k) {
		if (x < 0 || x >= a.w || y < 0 || y >= a.h) return;
		int low = a.h - 1;
		while (low > y && mask[size_t(low) * a.w + x] < 0.5f) low--;
		const float m = std::max(mask[size_t(y) * a.w + x], low > y ? 0.6f : 0.0f) * k;
		uint32_t &p = a.px[size_t(y) * a.w + x];
		p = (p & 0xff000000u) | uint32_t(std::min(255.0f, float(p >> 16 & 0xff) + r * m)) << 16 |
			uint32_t(std::min(255.0f, float(p >> 8 & 0xff) + g * m)) << 8 | uint32_t(std::min(255.0f, float(p & 0xff) + b * m));
	};
	static constexpr float SEAS[][4] = { { -0.35f, -0.35f, 0.34f, 0.24f }, { 0.22f, -0.40f, 0.26f, 0.20f }, { 0.42f, -0.05f, 0.24f, 0.22f },
		{ -0.48f, 0.12f, 0.30f, 0.20f }, { -0.10f, 0.42f, 0.22f, 0.14f }, { 0.68f, -0.32f, 0.12f, 0.18f } };   // x, y, size, depth
	for (int y = int(my - 3 * radius); y <= int(my + 3 * radius); y++)
		for (int x = int(mx - 3 * radius); x <= int(mx + 3 * radius); x++) {
			const float dx = (float(x) + 0.5f - mx) * wide / radius, dy = (float(y) + 0.5f - my) / radius, d = std::hypot(dx, dy);
			if (d < 1.0f) {
				float light = 1.0f - 0.12f * d * d;
				for (const auto &sea : SEAS) {
					const float e = std::hypot(dx - sea[0], dy - sea[1]) / sea[2];
					if (e < 1.0f) light -= sea[3] * std::min(1.0f, (1.0f - e) * 2.5f);
				}
				moon_at(x, y, 238 * light, 234 * light, 212 * light, std::clamp((1.0f - d) * radius, 0.0f, 1.0f));
			}
			else if (d < 3.0f) moon_at(x, y, 34, 38, 52, (3.0f - d) / 2.0f * (3.0f - d) / 2.0f);
		}
}
