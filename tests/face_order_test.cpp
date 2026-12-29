// The drawing order of the flat faces of a 32X course (src/machine/face_order.h): true occlusion is corrected, and a line, a
// shadow and the parts of the game's own objects keep their order.
#include "../src/machine/face_order.h"

#include <cstdio>
#include <cstdlib>
#include <string>

using namespace face_order;

namespace {

const lens VIEW{331, 192, 500, -500};

struct point { float x, y, z; };

face make(const point (&p)[4], bool flat = true, bool lies = false)
{
	face f;
	for (int k = 0; k < 4; k++) {
		f.z[k] = p[k].z;
		f.sx[k] = VIEW.cx + p[k].x / p[k].z * VIEW.fx;
		f.sy[k] = VIEW.cy + p[k].y / p[k].z * VIEW.fy;
	}
	f.flat = flat;
	f.lies = lies;
	return f;
}

face wall(float z, float x0, float x1, float y0, float y1, bool flat = true) { return make({{x0, y0, z}, {x1, y0, z}, {x1, y1, z}, {x0, y1, z}}, flat); }
face ground(float y, float x0, float x1, float z0, float z1, bool lies = false) { return make({{x0, y, z0}, {x1, y, z0}, {x1, y, z1}, {x0, y, z1}}, true, lies); }

void expect(const char *name, std::vector<face> faces, const std::string &want)
{
	for (size_t i = 0; i < faces.size(); i++) faces[i].index = uint32_t(i);
	order_faces(faces, VIEW);
	std::string got;
	for (const face &f : faces) got += char('a' + f.index);
	if (got == want) return;
	fprintf(stderr, "face_order_test: %s: the order is %s, not %s\n", name, got.c_str(), want.c_str());
	exit(1);
}

} // namespace

int main()
{
	const face hill = wall(40, -20, 20, -2, 10), sign = wall(60, -2, 2, 0, 4), road = ground(-2, -8, 8, 5, 100);
	expect("a sign behind a hill", {hill, sign}, "ba");
	expect("a sign before a hill", {hill, wall(30, -2, 2, 0, 4)}, "ab");
	expect("two faces side by side", {wall(20, -9, -5, 0, 4), wall(60, 5, 9, 0, 4)}, "ab");
	expect("only the wrong faces move", {wall(90, -30, 30, -2, 20), hill, wall(30, 9, 12, 0, 2), sign}, "adbc");
	// A line a little under its road is some units farther along the view at a low angle, and it must stay on the road.
	expect("a line under its road", {road, ground(-2.05f, -1, 1, 20, 90)}, "ab");
	expect("a shadow", {road, ground(-2.5f, -1, 1, 20, 30, true)}, "ab");
	// A car under a bridge: the shadow and the car are both farther than the road of the bridge.
	expect("a car and its shadow under a bridge", {ground(-2, -8, 8, 10, 40), ground(-9, -1, 1, 60, 64, true), wall(62, -1, 1, -9, -7.5f, false)}, "bca");
	// The road of a bridge hides the road below it.
	expect("a road under a bridge", {ground(-2, -8, 8, 20, 60), ground(-9, -4, 4, 120, 250)}, "ba");
	expect("faces that go through each other", {make({{-5, -1, 20}, {5, -1, 40}, {5, 3, 40}, {-5, 3, 20}}), make({{-5, -1, 40}, {5, -1, 20}, {5, 3, 20}, {-5, 3, 40}})}, "ab");
	expect("the parts of the game's own objects", {wall(20, -2, 2, 0, 4, false), wall(30, -2, 2, 0, 4, false)}, "ab");
	{
		// A letter before a banner that leans to the eye: a corner of the banner is nearer than the letter.
		face banner = make({{-9, 0, 30}, {9, 0, 30}, {9, 6, 24}, {-9, 6, 24}}), letter = make({{-2, 1, 28}, {2, 1, 28}, {2, 3, 26}, {-2, 3, 26}});
		face hill_beside = wall(40, 30, 40, 0, 2);          // (a scene with a face of a 32X course)
		banner.flat = letter.flat = false;
		expect("a letter and a banner of two objects", {letter, banner, hill_beside}, "abc");
		banner.object = letter.object = 7;
		expect("a letter before its banner", {letter, banner, hill_beside}, "bac");
	}
	expect("an own object behind a hill", {hill, wall(60, -2, 2, 0, 4, false)}, "ba");
	// Three faces in a circle: each one hides the next at one end. The order must hold all three.
	{
		std::vector<face> ring = {make({{-6, 0, 20}, {6, 0, 40}, {6, 1.5f, 40}, {-6, 1.5f, 20}}), make({{4, -4, 20}, {5, -4, 20}, {-1, 8, 40}, {-2, 8, 40}}),
			make({{-5, -4, 40}, {-4, -4, 40}, {3, 8, 20}, {2, 8, 20}})};
		for (size_t i = 0; i < 3; i++) ring[i].index = uint32_t(i);
		order_faces(ring, VIEW);
		if (ring.size() != 3 || (1u << ring[0].index | 1u << ring[1].index | 1u << ring[2].index) != 7) { fprintf(stderr, "face_order_test: a circle lost a face\n"); return 1; }
	}
	// A corner behind the eye or a broken number changes nothing and does not stop the program.
	face broken = hill; broken.z[0] = -1;
	expect("a corner behind the eye", {broken, sign}, "ab");
	broken = hill; broken.sx[1] = std::numeric_limits<float>::quiet_NaN();
	expect("a broken corner", {broken, sign}, "ab");
	expect("an empty list", {}, "");
	puts("face_order_test: ok");
	return 0;
}
