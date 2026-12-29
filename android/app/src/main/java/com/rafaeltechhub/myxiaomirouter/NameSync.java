package com.rafaeltechhub.myxiaomirouter;

import android.app.AlertDialog;
import android.content.SharedPreferences;
import android.widget.EditText;
import java.io.*;
import java.net.*;
import java.nio.charset.StandardCharsets;
import java.util.*;
import javax.net.ssl.HttpsURLConnection;
import org.json.JSONObject;

/** Foreground-only label synchronization. No router login or work scheduler. */
final class NameSync {
    private final MainActivity a;
    private boolean running;
    private String status="";
    private final Runnable poll=()->start(null);
    NameSync(MainActivity activity){a=activity;}

    static String[] parse(String code,String host){
        String[] p=code.trim().split("\\|",-1);
        if(p.length!=5||!p[0].equals("MX1")||!p[2].equals(host)
                ||!p[3].matches("[0-9a-f]{64}")||!p[4].matches("[0-9a-f]{64}"))
            throw new IllegalArgumentException();
        RouterClient.validateHost(p[1]);
        return p;
    }
    static boolean valid(String key,String value){
        boolean wan=key.equals("WAN1")||key.equals("WAN2");
        return (wan||key.matches("(?:[0-9A-F]{2}:){5}[0-9A-F]{2}"))
                &&!key.equals("00:00:00:00:00:00")&&!key.equals("FF:FF:FF:FF:FF:FF")
                &&value.codePointCount(0,value.length())<=(wan?24:48)
                &&value.codePoints().noneMatch(x->Character.isISOControl(x)||Character.getType(x)==Character.FORMAT);
    }
    static Map<String,String> send(String code,String host,boolean first,Map<String,String> changes)throws Exception{
        String[] p=parse(code,host);
        String origin="https://"+p[1]+":8443";
        HttpsURLConnection c=(HttpsURLConnection)new URL(origin+"/api/names/"+host).openConnection(Proxy.NO_PROXY);
        try{
            c.setSSLSocketFactory(RouterClient.factory(p[3].toUpperCase(Locale.ROOT),null));
            c.setConnectTimeout(5000);c.setReadTimeout(5000);
            c.setInstanceFollowRedirects(false);
            c.setRequestMethod("POST");c.setDoOutput(true);
            c.setRequestProperty("Authorization","Bearer "+p[4]);
            c.setRequestProperty("Origin",origin);
            c.setRequestProperty("Content-Type","application/json");
            byte[] body=new JSONObject().put("first",first).put("values",new JSONObject(changes))
                    .toString().getBytes(StandardCharsets.UTF_8);
            c.setFixedLengthStreamingMode(body.length);
            try(OutputStream stream=c.getOutputStream()){stream.write(body);}
            if(c.getResponseCode()!=200)throw new IOException();
            ByteArrayOutputStream out=new ByteArrayOutputStream();
            try(InputStream input=c.getInputStream()){
                byte[] chunk=new byte[4096];int n;
                while((n=input.read(chunk))!=-1){
                    if(out.size()+n>524288)throw new IOException();
                    out.write(chunk,0,n);
                }
            }
            JSONObject data=new JSONObject(out.toString("UTF-8"));
            if(data.length()>1024)throw new IOException();
            Map<String,String> result=new HashMap<>();
            for(Iterator<String> i=data.keys();i.hasNext();){
                String k=i.next();Object v=data.get(k);
                if(!(v instanceof String)||!valid(k,(String)v))throw new IOException();
                result.put(k,(String)v);
            }
            return result;
        }finally{c.disconnect();}
    }
    private String connection(String host){return "labelHub."+host;}
    private String local(String host,String key){
        return (key.startsWith("WAN")?"uplink.":"device.")+host+"."+key;
    }
    private Map<String,String> collect(String host,boolean pending){
        Map<String,String> result=new HashMap<>();
        String[] groups=pending?new String[]{"pending."}:new String[]{"uplink.","device."};
        for(Map.Entry<String,?> entry:a.prefs.getAll().entrySet()){
            for(String group:groups){
                String prefix=group+host+".";
                if(!entry.getKey().startsWith(prefix)||!(entry.getValue() instanceof String))continue;
                String key=entry.getKey().substring(prefix.length()),v=(String)entry.getValue();
                if(valid(key,v))result.put(key,v);
            }
        }
        return result;
    }
    void save(String id,String value){
        String host=a.router.host;
        String key=id.substring(id.lastIndexOf('.')+1);
        if(!valid(key,value)){a.notice.setText("Invalid display name");return;}
        SharedPreferences.Editor editor=a.prefs.edit();
        if(value.isEmpty())editor.remove(id);else editor.putString(id,value);
        editor.putString("pending."+host+"."+key,value).apply();
        start(null);
    }
    void pause(){a.main.removeCallbacks(poll);}
    void start(String join){
        pause();
        if(a.router==null||!a.visible)return;
        String host=a.router.host,old=a.prefs.getString(connection(host),"");
        boolean first=join!=null;
        String code=first?join.trim():old;
        if(!first&&code.isEmpty())return;
        if(running){a.main.postDelayed(poll,5000);return;}
        Map<String,String> changes=collect(host,!first);
        if(first)changes.putAll(collect(host,true));
        running=true;
        if(first)a.notice.setText("Connecting to name hub…");
        a.io.execute(()->{
            Map<String,String> received=null;
            try{received=send(code,host,first,changes);}catch(Exception ignored){}
            final Map<String,String> result=received;
            a.main.post(()->{
                running=false;
                if(a.isDestroyed()||!a.prefs.getString(connection(host),"").equals(old))return;
                boolean same=a.router!=null&&a.router.host.equals(host);
                boolean changed=false;
                if(result!=null){
                    SharedPreferences.Editor editor=a.prefs.edit().putString(connection(host),code);
                    Map<String,String> pending=collect(host,true);
                    for(Map.Entry<String,String> e:result.entrySet()){
                        String k=e.getKey(),v=e.getValue(),id=local(host,k);
                        if(pending.containsKey(k)&&!pending.get(k).equals(changes.get(k)))continue;
                        changed|=!a.prefs.getString(id,"").equals(v);
                        if(v.isEmpty())editor.remove(id);else editor.putString(id,v);
                        editor.remove("pending."+host+"."+k);
                    }
                    editor.apply();
                }
                if(!same||!a.visible)return;
                status=result!=null?"Names synchronized":first?"Check the code and hub address":"Offline · will retry";
                if(!a.busy&&(first||changed)){
                    if(first||a.tab==0)a.draw();
                    a.notice.setText(status);
                }
                if(!first||result!=null)a.main.postDelayed(poll,60000);
            });
        });
    }
    void scanned(String code){
        String host=a.router.host;
        String hub;
        try{hub=parse(code,host)[1];}
        catch(RuntimeException invalid){
            android.widget.Toast.makeText(a,"Use the Name sync QR for "+host,android.widget.Toast.LENGTH_LONG).show();
            return;
        }
        a.confirm("Pair with "+hub+"?",
            "Check this address against your dashboard. Share names and device MAC addresses for "+host+
            ". Existing hub names take priority on first sync.",()->{
                if(a.router!=null&&host.equals(a.router.host)&&!a.prefs.contains(connection(host)))start(code);
            });
    }
    void settings(){
        String host=a.router.host,key=connection(host);
        boolean paired=a.prefs.contains(key);
        android.widget.LinearLayout panel=a.card("Name sync");
        a.text(panel,paired?(status.isEmpty()?"Connected to name hub":status):
                "Share WAN names and device nicknames with a LAN or Raspberry Pi dashboard.",14,a.muted,false);
        if(paired){
            a.button(panel,"Disconnect name sync",false,()->a.confirm("Disconnect?","Keep the names already on this phone.",()->{
                pause();a.prefs.edit().remove(key).apply();status="";a.draw();
            }));
            return;
        }
        a.button(panel,"Scan QR code",true,()->a.startActivityForResult(
                new android.content.Intent(a,SyncScanner.class),SyncScanner.REQUEST));
        a.button(panel,"Connect to name hub",false,()->{
            EditText input=new EditText(a);
            input.setSingleLine();input.setHint("Private sync code");
            input.setInputType(129);input.setSaveEnabled(false);
            new AlertDialog.Builder(a).setTitle("Name sync").setMessage(
                "Paste a code from the dashboard. Shares names and device MAC addresses. Existing hub names win on first connection.")
                .setView(input).setNegativeButton("Cancel",null)
                .setPositiveButton("Connect",(d,i)->start(input.getText().toString())).show();
        });
    }
}
