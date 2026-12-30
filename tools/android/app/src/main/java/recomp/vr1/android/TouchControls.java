package recomp.vr1.android;

import android.content.Context;
import android.graphics.Canvas;
import android.graphics.Color;
import android.graphics.Insets;
import android.graphics.Paint;
import android.graphics.Typeface;
import android.os.Build;
import android.util.SparseArray;
import android.view.MotionEvent;
import android.view.View;
import android.view.WindowInsets;

import recomp.vr1.android.TouchLayout.Control;

import java.util.ArrayList;

final class TouchControls extends View {
    private static final int DPAD_UP = 11, DPAD_DOWN = 12, DPAD_LEFT = 13, DPAD_RIGHT = 14;
    private static final int STICK = TouchLayout.STICK, THROTTLE = TouchLayout.THROTTLE;
    private static final int LEFT_TRIGGER = TouchLayout.LEFT_TRIGGER, RIGHT_TRIGGER = TouchLayout.RIGHT_TRIGGER;
    private static final String GAME = BuildConfig.GAME_ARCHIVE;

    private final Paint paint = new Paint(Paint.ANTI_ALIAS_FLAG);
    private final ArrayList<Control> controls = new ArrayList<>();
    private final SparseArray<Pointer> pointers = new SparseArray<>();
    private boolean active, menu, replay, pcMode = true;
    private float throttle = GAME.equals("swa.zip") ? 0.5f : 0;
    private int insetLeft, insetTop, insetRight, insetBottom;

    private static final class Pointer {
        final Control control;
        float x, y;
        Pointer(Control control, float x, float y) {
            this.control = control;
            this.x = x;
            this.y = y;
        }
    }

    TouchControls(Context context) {
        super(context);
        setContentDescription("Touch game controls");
    }

    private static native void nativeSetState(boolean enabled, int buttons,
            float lx, float ly, float rx, float ry, float lt, float rt, boolean vrStick);

    void setActive(boolean enabled) {
        if (active == enabled) return;
        active = enabled;
        pointers.clear();
        if (!enabled) throttle = GAME.equals("swa.zip") ? 0.5f : 0;
        sendState();
        invalidate();
    }

    void setUiState(boolean open, boolean pcMode, boolean replayActive) {
        if (menu == open && this.pcMode == pcMode && replay == replayActive) return;
        menu = open;
        this.pcMode = pcMode;
        replay = replayActive;
        pointers.clear();
        layoutControls();
        sendState();
        invalidate();
    }

    @Override
    protected void onSizeChanged(int w, int h, int oldw, int oldh) {
        super.onSizeChanged(w, h, oldw, oldh);
        pointers.clear();
        layoutControls();
        sendState();
    }

    @Override
    public WindowInsets onApplyWindowInsets(WindowInsets insets) {
        int left, top, right, bottom;
        if (Build.VERSION.SDK_INT >= 30) {
            Insets safe = insets.getInsets(WindowInsets.Type.systemBars() | WindowInsets.Type.displayCutout());
            left = safe.left; top = safe.top; right = safe.right; bottom = safe.bottom;
        } else {
            left = insets.getSystemWindowInsetLeft(); top = insets.getSystemWindowInsetTop();
            right = insets.getSystemWindowInsetRight(); bottom = insets.getSystemWindowInsetBottom();
            if (Build.VERSION.SDK_INT >= 28 && insets.getDisplayCutout() != null) {
                left = Math.max(left, insets.getDisplayCutout().getSafeInsetLeft());
                top = Math.max(top, insets.getDisplayCutout().getSafeInsetTop());
                right = Math.max(right, insets.getDisplayCutout().getSafeInsetRight());
                bottom = Math.max(bottom, insets.getDisplayCutout().getSafeInsetBottom());
            }
        }
        if (left != insetLeft || top != insetTop || right != insetRight || bottom != insetBottom) {
            insetLeft = left; insetTop = top; insetRight = right; insetBottom = bottom;
            pointers.clear();
            layoutControls();
            sendState();
            invalidate();
        }
        return super.onApplyWindowInsets(insets);
    }

    private void layoutControls() {
        controls.clear();
        if (menu) return;
        controls.addAll(TouchLayout.build(GAME, pcMode, getWidth(), getHeight(),
                insetLeft, insetTop, insetRight, insetBottom));
    }

