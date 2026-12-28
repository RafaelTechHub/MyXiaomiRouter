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
    private float zoom=1, dx, dy, lastX, lastY;
    private int columns, rows;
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
        show(a, card, devices, "All");
    }

    private static void show(MainActivity a, LinearLayout card, List<Snapshot.Device> devices,
                             String filter) {
        card.removeAllViews();
        LinearLayout bands = a.box(card, true);
        for (String band : new String[]{"All", "Ethernet", "2.4 GHz", "5 GHz", "Other"}) {
            if ("All".equals(band) || devices.stream().anyMatch(d -> band.equals(d.link))) {
                TextView b = a.button(bands, band, band.equals(filter),
                    () -> show(a, card, devices, band));
                b.setPadding(a.dp(1), 0, a.dp(1), 0);
                b.setTextSize(12);
                if(!band.equals("All")){
                    GradientDrawable outline=a.tile(band.equals(filter)?color(band):a.soft,13);
                    outline.setStroke(a.dp(2),color(band));b.setBackground(outline);
                }
            }
        }
        List<Snapshot.Device> filtered = new ArrayList<>();
        for (Snapshot.Device d : devices) {
            if ("All".equals(filter) || filter.equals(d.link)) filtered.add(d);
        }
        DeviceMap map=new DeviceMap(a,filtered);
        LinearLayout nav=a.box(card,true);
        a.weight(a.text(nav,filtered.size()+(filtered.size()==1?" device":" devices"),13,a.ink,true));
        for(String symbol:new String[]{"−","⊡","+"}){
            String action=symbol.equals("+")?"Zoom in":symbol.equals("−")?"Zoom out":"Fit all devices";
            TextView b=a.button(nav,symbol,false,()->{
                map.zoom=symbol.equals("⊡")?1:Math.max(1,Math.min(16,map.zoom*(symbol.equals("+")?1.5f:1/1.5f)));
                if(map.zoom==1)map.dx=map.dy=0;
                map.requestLayout();
            });
            b.setTextSize(20);b.setContentDescription(action);b.setTooltipText(action);
            b.setLayoutParams(new LinearLayout.LayoutParams(a.dp(46),a.dp(46)));
        }
        card.addView(map,new LinearLayout.LayoutParams(-1,-2));
        a.text(card,"Tap a device for details. Drag when zoomed in.",12,a.muted,false);
    }

    private static int color(String link) {
        switch (link) {
            case "Ethernet": return 0xff458ded;
            case "2.4 GHz": return 0xff16ae98;
            case "5 GHz": return 0xff9872ee;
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
            String kind=d.printer!=null?"printer":NetworkIcon.kind(a,label+" "+d.name,d.link);
            node.setGravity(Gravity.CENTER);
            node.addView(new NetworkIcon(a,kind,color(d.link)),new LinearLayout.LayoutParams(-1,a.dp(32)));
            TextView text=a.text(node,label,13,a.ink,true);
            text.setSingleLine(true);
            text.setEllipsize(TextUtils.TruncateAt.END);
            text.setGravity(Gravity.CENTER);
            text.setPadding(0,0,0,0);
            text.setLayoutParams(new LinearLayout.LayoutParams(-1,-2));
            node.setTooltipText(label+" · "+d.ip+" · "+d.link);
            node.setContentDescription(label + ", " + d.link + ", " + d.ip);
            node.setOnClickListener(v -> { if (!a.busy) a.inspect(d); });
            node.setFocusable(true);
            addView(node, new LayoutParams(-2, -2));
        }
        LinearLayout hub = a.box(null,false);
        hub.setGravity(Gravity.CENTER);
        hub.addView(new NetworkIcon(a,"router",0xffffffff),new LinearLayout.LayoutParams(-1,a.dp(29)));
        TextView title=a.text(hub,"Router",10,0xffffffff,true);
        title.setPadding(0,0,0,0);title.setGravity(Gravity.CENTER);
        hub.setBackground(a.tile(0xffbf4c14,40));
        addView(hub, new LayoutParams(-2, -2));
    }

    @Override protected void onMeasure(int widthSpec, int heightSpec) {
        int width = MeasureSpec.getSize(widthSpec);
        int height=Math.max(a.dp(175),Math.min(a.dp(420),a.getResources().getDisplayMetrics().heightPixels*43/100));
        columns=1;
        float best=0;
        for(int count=1;count<=Math.min(12,(nodes.size()+1)/2);count++){
            int lines=(nodes.size()+2*count-1)/(2*count);
            float fit=Math.min((width-Math.min(width*.19f,a.dp(64)))/(2*count*a.dp(118)),height/(float)(lines*a.dp(74)));
            if(fit>best){best=fit;columns=count;}
        }
        rows=(nodes.size()+2*columns-1)/(2*columns);
        for(int i=0;i<=nodes.size();i++){
            boolean hub=i==nodes.size();
            getChildAt(i).measure(MeasureSpec.makeMeasureSpec(a.dp(hub?56:108),MeasureSpec.EXACTLY),
                MeasureSpec.makeMeasureSpec(a.dp(hub?56:64),MeasureSpec.EXACTLY));
        }
        setMeasuredDimension(width,height);
    }

    @Override protected void onLayout(boolean changed,int l,int t,int r,int b){
        float w=getWidth(),h=getHeight(),hub=Math.min(w*.19f,a.dp(64));
        float cell=(w-hub)/(2*columns),row=h/rows;
        dx=Math.max(-w*(zoom-1)/2,Math.min(w*(zoom-1)/2,dx));
        dy=Math.max(-h*(zoom-1)/2,Math.min(h*(zoom-1)/2,dy));
        for(int i=0;i<=nodes.size();i++){
            View v=getChildAt(i);
            float x=w/2+dx,y=h/2+dy,scale=hub/a.dp(64);
            if(i<nodes.size()){
                x+=(i%2==0?-1:1)*(hub/2+cell*(.5f+(i/2)%columns))*zoom;
                y+=((i/(2*columns)+.5f)*row-h/2)*zoom;
                scale=Math.min(cell/a.dp(118),row/a.dp(74));
            }
            int left=Math.round(x-v.getMeasuredWidth()/2f),top=Math.round(y-v.getMeasuredHeight()/2f);
            v.layout(left,top,left+v.getMeasuredWidth(),top+v.getMeasuredHeight());
            v.setScaleX(scale*zoom);v.setScaleY(scale*zoom);
        }
    }
    @Override public boolean onInterceptTouchEvent(android.view.MotionEvent e){
        if(zoom<=1)return false;
        if(e.getActionMasked()==0){
            lastX=e.getX();lastY=e.getY();getParent().requestDisallowInterceptTouchEvent(true);
        }
        return e.getActionMasked()==2&&Math.hypot(lastX-e.getX(),lastY-e.getY())>a.dp(6);
    }
    @Override public boolean onTouchEvent(android.view.MotionEvent e){
        if(zoom<=1)return false;
        if(e.getActionMasked()==2){
            dx+=e.getX()-lastX;dy+=e.getY()-lastY;
            lastX=e.getX();lastY=e.getY();requestLayout();
        }
        return true;
    }

    @Override protected void dispatchDraw(Canvas canvas) {
        float cx = getWidth() / 2f+dx, cy = getHeight() / 2f+dy;
        for (int i = 0; i < nodes.size(); i++) {
            View v = getChildAt(i);
            float x = (v.getLeft()+v.getRight())/2f;
            float y = (v.getTop() + v.getBottom()) / 2f;
            wire.setColor(color(nodes.get(i).link));
            line.reset();
            line.moveTo(cx, cy);
            line.cubicTo((cx+x)/2f,cy,(cx+x)/2f,y,x,y);
            canvas.drawPath(line, wire);
        }
        super.dispatchDraw(canvas);
    }
}
