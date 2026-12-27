package com.rafaeltechhub.myxiaomirouter;

import android.graphics.Canvas;
import android.graphics.Paint;
import android.graphics.Path;
import android.graphics.drawable.GradientDrawable;
import android.text.TextUtils;
import android.view.Gravity;
import android.view.View;
import android.view.ViewGroup;
import android.widget.LinearLayout;
import android.widget.TextView;
import java.util.ArrayList;
import java.util.List;

final class DeviceMap extends ViewGroup {
    private static final int PAGE = 6;
    private final MainActivity a;
    private final Paint wire = new Paint(Paint.ANTI_ALIAS_FLAG);
    private final Path line = new Path();
    private final List<Snapshot.Device> nodes;

    static void render(MainActivity a, LinearLayout parent, List<Snapshot.Device> devices) {
        if (devices.isEmpty()) return;
        LinearLayout card = a.box(parent, false);
        card.setBackground(a.tile(a.panel, 16));
        card.setPadding(a.dp(10), a.dp(8), a.dp(10), a.dp(8));
        ((LinearLayout.LayoutParams) card.getLayoutParams()).bottomMargin = a.dp(10);
        show(a, card, devices, "All", 0);
    }

    private static void show(MainActivity a, LinearLayout card, List<Snapshot.Device> devices,
                             String filter, int start) {
        card.removeAllViews();
        LinearLayout bands = a.box(card, true);
        for (String band : new String[]{"All", "Ethernet", "2.4 GHz", "5 GHz", "Other"}) {
            if ("All".equals(band) || devices.stream().anyMatch(d -> band.equals(d.link))) {
                TextView b = a.button(bands, band, band.equals(filter),
                    () -> show(a, card, devices, band, 0));
                b.setPadding(a.dp(1), 0, a.dp(1), 0);
                b.setTextSize(12);
            }
        }
        List<Snapshot.Device> filtered = new ArrayList<>();
        for (Snapshot.Device d : devices) {
            if ("All".equals(filter) || filter.equals(d.link)) filtered.add(d);
        }
        int end = Math.min(start + PAGE, filtered.size());
        a.text(card, "Tap a node for details or to name it.", 13, a.muted, false);
        card.addView(new DeviceMap(a, filtered.subList(start, end)), new LinearLayout.LayoutParams(-1, -2));
        if (filtered.size() > PAGE) {
            LinearLayout nav = a.box(card, true);
            TextView prev = a.button(nav, "Previous", false,
                () -> show(a, card, devices, filter, start - PAGE));
            prev.setEnabled(start > 0);
            if (!prev.isEnabled()) prev.setAlpha(.45f);
            a.text(nav, (start + 1) + "–" + end + " of " + filtered.size(), 12, a.muted, false);
            TextView next = a.button(nav, "Next", false,
                () -> show(a, card, devices, filter, end));
            next.setEnabled(end < filtered.size());
            if (!next.isEnabled()) next.setAlpha(.45f);
        }
    }

    private static int color(String link) {
        switch (link) {
            case "Ethernet": return 0xff4882ce;
            case "2.4 GHz": return 0xff13938c;
            case "5 GHz": return 0xff8761db;
            default: return 0xff798ca4;
        }
    }

    private DeviceMap(MainActivity activity, List<Snapshot.Device> devices) {
        super(activity);
        a = activity;
        nodes = devices;
        wire.setStrokeWidth(a.dp(2));
        wire.setStyle(Paint.Style.STROKE);
        for (Snapshot.Device d : nodes) {
            LinearLayout node = a.box(null, false);
            GradientDrawable background = a.tile(a.soft, 12);
            background.setStroke(a.dp(2), color(d.link));
            node.setBackground(background);
            node.setPadding(a.dp(5), a.dp(4), a.dp(5), a.dp(4));
            String label = a.display(d);
            for (String value : new String[]{label, d.link, d.ip}) {
                boolean first = node.getChildCount() == 0;
                TextView text = a.text(node, value, first ? 13 : 11, first ? a.ink : a.muted, first);
                text.setSingleLine(true);
                text.setEllipsize(TextUtils.TruncateAt.END);
                text.setGravity(Gravity.CENTER);
                text.setPadding(0, 0, 0, 0);
                text.setLayoutParams(new LinearLayout.LayoutParams(-1, -2));
            }
            node.setContentDescription(label + ", " + d.link + ", " + d.ip);
            node.setOnClickListener(v -> { if (!a.busy) a.inspect(d); });
            node.setFocusable(true);
            addView(node, new LayoutParams(-2, -2));
        }
        TextView hub = new TextView(a);
        hub.setGravity(Gravity.CENTER);
        hub.setText("Router");
        hub.setTextColor(0xffffffff);
        hub.setTextSize(12);
        hub.setBackground(a.tile(MainActivity.BLUE, 40));
        addView(hub, new LayoutParams(-2, -2));
    }

    @Override protected void onMeasure(int widthSpec, int heightSpec) {
        int width = MeasureSpec.getSize(widthSpec);
        int hub = Math.min(a.dp(60), width / 4);
        int nodeWidth = Math.max(1, (width - hub - a.dp(30)) / 2);
        int row = a.dp(76);
        for (int i = 0; i < nodes.size(); i++) {
            View v = getChildAt(i);
            v.measure(MeasureSpec.makeMeasureSpec(nodeWidth, MeasureSpec.EXACTLY),
                      MeasureSpec.makeMeasureSpec(0, MeasureSpec.UNSPECIFIED));
            row = Math.max(row, v.getMeasuredHeight() + a.dp(12));
        }
        int spec = MeasureSpec.makeMeasureSpec(hub, MeasureSpec.EXACTLY);
        getChildAt(nodes.size()).measure(spec, spec);
        setMeasuredDimension(width, resolveSize(row * ((nodes.size() + 1) / 2), heightSpec));
    }

    @Override protected void onLayout(boolean changed, int l, int t, int r, int b) {
        for (int i = 0; i <= nodes.size(); i++) {
            View v = getChildAt(i);
            int w = v.getMeasuredWidth(), h = v.getMeasuredHeight();
            int x = (getWidth() - w) / 2, y = (getHeight() - h) / 2;
            if (i < nodes.size()) {
                int side = i % 2;
                int rows = (nodes.size() + 1 - side) / 2;
                x = side == 0 ? 0 : getWidth() - w;
                y = (2 * (i / 2) + 1) * getHeight() / (2 * rows) - h / 2;
            }
            v.layout(x, y, x + w, y + h);
        }
    }

    @Override protected void dispatchDraw(Canvas canvas) {
        float cx = getWidth() / 2f, cy = getHeight() / 2f;
        for (int i = 0; i < nodes.size(); i++) {
            View v = getChildAt(i);
            float x = i % 2 == 0 ? v.getRight() : v.getLeft();
            float y = (v.getTop() + v.getBottom()) / 2f;
            wire.setColor(color(nodes.get(i).link));
            line.reset();
            line.moveTo(cx, cy);
            line.quadTo((cx + x) / 2f, y, x, y);
            canvas.drawPath(line, wire);
        }
        super.dispatchDraw(canvas);
    }
}
