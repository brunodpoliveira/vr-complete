#pragma once

// The drawing order of the flat faces of a 32X course (vr-complete, GitHub issues 11 and 12).
//
// The program draws the faces from the farthest to the nearest, one sort depth for each face. The faces of a 32X course have
// the sort rules of the 32X game (model1::flat_face_depth), and these rules put some faces in a wrong order: an arrow sign
// behind a hill shows through the hill (its rule sorts the hill 24 units farther), a fence shows through a wall, and a car
// shows through the deck of a bridge.
//
// `order_faces` keeps the order of the rules, and changes it only where one face truly hides another: the two overlap on the
// screen, and in the whole overlap one is nearer. Faces that lie on each other (a line on its road) or go through each other
// keep the order of the rules. The distance between two faces is measured at a right angle to them, not along the view: on a
// road that is seen from a low angle, a line 0.02 units under the road is some units farther along the view.

#include <algorithm>
#include <cmath>
#include <cstdint>
#include <functional>
#include <limits>
#include <queue>
#include <vector>

namespace face_order {

struct face {
	float z[4];                  // the depths of the corners in view space
	float sx[4], sy[4];          // the corners on the screen
	bool flat = false;           // a face of a 32X course with a sort rule
	bool lies = false;           // a shadow: it lies on the face below it
	uint32_t object = 0;         // the object of the game that the face is a part of, when its parts may change places: a gate or a
	                             // sign, not a car. 0: none
	uint32_t index = 0;          // the caller's
	// made here
	float x0 = 0, x1 = 0, y0 = 0, y1 = 0, z0 = 0, z1 = 0;
	float px = 0, py = 0, pw = 0;   // 1/z = px * sx + py * sy + pw over the face, from the least squares of its corners
	float twist = 0;             // the largest error of that plane at a corner, as a depth
	float tilt = 0;              // (depth * the plane - 1) / tilt: the distance of a point from the plane, in units
	bool plane = false;
};

// How the view puts a point on the screen: sx = cx + x / z * fx, sy = cy + y / z * fy.
struct lens { float cx = 0, cy = 0, fx = 1, fy = 1; };

constexpr float MARGIN = 0.3f;       // (units, along the view) a face that is nearer by less than this hides nothing
constexpr float MARGIN_FAR = 0.002f; // ... and this share of the depth
constexpr float LIFT = 0.25f;        // (units, at a right angle) closer than this: the two faces lie on each other
constexpr float LIFT_SHADOW = 2.0f;  // ... and a shadow lies on each face that is closer than this. (A car under a bridge: its shadow is
                                     // farther than the bridge, and the car comes after its shadow. So the shadow must go first too.)
constexpr float LEAST_PIXELS = 0.5f; // an overlap with a smaller area does not count

inline void prepare(face &f, const lens &l)
{
	f.x0 = *std::min_element(f.sx, f.sx + 4); f.x1 = *std::max_element(f.sx, f.sx + 4);
	f.y0 = *std::min_element(f.sy, f.sy + 4); f.y1 = *std::max_element(f.sy, f.sy + 4);
	f.z0 = *std::min_element(f.z, f.z + 4); f.z1 = *std::max_element(f.z, f.z + 4);
	f.plane = false;
	if (!(f.z0 > 1e-3f) || !std::isfinite(f.z1) || !std::isfinite(f.x0 + f.x1 + f.y0 + f.y1)) return;
	// The plane of 1/z on the screen, about the middle of the corners (the normal equations of four points).
	double mx = 0, my = 0, mw = 0;
	for (int k = 0; k < 4; k++) { mx += f.sx[k]; my += f.sy[k]; mw += 1.0 / f.z[k]; }
	mx /= 4; my /= 4; mw /= 4;
	double xx = 0, xy = 0, yy = 0, xw = 0, yw = 0;
	for (int k = 0; k < 4; k++) {
		const double u = f.sx[k] - mx, v = f.sy[k] - my, w = 1.0 / f.z[k] - mw;
		xx += u * u; xy += u * v; yy += v * v; xw += u * w; yw += v * w;
	}
	const double det = xx * yy - xy * xy;
	if (!(det > 1e-6 * (xx + yy) * (xx + yy)) || det < 1e-4) return;   // (seen from its edge)
	const double a = (xw * yy - yw * xy) / det, b = (yw * xx - xw * xy) / det;
	f.px = float(a); f.py = float(b); f.pw = float(mw - a * mx - b * my);
	const double tx = a * l.fx, ty = b * l.fy, tz = mw + a * (l.cx - mx) + b * (l.cy - my);
	f.tilt = float(std::sqrt(tx * tx + ty * ty + tz * tz));
	if (!(f.tilt > 0)) return;
	f.twist = 0;
	for (int k = 0; k < 4; k++) {
		const double w = a * (f.sx[k] - mx) + b * (f.sy[k] - my) + mw;
		if (!(w > 1e-7)) return;
		f.twist = std::max(f.twist, float(std::fabs(1.0 / w - f.z[k])));
	}
	f.plane = true;
}

struct corner { float x, y; };

// The overlap of the two faces on the screen (their outlines are convex; a face that is not gives an empty overlap).
inline int overlap(const face &a, const face &b, corner (&out)[12])
{
	const auto outline = [](const face &f, corner (&c)[4]) {
		float area = 0;
		for (int k = 0; k < 4; k++) c[k] = {f.sx[k], f.sy[k]};
		for (int k = 0; k < 4; k++) area += c[k].x * c[(k + 1) & 3].y - c[(k + 1) & 3].x * c[k].y;
		if (area < 0) std::swap(c[1], c[3]);
		for (int k = 0; k < 4; k++) {
			const corner &p = c[k], &q = c[(k + 1) & 3], &r = c[(k + 2) & 3];
			if ((q.x - p.x) * (r.y - q.y) - (q.y - p.y) * (r.x - q.x) < -1e-2f * std::fabs(area)) return false;
		}
		return std::fabs(area) > 2 * LEAST_PIXELS;
	};
	corner ca[4], cb[4];
	if (!outline(a, ca) || !outline(b, cb)) return 0;
	corner poly[12], next[12];
	int n = 4;
	std::copy(ca, ca + 4, poly);
	for (int e = 0; e < 4 && n; e++) {
		const corner &p = cb[e], &q = cb[(e + 1) & 3];
		const float ex = q.x - p.x, ey = q.y - p.y;
		if (ex * ex + ey * ey < 1e-12f) continue;
		int m = 0;
		for (int k = 0; k < n; k++) {
			const corner &u = poly[k], &v = poly[(k + 1) % n];
			const float du = ex * (u.y - p.y) - ey * (u.x - p.x), dv = ex * (v.y - p.y) - ey * (v.x - p.x);
			if (du >= 0 && m < 12) next[m++] = u;
			if (((du > 0 && dv < 0) || (du < 0 && dv > 0)) && m < 12) {
				const float t = du / (du - dv);
				next[m++] = {u.x + t * (v.x - u.x), u.y + t * (v.y - u.y)};
			}
		}
		n = m;
		std::copy(next, next + n, poly);
	}
	if (n < 3) return 0;
	float area = 0;
	for (int k = 0; k < n; k++) area += poly[k].x * poly[(k + 1) % n].y - poly[(k + 1) % n].x * poly[k].y;
	if (std::fabs(area) < 2 * LEAST_PIXELS) return 0;
	std::copy(poly, poly + n, out);
	return n;
}

enum relation { APART, KEEP, A_NEARER, B_NEARER };

// Which of two faces hides the other. KEEP: they overlap, and neither is nearer in the whole overlap.
inline relation compare(const face &a, const face &b)
{
	corner c[12];
	const int n = overlap(a, b, c);
	if (!n) return APART;
	if (!a.plane || !b.plane) return KEEP;
	float least = std::numeric_limits<float>::max(), most = -least, depth = 0, off_a = 0, off_b = 0;
	for (int k = 0; k < n; k++) {
		const float wa = a.px * c[k].x + a.py * c[k].y + a.pw, wb = b.px * c[k].x + b.py * c[k].y + b.pw;
		if (!(wa > 1e-7f) || !(wb > 1e-7f)) return KEEP;
		const float za = std::clamp(1 / wa, a.z0, a.z1), zb = std::clamp(1 / wb, b.z0, b.z1);
		least = std::min(least, zb - za); most = std::max(most, zb - za);
		depth = std::max(depth, std::min(za, zb));
		off_a = std::max(off_a, std::fabs(zb * wa - 1)); off_b = std::max(off_b, std::fabs(za * wb - 1));
	}
	const float lift = a.lies || b.lies ? LIFT_SHADOW : LIFT;
	if (off_a < lift * a.tilt || off_b < lift * b.tilt) return KEEP;   // (one lies on the other)
	const float margin = MARGIN + MARGIN_FAR * depth + a.twist + b.twist;
	// (the corners of the overlap can touch, as a fence that starts at a wall: only the far side of the overlap must be clear)
	if (most > margin && least > -0.1f * MARGIN) return A_NEARER;
	if (least < -margin && most < 0.1f * MARGIN) return B_NEARER;
	return KEEP;
}

// A quick test: false when `a` is nearer than `b` at no place of the box that the two share. (The difference of two planes of
// 1/z has its largest value at a corner of the box.)
inline bool can_be_nearer(const face &a, const face &b)
{
	if (!a.plane || !b.plane) return false;
	const float px = a.px - b.px, py = a.py - b.py;
	const float x = px > 0 ? std::min(a.x1, b.x1) : std::max(a.x0, b.x0), y = py > 0 ? std::min(a.y1, b.y1) : std::max(a.y0, b.y0);
	return px * x + py * y + (a.pw - b.pw) > 0;
}

// Puts `faces` (from the first drawn to the last) in the corrected order. False: the order was right and did not change.
//
// Two steps, for speed. First it finds the pairs in a wrong order. Only the faces between the two faces of such a pair can
// have to move, so the second step makes the new order for these parts of the list only.
// Two faces that the order of the game decides: neither has a sort rule, and they are not parts of one gate or sign. (The START
// gate of the arcade is higher and wider on a 32X course, and a leaning strip of its banner came over the letters before it.)
inline bool of_the_game(const face &a, const face &b) { return !a.flat && !b.flat && !(a.object && a.object == b.object); }

inline bool order_faces(std::vector<face> &faces, const lens &view)
{
	const int count = int(faces.size());
	bool any = false;
	for (const face &f : faces) any |= f.flat;
	if (!any || count < 2) return false;
	float x0 = std::numeric_limits<float>::max(), y0 = x0, x1 = -x0, y1 = -x0;
	for (face &f : faces) {
		prepare(f, view);
		if (!std::isfinite(f.x0 + f.x1 + f.y0 + f.y1)) return false;
		x0 = std::min(x0, f.x0); x1 = std::max(x1, f.x1); y0 = std::min(y0, f.y0); y1 = std::max(y1, f.y1);
	}

	// The pairs that overlap on the screen, from a grid of its boxes. A pair is counted in the first box that the two share.
	static constexpr int CELLS = 32;
	const float kx = CELLS / std::max(1.0f, x1 - x0), ky = CELLS / std::max(1.0f, y1 - y0);
	const auto cell = [](float v) { return std::clamp(int(v), 0, CELLS - 1); };
	struct box { float x0, x1, y0, y1, z0, z1, nearest; int index; int16_t cx, cy; };   // nearest: the least z0 of the list up to here
	thread_local std::vector<box> cells[CELLS * CELLS];
	struct edge { int from, to; };
	thread_local std::vector<int> part;         // the last face of the part that starts at a face (itself: no part)
	// `wrong_only`: only the pairs where the earlier face can be the nearer one. A list goes from its last face to its first, and
	// stops where all other faces are farther.
	const auto pairs = [&](int first, int last, bool wrong_only, const auto &visit) {
		for (auto &c : cells) c.clear();
		for (int j = first; j <= last; j++) {
			const face &b = faces[size_t(j)];
			const box n{b.x0, b.x1, b.y0, b.y1, b.z0, b.z1, b.z0, j, int16_t(cell((b.x0 - x0) * kx)), int16_t(cell((b.y0 - y0) * ky))};
			const int cx1 = cell((b.x1 - x0) * kx), cy1 = cell((b.y1 - y0) * ky);
			for (int cy = n.cy; cy <= cy1; cy++)
				for (int cx = n.cx; cx <= cx1; cx++) {
					auto &list = cells[cy * CELLS + cx];
					const float reach = wrong_only ? n.z1 - MARGIN : std::numeric_limits<float>::max();
					for (size_t k = list.size(); k-- > 0;) {
						const box &a = list[k];
						if (a.nearest >= reach) break;
						if ((a.z0 >= reach) | (a.x0 >= n.x1) | (n.x0 >= a.x1) | (a.y0 >= n.y1) | (n.y0 >= a.y1)) continue;
						if (std::max(a.cx, n.cx) != cx || std::max(a.cy, n.cy) != cy) continue;
						visit(a, n);
					}
					list.push_back(n);
					if (list.size() > 1) list.back().nearest = std::min(n.z0, list[list.size() - 2].nearest);
				}
		}
	};
	part.resize(size_t(count));
	for (int i = 0; i < count; i++) part[size_t(i)] = i;
	bool wrong = false;
	pairs(0, count - 1, true, [&](const box &a, const box &b) {
		const face &fa = faces[size_t(a.index)], &fb = faces[size_t(b.index)];
		if (of_the_game(fa, fb) || !can_be_nearer(fa, fb) || compare(fa, fb) != A_NEARER) return;
		part[size_t(a.index)] = std::max(part[size_t(a.index)], b.index);
		wrong = true;
	});
	if (!wrong) return false;

	// The new order of a part: each face after the faces that it hides or lies on, and the old order where that leaves a
	// choice. In a circle, the first face that is left in the old order goes on. That face comes after all faces that it
	// followed in the old order, so a circle can only undo a correction: a line never goes under its road.
	thread_local std::vector<edge> edges;
	thread_local std::vector<int> start, to, at, waits;
	thread_local std::vector<char> done;
	thread_local std::vector<face> out;
	const auto order = [&](int begin, int end) {
		const size_t n = size_t(end - begin + 1);
		edges.clear();
		pairs(begin, end, false, [&](const box &a, const box &b) {
			const face &fa = faces[size_t(a.index)], &fb = faces[size_t(b.index)];
			const int i = a.index - begin, j = b.index - begin;
			// (the order of the game's own parts stays; and all of b nearer than a: the order is right)
			const relation r = of_the_game(fa, fb) || a.z0 >= b.z1 ? B_NEARER : compare(fa, fb);
			if (r == A_NEARER) edges.push_back({j, i});
			else if (r != APART) edges.push_back({i, j});
		});
		start.assign(n + 1, 0); waits.assign(n, 0); done.assign(n, 0);
		for (const edge &e : edges) { start[size_t(e.from) + 1]++; waits[size_t(e.to)]++; }
		for (size_t i = 0; i < n; i++) start[i + 1] += start[i];
		to.resize(edges.size());
		at.assign(start.begin(), start.end() - 1);
		for (const edge &e : edges) to[size_t(at[size_t(e.from)]++)] = e.to;
		std::priority_queue<int, std::vector<int>, std::greater<int>> ready;
		for (int i = 0; i < int(n); i++) if (!waits[size_t(i)]) ready.push(i);
		out.clear();
		int first = 0;
		while (out.size() < n) {
			int i;
			if (!ready.empty()) { i = ready.top(); ready.pop(); }
			else { while (done[size_t(first)]) first++; i = first; }
			if (done[size_t(i)]) continue;
			done[size_t(i)] = 1;
			out.push_back(faces[size_t(begin + i)]);
			for (int k = start[size_t(i)]; k < start[size_t(i) + 1]; k++)
				if (!--waits[size_t(to[size_t(k)])] && !done[size_t(to[size_t(k)])]) ready.push(to[size_t(k)]);
		}
		std::copy(out.begin(), out.end(), faces.begin() + begin);
	};
	for (int i = 0; i < count;) {
		int last = part[size_t(i)];
		for (int k = i; k <= last; k++) last = std::max(last, part[size_t(k)]);
		if (last > i) order(i, last);
		i = last + 1;
	}
	return true;
}

} // namespace face_order
