package com.rafaeltechhub.myxiaomirouter;

import android.content.Context;
import android.graphics.*;
import android.view.View;
import java.io.InputStream;
import java.util.*;
import java.util.regex.Pattern;
import org.json.JSONObject;

/** Uses the same original stroke artwork and name hints as Windows and the Pi. */
final class NetworkIcon extends View {
    private static final Map<String,Path> icons=new HashMap<>();
    private static final Map<String,Pattern> rules=new LinkedHashMap<>();
    private final Paint paint=new Paint(Paint.ANTI_ALIAS_FLAG);
    private final String icon;
    private final int color;
    static void load(Context ctx){
        if(!icons.isEmpty())return;
        try(InputStream stream=ctx.getAssets().open("nodes.json")){
            JSONObject source=new JSONObject(RouterClient.read(stream,65536));
            JSONObject art=source.getJSONObject("art"),hints=source.getJSONObject("rules");
            for(Iterator<String> it=art.keys();it.hasNext();){
                String key=it.next();
                Path shape=new Path();
                for(String stroke:art.getString(key).split(";")){
                    boolean first=true;
                    for(String point:stroke.split(" ")){
                        String[] pair=point.split(",");
                        float x=Float.parseFloat(pair[0]),y=Float.parseFloat(pair[1]);
                        if(first)shape.moveTo(x,y);else shape.lineTo(x,y);
                        first=false;
                    }
                }
                icons.put(key,shape);
            }
            for(Iterator<String> it=hints.keys();it.hasNext();){
                String key=it.next();rules.put(key,Pattern.compile(hints.getString(key),Pattern.CASE_INSENSITIVE));
            }
        }catch(Exception e){throw new IllegalStateException("Missing device artwork",e);}
    }
    static String kind(Context ctx,String name,String link){
        load(ctx);
        for(Map.Entry<String,Pattern> entry:rules.entrySet())
            if(entry.getValue().matcher(name).find())return entry.getKey();
        return link.equals("Ethernet")?"ethernet":link.contains("GHz")?"wifi":"device";
    }
    NetworkIcon(Context ctx,String icon,int color){
        super(ctx);load(ctx);this.icon=icon;this.color=color;
        setImportantForAccessibility(IMPORTANT_FOR_ACCESSIBILITY_NO);
    }
    static void drawIcon(Canvas c,Paint p,String key,int color,float x,float y,float size){
        c.save();c.translate(x-size/2,y-size/2);c.scale(size/32,size/32);
        p.setStrokeWidth(2.2f);p.setStyle(Paint.Style.STROKE);p.setColor(color);
        p.setStrokeCap(Paint.Cap.ROUND);p.setStrokeJoin(Paint.Join.ROUND);
        c.drawPath(icons.get(key),p);c.restore();
    }
    @Override protected void onDraw(Canvas c){
        drawIcon(c,paint,icon,color,getWidth()/2f,getHeight()/2f,Math.min(getWidth(),getHeight()));
    }
}
