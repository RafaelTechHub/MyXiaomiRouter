package com.rafaeltechhub.myxiaomirouter;

import android.graphics.*;
import android.view.View;

final class ScreenCapture {
    static void redact(View v,View root,Canvas canvas){
        if(!v.isShown())return;
        if(v instanceof android.widget.EditText &&
            (((android.widget.EditText)v).getInputType()&android.text.InputType.TYPE_MASK_VARIATION)==android.text.InputType.TYPE_TEXT_VARIATION_PASSWORD){
            int[] start=new int[2],pos=new int[2];
            root.getLocationInWindow(start);v.getLocationInWindow(pos);
            int x=pos[0]-start[0],y=pos[1]-start[1];
            Paint paint=new Paint();paint.setColor(0xff334155);
            canvas.drawRect(x,y,x+v.getWidth(),y+v.getHeight(),paint);
        }
        if(v instanceof android.view.ViewGroup){
            android.view.ViewGroup group=(android.view.ViewGroup)v;
            for(int i=0;i<group.getChildCount();i++)redact(group.getChildAt(i),root,canvas);
        }
    }
    static Bitmap capture(View view){
        float scale=Math.min(1f,2000f/Math.max(view.getWidth(),view.getHeight()));
        Bitmap image=Bitmap.createBitmap(Math.max(1,Math.round(scale*view.getWidth())),
                Math.max(1,Math.round(scale*view.getHeight())), Bitmap.Config.ARGB_8888);
        Canvas canvas=new Canvas(image);
        canvas.scale(scale,scale);
        view.draw(canvas);
        redact(view,view,canvas);
        return image;
    }
}
