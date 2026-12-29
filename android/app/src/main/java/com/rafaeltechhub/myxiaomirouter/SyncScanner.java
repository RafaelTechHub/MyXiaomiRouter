package com.rafaeltechhub.myxiaomirouter;

import android.app.Activity;
import android.content.Intent;
import android.content.pm.PackageManager;
import android.hardware.Camera;
import android.os.Bundle;
import android.view.*;
import android.widget.*;
import com.google.zxing.*;
import com.google.zxing.common.HybridBinarizer;
import com.google.zxing.qrcode.QRCodeReader;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;

/** One private preview at a time. Never save a frame or launch the decoded text. */
@SuppressWarnings("deprecation")
public final class SyncScanner extends Activity implements SurfaceHolder.Callback {
    static final int REQUEST=793;
    private final ExecutorService worker=Executors.newSingleThreadExecutor();
    private SurfaceHolder surface;
    private Camera camera;
    private boolean active;
    private TextView hint;
    private int width,height;

    @Override public void onCreate(Bundle state){
        super.onCreate(state);
        setTitle("Scan name sync QR");
        LinearLayout layout=new LinearLayout(this);
        layout.setOrientation(LinearLayout.VERTICAL);
        hint=new TextView(this);
        hint.setText("Center the entire Name sync QR from your dashboard.");
        hint.setPadding(36,32,36,32);
        hint.setTextSize(17);
        layout.addView(hint);
        SurfaceView preview=new SurfaceView(this);
        preview.getHolder().addCallback(this);
        layout.addView(preview,new LinearLayout.LayoutParams(-1,0,1));
        Button cancel=new Button(this);
        cancel.setText("Cancel");
        cancel.setOnClickListener(v->finish());
        layout.addView(cancel);
        setContentView(layout);
        if(!allowed())requestPermissions(new String[]{android.Manifest.permission.CAMERA},1);
    }
    private boolean allowed(){
        return checkSelfPermission(android.Manifest.permission.CAMERA)==PackageManager.PERMISSION_GRANTED;
    }
    @Override public void onRequestPermissionsResult(int id,String[] names,int[] grants){
        super.onRequestPermissionsResult(id,names,grants);
        if(allowed())open();else unavailable();
    }
    private void unavailable(){
        close();
        Toast.makeText(this,"Camera unavailable. Paste the private sync code instead.",Toast.LENGTH_LONG).show();
        finish();
    }
    @Override protected void onResume(){super.onResume();active=true;open();}
    @Override protected void onPause(){active=false;close();super.onPause();}
    @Override protected void onDestroy(){worker.shutdownNow();super.onDestroy();}
    public void surfaceCreated(SurfaceHolder holder){surface=holder;open();}
    public void surfaceChanged(SurfaceHolder holder,int format,int w,int h){}
    public void surfaceDestroyed(SurfaceHolder holder){surface=null;close();}
    private void close(){
        if(camera!=null){
            Camera old=camera;
            camera=null;
            old.release();
        }
    }
    private void open(){
        if(!active||surface==null||camera!=null||!allowed()||isFinishing())return;
        try{
            Camera.CameraInfo info=new Camera.CameraInfo();
            int id=0;
            for(int i=0;i<Camera.getNumberOfCameras();i++){
                Camera.getCameraInfo(i,info);
                if(info.facing==Camera.CameraInfo.CAMERA_FACING_BACK){id=i;break;}
            }
            Camera.getCameraInfo(id,info);
            camera=Camera.open(id);
            int rotation=getWindowManager().getDefaultDisplay().getRotation()*90;
            camera.setDisplayOrientation(info.facing==Camera.CameraInfo.CAMERA_FACING_FRONT
                    ?(720-info.orientation-rotation)%360:(360+info.orientation-rotation)%360);
            Camera.Parameters params=camera.getParameters();
            if(params.getSupportedFocusModes().contains(Camera.Parameters.FOCUS_MODE_CONTINUOUS_PICTURE))
                params.setFocusMode(Camera.Parameters.FOCUS_MODE_CONTINUOUS_PICTURE);
            params.setPreviewFormat(android.graphics.ImageFormat.NV21);
            camera.setParameters(params);
            Camera.Size size=camera.getParameters().getPreviewSize();
            width=size.width;
            height=size.height;
            camera.setPreviewDisplay(surface);
            camera.startPreview();
            next();
        }catch(Exception failure){unavailable();}
    }
    private void next(){
        camera.setOneShotPreviewCallback((frame,source)->{
            if(source!=camera||source==null)return;
            int w=width,h=height;
            worker.execute(()->{
                String code=decode(frame,w,h);
                runOnUiThread(()->{
                    if(source!=camera)return;
                    if(code!=null&&code.startsWith("MX1|")){
                        setResult(RESULT_OK,new Intent().putExtra("sync",code));
                        close();
                        finish();
                    }else{
                        if(code!=null)hint.setText("Use Name sync → Create sync code on the dashboard.");
                        hint.postDelayed(()->{if(source==camera)next();},180);
                    }
                });
            });
        });
    }
    static String decode(byte[] frame,int w,int h){
        try{
            LuminanceSource pixels=new PlanarYUVLuminanceSource(frame,w,h,0,0,w,h,false);
            return new QRCodeReader().decode(new BinaryBitmap(new HybridBinarizer(pixels))).getText();
        }catch(ReaderException|RuntimeException unreadable){return null;}
    }
}
