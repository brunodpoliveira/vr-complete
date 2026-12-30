package recomp.vr1.android;

import recomp.vr1.android.TouchLayout.Control;

import java.util.List;

/** Run it with tools/android/test/run.sh. It needs a desktop Java only. */
public class TouchLayoutTest {
    static void check(boolean ok, String what) { if (!ok) throw new AssertionError(what); }

    // Half the width and half the height of the area that a touch reaches.
    static float halfWidth(Control c) { return c.action == TouchLayout.STICK ? c.radius * 1.15f : c.radius; }
    static float halfHeight(Control c) { return c.action == TouchLayout.THROTTLE ? c.height / 2 : halfWidth(c); }

    static boolean apart(Control a, Control b) {
        if (a.action != TouchLayout.THROTTLE && b.action != TouchLayout.THROTTLE)
            return Math.hypot(a.x - b.x, a.y - b.y) > halfWidth(a) + halfWidth(b);
        return Math.abs(a.x - b.x) > halfWidth(a) + halfWidth(b) || Math.abs(a.y - b.y) > halfHeight(a) + halfHeight(b);
    }

    static Control find(List<Control> controls, String label) {
        for (Control c : controls) if (c.label.equals(label)) return c;
        throw new AssertionError("no " + label);
    }

    static void near(Control c, double x, double y, double radius) {
        check(Math.abs(c.x - x) < 0.01 && Math.abs(c.y - y) < 0.01 && Math.abs(c.radius - radius) < 0.01, "sideways: " + c.label);
    }

    public static void main(String[] args) {
        int[][] upright = {{720, 1600}, {1080, 2400}, {720, 1280}, {1080, 1920}, {640, 960}, {1200, 1920}, {1600, 2560},
                {1536, 2048}, {1812, 2176}, {1000, 1001}};
        int[][] insets = {{0, 0, 0, 0}, {0, 48, 0, 48}, {0, 110, 0, 130}};
        for (String game : new String[] {"vr.zip", "swa.zip", "wingwar.zip"})
            for (boolean pc : new boolean[] {true, false})
                for (int[] size : upright)
                    for (int[] in : insets) {
                        String at = game + " " + size[0] + "x" + size[1] + " insets " + in[1] + "," + in[3] + " pc " + pc + ": ";
                        List<Control> all = TouchLayout.build(game, pc, size[0], size[1], in[0], in[1], in[2], in[3]);
                        check(all.size() == (game.equals("swa.zip") ? 7 : 8) + (pc ? 0 : 1), at + all.size());
                        float picture = size[1] / 2f + size[0] * 0.375f;
                        boolean tall = size[1] * 9 >= size[0] * 16 && in[3] <= 48;
                        for (int i = 0; i < all.size(); i++) {
                            Control a = all.get(i);
                            check(a.x - halfWidth(a) >= in[0] && a.x + halfWidth(a) <= size[0] - in[2]
                                    && a.y - halfHeight(a) >= in[1] && a.y + halfHeight(a) <= size[1] - in[3], at + a.label + " is off the screen");
                            for (int k = 0; k < i; k++) check(apart(a, all.get(k)), at + a.label + " covers " + all.get(k).label);
                            if (tall && a.y > size[1] / 2f)
                                check(a.y - a.radius >= picture, at + a.label + " covers the picture");
                        }
                    }
        // The sideways layout: the places of release 0.11.2.
        List<Control> vr = TouchLayout.build("vr.zip", true, 1600, 720, 0, 48, 0, 48);
        float h = 624;
        near(find(vr, "STICK"), h * 0.24, 48 + h * 0.78, h * 0.17);
        near(find(vr, "START"), 800 - h * 0.085, 48 + h * 0.09, h * 0.052);
        near(find(vr, "MENU"), 800 + h * 0.085, 48 + h * 0.09, h * 0.052);
        near(find(vr, "VIEW"), 1600 - h * 0.12, 48 + h * 0.30, h * 0.065);
        near(find(vr, "GAS"), 1600 - h * 0.12, 48 + h * 0.88, h * 0.065);
        near(find(vr, "BRAKE"), 1600 - h * 0.27, 48 + h * 0.88, h * 0.065);
        near(find(vr, "SHIFT-"), 1600 - h * 0.27, 48 + h * 0.73, h * 0.065);
        check(TouchLayout.build("vr.zip", true, 0, 0, 0, 0, 0, 0).isEmpty(), "no size yet");
        System.out.println("The touch layout: passed");
    }
}
