package com.rafaeltechhub.myxiaomirouter;

import android.app.Activity;
import android.graphics.*;
import android.graphics.pdf.PdfDocument;
import android.os.*;
import android.print.*;
import android.print.pdf.PrintedPdfDocument;
import android.view.View;
import android.widget.Toast;
import java.io.*;

final class PrintScreen extends PrintDocumentAdapter {
    private final Activity activity;
    private final Bitmap image;
    private PrintAttributes attrs;

    static void open(Activity a, View view) {
        PrintManager printer=(PrintManager)a.getSystemService(Activity.PRINT_SERVICE);
        if(printer==null || view.getHeight()<1 || view.getWidth()<1){
            Toast.makeText(a,"Printing unavailable",Toast.LENGTH_SHORT).show();
            return;
        }
        printer.print("MyXiaomiRouter",new PrintScreen(a,view),null);
    }

    private PrintScreen(Activity a,View view){
        activity=a;
        image=capture(view);
    }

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

    @Override public void onLayout(PrintAttributes old,PrintAttributes next,CancellationSignal signal,
                                  LayoutResultCallback callback,Bundle extras){
        if(signal.isCanceled()){callback.onLayoutCancelled();return;}
        attrs=next;
        callback.onLayoutFinished(new PrintDocumentInfo.Builder("MyXiaomiRouter.pdf")
            .setContentType(PrintDocumentInfo.CONTENT_TYPE_DOCUMENT).setPageCount(1).build(),!next.equals(old));
    }
    @Override public void onWrite(PageRange[] pages,ParcelFileDescriptor fd,CancellationSignal signal,
                                 WriteResultCallback callback){
        if(signal.isCanceled()){callback.onWriteCancelled();return;}
        PrintedPdfDocument pdf=new PrintedPdfDocument(activity,attrs);
        try(OutputStream stream=new ParcelFileDescriptor.AutoCloseOutputStream(fd)){
            PdfDocument.Page page=pdf.startPage(0);
            Rect area=page.getInfo().getContentRect();
            RectF box=new RectF(0,0,area.width(),area.height());
            Matrix matrix=new Matrix();
            matrix.setRectToRect(new RectF(0,0,image.getWidth(),image.getHeight()),box,Matrix.ScaleToFit.CENTER);
            page.getCanvas().drawBitmap(image,matrix,new Paint(Paint.FILTER_BITMAP_FLAG));
            pdf.finishPage(page);
            pdf.writeTo(stream);
            if(signal.isCanceled())callback.onWriteCancelled();
            else callback.onWriteFinished(new PageRange[]{new PageRange(0,0)});
        }catch(IOException | RuntimeException e){callback.onWriteFailed("Unable to print this screen.");}finally{pdf.close();}
    }
    @Override public void onFinish(){image.recycle();}
}
