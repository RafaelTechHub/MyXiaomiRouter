package com.rafaeltechhub.myxiaomirouter;

import android.app.AlertDialog;
import android.graphics.Bitmap;
import android.widget.*;
import com.google.zxing.*;
import com.google.zxing.common.BitMatrix;
import com.google.zxing.qrcode.*;
import com.google.zxing.qrcode.decoder.ErrorCorrectionLevel;
import java.util.*;
import org.json.*;
import static com.rafaeltechhub.myxiaomirouter.Advanced.*;

/** QR generation stays entirely on the phone. */
final class WifiCode {
    static String escape(String s){
        StringBuilder out=new StringBuilder();
        for(char ch:s.toCharArray()){
            if("\\;,:\"".indexOf(ch)>=0)out.append('\\');
            out.append(ch);
        }
        return out.toString();
    }
    static String payload(String ssid,String key,String type,boolean hidden){
        check(!ssid.isEmpty()&&ssid.getBytes(java.nio.charset.StandardCharsets.UTF_8).length<=32&&
            !ssid.matches("(?s).*\\p{Cc}.*"),"Enter an existing Wi-Fi name.");
        check(Arrays.asList("WPA","SAE","nopass").contains(type),"Unsupported Wi-Fi security.");
        int bytes=key.getBytes(java.nio.charset.StandardCharsets.UTF_8).length;
        boolean open=type.equals("nopass");
        check(open||(bytes>=8&&bytes<=63&&!key.matches("[*•●]+")&&!key.matches("(?s).*\\p{Cc}.*")),"Enter the current network password.");
        return "WIFI:T:"+type+";S:"+escape(ssid)+";"+(open?"":"P:"+escape(key)+";")+(hidden?"H:true;":"")+";";
    }
    static BitMatrix matrix(String payload,int size)throws WriterException{
        Map<EncodeHintType,Object> hints=new EnumMap<>(EncodeHintType.class);
        hints.put(EncodeHintType.CHARACTER_SET,"UTF-8");
        hints.put(EncodeHintType.ERROR_CORRECTION,ErrorCorrectionLevel.M);
        return new QRCodeWriter().encode(payload,BarcodeFormat.QR_CODE,size,size,hints);
    }
    static void reveal(MainActivity a,String name,String value){
        a.confirm("Show code for "+name+"?","Anyone who sees this code can read the password and join the network.",()->{
            try{
                int n=Math.min(960,a.getResources().getDisplayMetrics().widthPixels-a.dp(64));
                BitMatrix grid=matrix(value,n);
                int[] pixels=new int[n*n];
                for(int y=0;y<n;y++)for(int x=0;x<n;x++)pixels[y*n+x]=grid.get(x,y)?0xff000000:0xffffffff;
                Bitmap bitmap=Bitmap.createBitmap(pixels,n,n,Bitmap.Config.ARGB_8888);
                ImageView image=new ImageView(a);
                image.setImageBitmap(bitmap);image.setAdjustViewBounds(true);image.setContentDescription("Wi-Fi QR code for "+name);
                AlertDialog dialog=new AlertDialog.Builder(a).setTitle(name).setView(image).setPositiveButton("Hide",null).create();
                dialog.setOnDismissListener(d->{image.setImageDrawable(null);bitmap.recycle();});
                dialog.getWindow().addFlags(android.view.WindowManager.LayoutParams.FLAG_SECURE);
                dialog.show();
            }catch(Exception e){a.notice.setText("Unable to display the Wi-Fi code.");}
        });
    }
    static void show(Services ui,JSONObject wifi)throws Exception{
        MainActivity a=ui.a;
        ui.title("Join a wireless network");
        ui.note("A shared network name leaves the band choice to the router and device. Codes are generated locally.");
        JSONArray radios=wifi.optJSONArray("info");
        Set<String> seen=new HashSet<>();
        for(int i=0;radios!=null&&i<radios.length();i++){
            JSONObject x=radios.getJSONObject(i);
            if(x.optInt("status")!=1)continue;
            String name=decode(x.getString("ssid")),mode=x.optString("encryption");
            String type=mode.equals("ccmp")?"SAE":mode.equals("psk2")||mode.equals("psk2+ccmp")?"WPA":
                mode.equals("none")||mode.equals("open")?"nopass":"";
            if(type.isEmpty()||!seen.add(name))continue;
            String key=x.optString("password","");
            boolean hidden=x.optInt("hidden")==1;
            if(!type.equals("nopass")&&(key.isEmpty()||key.matches("[*•●]+"))){
                ui.note(name+" · Password withheld. Use manual entry below.");continue;
            }
            ui.button("Show QR · "+name,()->reveal(a,name,payload(name,key,type,hidden)));
        }
        ui.title("Guest or manual Wi-Fi");
        ui.note("Use an existing network. This does not create or change a guest network.");
        EditText name=ui.field("Network name","");
        TextView security=new Providers(ui).choose("Security",new String[]{"WPA2 or mixed","WPA3 only","Open"},0);
        EditText password=a.input(ui.pane,"Current password","",true);
        android.widget.Switch hidden=new android.widget.Switch(a);hidden.setText("Hidden network");hidden.setTextColor(a.ink);ui.pane.addView(hidden);
        ui.button("Show guest QR",()->{
            String mode=security.getText().toString(),ssid=name.getText().toString();
            String type=mode.equals("Open")?"nopass":mode.equals("WPA3 only")?"SAE":"WPA";
            reveal(a,ssid,payload(ssid,password.getText().toString(),type,hidden.isChecked()));
            password.setText("");
        });
    }
}
