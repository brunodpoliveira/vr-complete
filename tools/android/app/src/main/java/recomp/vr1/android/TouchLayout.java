package recomp.vr1.android;

import java.util.ArrayList;

/**
 * The places of the touch controls. It has no Android class, so a desktop Java runs its test
 * (tools/android/test/TouchLayoutTest.java).
 */
final class TouchLayout {
    static final int SOUTH = 0, EAST = 1, WEST = 2, NORTH = 3, BACK = 4, START = 6, DPAD_UP = 11;
    static final int STICK = -1, THROTTLE = -2, LEFT_TRIGGER = -3, RIGHT_TRIGGER = -4;

    static final class Control {
        final String label;
        final int action;
        final float x, y, radius, height;

        Control(String label, int action, float x, float y, float radius, float height) {
            this.label = label;
            this.action = action;
            this.x = x;
            this.y = y;
            this.radius = radius;
            this.height = height;
        }

        boolean contains(float px, float py) {
            if (action == THROTTLE)
                return Math.abs(px - x) <= radius && Math.abs(py - y) <= height / 2;
            return Math.hypot(px - x, py - y) <= radius * (action == STICK ? 1.15f : 1.0f);
        }
    }

    private final ArrayList<Control> controls = new ArrayList<>();

    /** The size of the view in pixels, and the insets of the system bars and the camera. */
    static ArrayList<Control> build(String game, boolean pcMode, float width, float height,
            float insetLeft, float insetTop, float insetRight, float insetBottom) {
        TouchLayout layout = new TouchLayout();
        float w = width - insetLeft - insetRight, h = height - insetTop - insetBottom;
        if (w > 0 && h > 0) {
            if (height > width) layout.upright(game, pcMode, width, height, insetLeft, insetTop, w, h);
            else layout.sideways(game, pcMode, width, insetLeft, insetTop, w, h);
        }
        return layout.controls;
    }

    private void add(String label, int action, float x, float y, float radius) {
        controls.add(new Control(label, action, x, y, radius, 0));
    }

    private void sideways(String game, boolean pcMode, float width, float left, float top, float w, float h) {
        float right = left + w;
        float r = h * 0.065f;
        add("STICK", STICK, left + h * (game.equals("vr.zip") ? 0.24f : 0.27f),
                top + h * 0.78f, h * 0.17f);
        float utilityRadius = r * 0.8f;
        float utilityOffset = h * (pcMode ? 0.085f : 0.17f);
        // centred on the screen, not the safe area: a one-sided camera cutout would shift the group
        float centre = width * 0.5f;
        add("START", START, centre - utilityOffset, top + h * 0.09f, utilityRadius);
        if (!pcMode) add("COIN", DPAD_UP, centre, top + h * 0.09f, utilityRadius);
        add("MENU", BACK, centre + utilityOffset, top + h * 0.09f, utilityRadius);
        add("VIEW", NORTH, right - h * 0.12f, top + h * 0.30f, r);
        if (!game.equals("vr.zip"))
            controls.add(new Control("THROTTLE", THROTTLE, right - h * 0.48f,
                    top + h * 0.72f, h * 0.055f, h * 0.38f));
        actions(game, right - h * 0.12f, top + h * 0.88f, h * 0.15f, r);
    }

    /**
     * An upright screen: the 4:3 picture is in the middle, as wide as the screen. The driving controls are below it, and the
     * other buttons are in a row above it. The sizes come from the width, and are smaller where the space below is low.
     */
    private void upright(String game, boolean pcMode, float width, float height, float left, float top, float w, float h) {
        float right = left + w, bottom = top + h;
        float pictureTop = height / 2 - width * 0.375f, pictureBottom = height / 2 + width * 0.375f;
        float space = bottom - pictureBottom;
        // (a nearly square screen: the controls cover a part of the picture, but do not become too small)
        float u = Math.max(w * 0.6f, Math.min(w, space / 0.46f));
        // a tall screen: not at the very edge, where the system's own gestures are
        float base = bottom - Math.max(0, Math.min(u * 0.1f, (space - u * 0.46f) / 2));
        add("STICK", STICK, left + u * 0.23f, base - u * 0.23f, u * 0.18f);
        if (!game.equals("vr.zip"))
            controls.add(new Control("THROTTLE", THROTTLE, right - u * 0.49f, base - u * 0.22f, u * 0.04f, u * 0.34f));
        actions(game, right - u * 0.12f, base - u * 0.12f, u * 0.2f, u * 0.09f);

        float radius = u * 0.075f;
        float y = Math.max(top + radius * 1.2f, pictureTop - radius * 1.4f);
        int count = pcMode ? 3 : 4, i = 0;
        float step = w / count, x = left + step / 2;
        add("START", START, x + step * i++, y, radius);
        if (!pcMode) add("COIN", DPAD_UP, x + step * i++, y, radius);
        add("MENU", BACK, x + step * i++, y, radius);
        add("VIEW", NORTH, x + step * i, y, radius);
    }

    /** The buttons of the right hand, from the lowest one at the right: x and y are its centre. */
    private void actions(String game, float x, float y, float step, float radius) {
        if (game.equals("vr.zip")) {
            add("GAS", RIGHT_TRIGGER, x, y, radius);
            add("BRAKE", LEFT_TRIGGER, x - step, y, radius);
            add("SHIFT+", SOUTH, x, y - step, radius);
            add("SHIFT-", EAST, x - step, y - step, radius);
        } else if (game.equals("swa.zip")) {
            add("LASER", RIGHT_TRIGGER, x, y, radius);
            add("TORPEDO", LEFT_TRIGGER, x - step, y, radius);
        } else {
            add("GUN", SOUTH, x, y, radius);
            add("MISSILE", EAST, x - step, y, radius);
            add("SMOKE", WEST, x, y - step, radius);
        }
    }
}