    @Override
    protected void onDraw(Canvas canvas) {
        super.onDraw(canvas);
        for (Control c : controls) {
            paint.setStyle(Paint.Style.FILL);
            paint.setColor(Color.argb(115, 15, 23, 35));
            if (c.action == THROTTLE) {
                canvas.drawRoundRect(c.x - c.radius, c.y - c.height / 2,
                        c.x + c.radius, c.y + c.height / 2, c.radius, c.radius, paint);
                paint.setColor(Color.argb(190, 220, 235, 250));
                canvas.drawCircle(c.x, c.y + c.height * (0.5f - throttle), c.radius * 0.65f, paint);
            } else {
                canvas.drawCircle(c.x, c.y, c.radius, paint);
            }
            paint.setColor(Color.argb(180, 220, 235, 250));
            paint.setStyle(Paint.Style.STROKE);
            paint.setStrokeWidth(Math.max(2, getHeight() * 0.003f));
            if (c.action == THROTTLE)
                canvas.drawRoundRect(c.x - c.radius, c.y - c.height / 2,
                        c.x + c.radius, c.y + c.height / 2, c.radius, c.radius, paint);
            else
                canvas.drawCircle(c.x, c.y, c.radius, paint);
            paint.setStyle(Paint.Style.FILL);
            paint.setTypeface(Typeface.create(Typeface.DEFAULT, Typeface.BOLD));
            paint.setTextAlign(Paint.Align.CENTER);
            paint.setTextSize(c.action == THROTTLE ? getHeight() * 0.024f
                    : Math.min(getHeight() * 0.032f, c.radius * 1.5f / Math.max(1, c.label.length() * 0.55f)));
            if (c.action == THROTTLE)
                canvas.drawText(c.label, c.x, c.y - c.height / 2 - getHeight() * 0.015f, paint);
            else if (c.action != STICK)
                canvas.drawText(c.label, c.x, c.y - (paint.ascent() + paint.descent()) / 2, paint);
        }
        for (int i = 0; i < pointers.size(); i++) {
            Pointer p = pointers.valueAt(i);
            if (p.control.action != STICK) continue;
            float dx = p.x - p.control.x, dy = p.y - p.control.y;
            float scale = Math.min(1, p.control.radius / Math.max(1, (float) Math.hypot(dx, dy)));
            paint.setColor(Color.argb(190, 220, 235, 250));
            canvas.drawCircle(p.control.x + dx * scale, p.control.y + dy * scale,
                    p.control.radius * 0.28f, paint);
        }
    }

    @Override
    public boolean onTouchEvent(MotionEvent event) {
        if (!active || menu) return false;
        int action = event.getActionMasked(), index = event.getActionIndex();
        if (action == MotionEvent.ACTION_DOWN || action == MotionEvent.ACTION_POINTER_DOWN) {
            float x = event.getX(index), y = event.getY(index);
            for (Control c : controls) {
                if (!c.contains(x, y)) continue;
                boolean used = false;
                for (int i = 0; i < pointers.size(); i++) used |= pointers.valueAt(i).control == c;
                if (!used) pointers.put(event.getPointerId(index), new Pointer(c, x, y));
                break;
            }
            if (action == MotionEvent.ACTION_DOWN && pointers.size() == 0) return false;
        } else if (action == MotionEvent.ACTION_CANCEL) {
            pointers.clear();
        } else if (action == MotionEvent.ACTION_UP || action == MotionEvent.ACTION_POINTER_UP) {
            pointers.remove(event.getPointerId(index));
        }
        for (int i = 0; i < event.getPointerCount(); i++) {
            Pointer p = pointers.get(event.getPointerId(i));
            if (p == null) continue;
            p.x = event.getX(i);
            p.y = event.getY(i);
            if (p.control.action == THROTTLE)
                throttle = Math.max(0, Math.min(1, 0.5f - (p.y - p.control.y) / p.control.height));
        }
        sendState();
        invalidate();
        return true;
    }

    private void sendState() {
        int buttons = 0;
        float lx = 0, ly = 0, ry = 0, lt = 0, rt = 0;
        if (active && !menu) {
            if (GAME.equals("swa.zip")) ry = 1 - 2 * throttle;
            else if (GAME.equals("wingwar.zip")) rt = throttle;
        }
        for (int i = 0; active && i < pointers.size(); i++) {
            Pointer p = pointers.valueAt(i);
            Control c = p.control;
            if (c.action == STICK) {
                float x = (p.x - c.x) / c.radius, y = (p.y - c.y) / c.radius;
                float scale = Math.max(1, (float) Math.hypot(x, y));
                if (replay && GAME.equals("vr.zip")) {
                    if (x / scale < -0.5f) buttons |= 1 << DPAD_LEFT;
                    if (x / scale > 0.5f) buttons |= 1 << DPAD_RIGHT;
                    if (y / scale < -0.5f) buttons |= 1 << DPAD_UP;
                    if (y / scale > 0.5f) buttons |= 1 << DPAD_DOWN;
                } else {
                    lx = x / scale;
                    ly = y / scale;
                }
            } else if (c.action != THROTTLE && c.contains(p.x, p.y)) {
                if (c.action >= 0) buttons |= 1 << c.action;
                else if (c.action == LEFT_TRIGGER) lt = 1;
                else if (c.action == RIGHT_TRIGGER) rt = 1;
            }
        }
        nativeSetState(active, buttons, lx, ly, 0, ry, lt, rt, GAME.equals("vr.zip") && !replay);
    }
}
