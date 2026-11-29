// A course pack this program built (docs/ROADMAP.md, M1): the loader finds every file by name and
// size, reads the pack's own course directory, and lays the regions out as tools/romset.py does.
//   vr_course_pack_test <pack folder> [regions folder to compare with]
#include "../../../src/games/vr/romset.h"
#include "../../../src/host/regions.h"
#include <cstdio>
#include <filesystem>

int main(int argc, char **argv)
{
	if (argc < 2 || argc > 3) {
		fprintf(stderr, "usage: %s <pack folder with vr.zip and model1io.zip> [regions folder]\n", argv[0]);
		return 2;
	}
	const std::filesystem::path pack = argv[1];
	const auto loaded = romset::load(game::vr::COURSE_PACK, { (pack / "vr.zip").string(), (pack / "model1io.zip").string() });
	if (!loaded.ok) { fprintf(stderr, "course pack: %s\n", loaded.error.c_str()); return 1; }
	const auto names = game::vr::course_pack_names(loaded.regions);
	if (names.size() < 4 || names[0] != "BIG FOREST" || names[1] != "BAY BRIDGE" || names[2] != "ACROPOLIS") {
		fprintf(stderr, "course pack: wrong course directory (%zu names)\n", names.size());
		return 1;
	}
	printf("course pack %s: %zu courses:", pack.filename().string().c_str(), names.size());
	for (const auto &n : names) printf(" %s%s", n.c_str(), &n == &names.back() ? "\n" : ",");
	// the arcade's own set has no directory
	const std::string original = (pack / "../../roms/vr.zip").lexically_normal().string();
	if (std::filesystem::exists(original)) {
		const auto arcade = romset::load(game::vr::ROMSET, { original, (pack / "model1io.zip").string() });
		if (!arcade.ok || !game::vr::course_pack_names(arcade.regions).empty()) {
			fprintf(stderr, "the arcade set: %s\n", arcade.ok ? "it must have no course directory" : arcade.error.c_str());
			return 1;
		}
		printf("arcade set: no course directory, as expected\n");
	}
	if (argc == 3) {
		const model1::regions want = load_regions(argv[2], *game::find("vr"));
		const bool same = loaded.regions.maincpu == want.maincpu && loaded.regions.polygons == want.polygons &&
			loaded.regions.copro_data == want.copro_data && loaded.regions.copro_tables == want.copro_tables &&
			loaded.regions.sndcpu == want.sndcpu && loaded.regions.pcm1 == want.pcm1 && loaded.regions.pcm2 == want.pcm2 &&
			loaded.regions.tgp_program == want.tgp_program && loaded.regions.ioboard == want.ioboard;
		if (!same) { fprintf(stderr, "course pack: the loaded regions differ from %s\n", argv[2]); return 1; }
		printf("regions identical to %s\n", argv[2]);
	}
	return 0;
}
