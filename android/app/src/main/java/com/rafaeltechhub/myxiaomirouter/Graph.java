package com.rafaeltechhub.myxiaomirouter;

import android.content.Context;
import android.graphics.*;
import android.view.View;
import java.util.*;

final class Graph extends View {
    final Paint pen=new Paint(Paint.ANTI_ALIAS_FLAG);
    final Paint symbol=new Paint(Paint.ANTI_ALIAS_FLAG);
    final boolean dark;
    final float density;
    final List<double[]> history;
    final Snapshot map;
    final int blue=0xff398bfa,green=0xff0bb295;
    Graph(Context ctx, boolean dark,List<double[]> history,Snapshot map){
        super(ctx);
        if(map!=null)NetworkIcon.load(ctx);
        this.dark=dark;this.history=history;this.map=map;
        density=getResources().getDisplayMetrics().density;
        setContentDescription(map==null?"Recent download and upload rates":"Open connected devices");
    }
    void text(Canvas c,String s,float x,float y,int color,float size,Paint.Align align){
        pen.setTextAlign(align);pen.setTextSize(size);pen.setColor(color);pen.setStyle(Paint.Style.FILL);
        c.drawText(s,x,y,pen);
    }
    void line(Canvas c,float x,float y,float u,float v,int color,float width){
        pen.setColor(color);pen.setStrokeWidth(width);c.drawLine(x,y,u,v,pen);
    }
    void node(Canvas c,float x,float y,float width,String title,String sub,int color){
        pen.setColor(dark?0xff213858:0xffedf5ff);
        c.drawRoundRect(x-width/2,y,x+width/2,y+46,11,11,pen);
        text(c,title,x,y+18,dark?0xffe4efff:0xff122f57,12,Paint.Align.CENTER);
        text(c,sub,x,y+35,color,11,Paint.Align.CENTER);
    }
    @Override protected void onDraw(Canvas c){
        c.scale(density,density);
        float w=getWidth()/density,h=getHeight()/density;
        int muted=dark?0xffb1c5e3:0xff526b8f,grid=dark?0xff385273:0xffd6e4f6;
        if(map!=null){
            float center=w/2;
            boolean dual=!map.wan2.isEmpty();
            for(int i=0;i<(dual?2:1);i++){
                float x=dual?w*(i==0?.25f:.75f):center;
                String link=(i==0?map.wan1:map.wan2).get("Link");
                line(c,x,46,x,57,blue,2);line(c,x,57,center,57,blue,2);
                String title="WAN"+(i+1);
                if(getContext() instanceof MainActivity)
                    title=((MainActivity)getContext()).wanTitle(title);
                pen.setTextSize(12);
                if(pen.measureText(title)>w*.46f-12){
                    int end=pen.breakText(title,true,Math.max(0,w*.46f-28),null);
                    title=title.substring(0,Math.max(4,end))+"…";
                }
                node(c,x,0,w*.46f,title,link,"Disconnected".equals(link)?0xffe45546:muted);
            }
            line(c,center,57,center,135,blue,2);
            pen.setColor(0xffc34e13);c.drawRoundRect(center-76,68,center+76,115,14,14,pen);
            NetworkIcon.drawIcon(c,symbol,"router",Color.WHITE,center-53,91,30);
            text(c,"Xiaomi router",center+15,88,Color.WHITE,14,Paint.Align.CENTER);
            text(c,map.hasClients?map.devices.size()+" devices":"Clients unknown",center+15,104,0xffdcecff,11,Paint.Align.CENTER);
            String[] names={"Ethernet","2.4 GHz","5 GHz","Other"};
            int[] count=new int[4];
            for(Snapshot.Device d:map.devices)for(int i=0;i<4;i++)if(d.link.equals(names[i]))count[i]++;
            int n=count[3]>0?4:3;
            line(c,w/(2*n),135,w-w/(2*n),135,blue,2);
            for(int i=0;i<n;i++){
                float x=w*(i+.5f)/n;
                line(c,x,135,x,148,blue,2);
                pen.setStyle(Paint.Style.FILL);pen.setColor(dark?0xff213858:0xffedf5ff);
                c.drawRoundRect(x-w/n/2+2,148,x+w/n/2-2,202,8,8,pen);
                NetworkIcon.drawIcon(c,symbol,i==0?"ethernet":i==3?"device":"wifi",blue,x-8,165,21);
                text(c,map.hasClients?String.valueOf(count[i]):"—",x+12,169,muted,12,Paint.Align.CENTER);
                text(c,names[i],x,191,muted,10,Paint.Align.CENTER);
            }
            return;
        }
        if(history.isEmpty()){text(c,"Waiting for a reading…",w/2,h/2,muted,13,Paint.Align.CENTER);return;}
        double max=1;
        for(double[] point:history)max=Math.max(max,Math.max(point[1],point[2]));
        double start=history.get(0)[0],end=history.get(history.size()-1)[0];
        double span=Math.max(1,end-start);
        for(int i=0;i<=3;i++){
            float y=25+(h-53)*i/3;
            line(c,0,y,w,y,grid,1);
        }
        text(c,MainActivity.rate(max),1,15,muted,11,Paint.Align.LEFT);
        text(c,String.format(Locale.US,"%.0f s ago",(end-start)/1000),1,h-6,muted,11,Paint.Align.LEFT);
        text(c,"Now",w-1,h-6,muted,11,Paint.Align.RIGHT);
        for(int j=1;j<=2;j++){
            float px=0,py=0;int index=0,color=j==1?blue:green;
            for(double[] p:history){
                float x=4+(w-9)*(float)(1-(end-p[0])/span), y=h-28-(h-53)*(float)(p[j]/max);
                if(index++>0)line(c,px,py,x,y,color,2.5f);
                px=x;py=y;
            }
            pen.setColor(color);c.drawCircle(px,py,4,pen);
        }
    }
}
