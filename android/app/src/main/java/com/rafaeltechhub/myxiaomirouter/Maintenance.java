package com.rafaeltechhub.myxiaomirouter;

import android.app.*;
import android.content.*;
import android.net.Uri;
import android.widget.*;
import java.io.*;
import java.util.*;
import java.util.concurrent.Callable;
import org.json.*;
import static com.rafaeltechhub.myxiaomirouter.WanSettings.check;

final class Maintenance {
    static final String MI="misystem/", SYS="xqsystem/";
    static final String[] KEYS={"mi_wifi_info","mi_network_info","mi_lan_info","mi_basic_info"};
    static final String[] LABELS={"Wi-Fi credentials","Internet and WAN credentials","LAN and DHCP","Router name and administrator password"};
    final MainActivity a;
    final RouterClient r;
    final LinearLayout card;
    final String warning;
    Maintenance(MainActivity a){
        this.a=a;r=a.router;
        warning=r.secure?"":" HTTP is unencrypted. Only proceed on a trusted private network.";
        card=a.card("Backup & restore");
        a.text(card,"Archives contain passwords. Choose private storage and restore only your own trusted backup."+warning,14,a.ink,false);
        a.button(card,"Create backup",true,()->pick(710));
        a.button(card,"Review backup",false,()->pick(711));
        LinearLayout update=a.card("Firmware · RN02");
        a.text(update,"Back up first. Installation restarts the router. Keep power connected. New versions may open in read-only mode.",14,a.ink,false);
        a.button(update,"Inspect firmware",false,()->pick(712));
        a.button(update,"Check online",false,()->a.confirm("Check Xiaomi for updates?","The router will contact Xiaomi.",this::cloud));
        a.button(update,"Update status",false,()->a.run("Reading progress…",()->r.get(SYS+"upgrade_status"),this::progress));
        LinearLayout power=a.card("Router power");
        action(power,"Restart","reboot?client=web","All devices will disconnect temporarily.");
        action(power,"Shut down","shutdown","Physical access is required to turn the router back on.");
        action(power,"Factory reset","reset?format=0","Erases all settings and passwords. Back up first.");
    }
    void action(LinearLayout parent,String label,String endpoint,String warning){
        a.button(parent,label,false,()->a.confirm(label+" "+r.host+"?",warning,()->{
            Runnable apply=()->a.run(label+"…",()->{r.supported();return r.get(SYS+endpoint);},result->{a.logout();a.notice.setText(label+" requested.");});
            if(!label.equals("Factory reset")){apply.run();return;}
            EditText input=new EditText(a);input.setHint("Type RESET");
            new AlertDialog.Builder(a).setTitle("Erase all router settings?").setView(input).setNegativeButton("Cancel",null)
                .setPositiveButton("Erase",(dialog,id)->{if("RESET".equals(input.getText().toString())&&a.router==r)apply.run();}).show();
        }));
    }
    void pick(int code){
        Intent intent=new Intent(code==710?Intent.ACTION_CREATE_DOCUMENT:Intent.ACTION_OPEN_DOCUMENT);
        intent.setType(code==710?"application/gzip":"*/*").addCategory(Intent.CATEGORY_OPENABLE);
        if(code==710)intent.putExtra(Intent.EXTRA_TITLE,"Xiaomi-"+System.currentTimeMillis()+".tar.gz");
        a.picker=this;
        try{a.startActivityForResult(intent,code);}
        catch(ActivityNotFoundException e){a.picker=null;a.notice.setText("Install a document picker to continue.");}
    }
    interface Reader<T>{T read(File file)throws Exception;}
    <T>T local(Uri uri,boolean rom,Reader<T> reader)throws Exception{
        File file=File.createTempFile("mxr-",rom?".bin":".gz",a.getCacheDir());
        try{
            try(InputStream in=a.getContentResolver().openInputStream(uri);OutputStream out=new FileOutputStream(file)){
                byte[] chunk=new byte[65536];
                int size=0;
                for(int n;(n=in.read(chunk))!=-1;){
                    size+=n;
                    check(size<=(rom?Firmware.MAX:16*1024*1024),"File exceeds the size limit.");
                    out.write(chunk,0,n);
                }
                check(size>0,"Empty file.");
            }
            return reader.read(file);
        }finally{file.delete();}
    }
    void selected(int code,Uri uri){
        if(r!=a.router||uri==null||!"content".equals(uri.getScheme()))return;
        if(code==710)a.run("Creating backup…",()->{
            r.supported();
            String file=r.get(MI+"c_backup?keys="+String.join("%2C",KEYS)).getString("file");
            check(file.endsWith(".gz")&&!file.contains(".."),"Unexpected archive name.");
            byte[] archive=r.logArchive(file);
            check(archive.length>10&&archive[0]==31&&(archive[1]&255)==139,"Invalid backup response.");
            try(OutputStream out=a.getContentResolver().openOutputStream(uri,"wt")){out.write(archive);}
            try(InputStream in=a.getContentResolver().openInputStream(uri)){
                byte[] b=new byte[8192];int i=0;
                for(int n;(n=in.read(b))!=-1;)for(int j=0;j<n;j++)
                    check(i<archive.length&&b[j]==archive[i++],"Backup verification failed.");
                check(i==archive.length,"Incomplete backup.");
            }
            return archive.length;
        },size->a.notice.setText("Backup verified · "+size+" bytes"));
        else if(code==711)a.confirm("Upload for review?","The archive will be sent to "+r.host+" for section selection. No settings are applied yet."+warning,
            ()->a.run("Staging archive…",()->local(uri,false,f->stage(f,null)),review->choose(uri,review)));
        else a.run("Checking firmware…",()->local(uri,true,Firmware::inspect),fw->
            a.confirm("RN02 release "+fw.version,"SHA-256\n"+fw.hash+"\n\nCompare with a trusted source. Format checks cannot prove authenticity. Continue to installation review?"+warning,
            ()->a.confirm("Install "+fw.version+" on "+r.host+"?","This will interrupt the entire network. Keep power connected and the app open.",
            ()->perform("Uploading firmware…",()->local(uri,true,f->install(f,fw))))));
    }
    static final class Review {
        final String hash;
        final List<String> keys=new ArrayList<>(),labels=new ArrayList<>();
        Review(String hash,JSONArray available)throws Exception{
            this.hash=hash;
            for(int i=0;i<KEYS.length;i++)for(int j=0;j<available.length();j++)
                if(KEYS[i].equals(available.optString(j))){keys.add(KEYS[i]);labels.add(LABELS[i]);break;}
            check(!keys.isEmpty(),"No supported backup sections.");
        }
    }
    Review stage(File file,String expected)throws Exception{
        try(InputStream in=new FileInputStream(file)){
            check(in.read()==31&&in.read()==139,"Select a Xiaomi gzip backup.");
        }
        String hash=Firmware.digest(file);
        check(expected==null||expected.equals(hash),"The backup changed. Review it again.");
        JSONObject reply=r.upload(file,false,"config.tar.gz");
        return new Review(hash,reply.getJSONObject("des").getJSONArray("keys"));
    }
    void choose(Uri uri,Review review){
        boolean[] checked=new boolean[review.keys.size()];
        new AlertDialog.Builder(a).setTitle("Restore sections").setMultiChoiceItems(review.labels.toArray(new String[0]),checked,
            (dialog,i,on)->checked[i]=on).setNegativeButton("Cancel",null).setPositiveButton("Review",(dialog,id)->{
                List<String> selected=new ArrayList<>(),labels=new ArrayList<>();
                for(int i=0;i<checked.length;i++)if(checked[i]){selected.add(review.keys.get(i));labels.add(review.labels.get(i));}
                if(selected.isEmpty()){a.notice.setText("No sections selected. Nothing restored.");return;}
                a.confirm("Restore to "+r.host+"?",String.join("\n",labels)+"\n\nThese settings will be replaced. You may need to reconnect or use a different password.",
                    ()->perform("Restoring…",()->local(uri,false,f->{
                        Review fresh=stage(f,review.hash);
                        check(fresh.keys.containsAll(selected),"Available sections changed.");
                        r.supported();
                        return r.get(MI+"c_restore?keys="+String.join("%2C",selected));
                    })));
            }).show();
    }
    JSONObject install(File file,Firmware expected)throws Exception{
        Firmware fresh=Firmware.inspect(file);
        check(expected.hash.equals(fresh.hash),"Firmware changed. Inspect again.");
        String page=r.upgradePage();
        check(page.contains("xqsystem/upload_rom")&&page.contains("\"infileupload\":\"1\""),"Firmware upload unavailable.");
        JSONObject result=r.upload(file,true,"miwifi_rn02_firmware_"+fresh.hash.substring(0,5)+"_"+fresh.version+".bin");
        check(!result.has("downgrade")||Arrays.asList("0","false").contains(result.optString("downgrade","")),"Router reported a downgrade. Installation stopped.");
        check(a.visible&&r==a.router,"Upload complete. Return to the app and review again before installing.");
        return r.get(SYS+"flash_rom?custom=1");
    }
    void perform(String label,Callable<JSONObject> work){
        if(a.router!=r||!a.visible)return;
        a.run(label,work,result->{
            a.logout();
            new AlertDialog.Builder(a).setTitle("Request accepted").setMessage("Keep the router powered. Reconnect after restart and verify the settings or firmware version.").setPositiveButton("OK",null).show();
        });
    }
    String offer()throws Exception{
        JSONObject reply=r.get(SYS+"check_rom_update");
        if(reply.getInt("needUpdate")==0)return "";
        String version=reply.getString("version");
        check(reply.getInt("needUpdate")==1&&Firmware.compare(version)>0,"No compatible newer release.");
        return version+" · "+reply.optLong("fileSize")+" bytes";
    }
    void cloud(){
        a.run("Checking Xiaomi…",this::offer,version->{
            if(version.isEmpty()){a.notice.setText("No newer release reported.");return;}
            a.confirm("Download "+version+"?","Keep this screen open. Use Update status to check progress and approve installation.",()->
                a.run("Starting download…",()->{
                    r.supported();check(version.equals(offer()),"Update offer changed.");
                    r.get(SYS+"upgrade_rom?needpermission=1");return r.get(SYS+"upgrade_status");
                },this::progress));
        });
    }
    void progress(JSONObject state){
        int s=state.optInt("status",-1);
        if(s==3){
            a.notice.setText("Downloading · "+Math.max(0,Math.min(100,state.optInt("percent")))+"% · Recheck with Update status");
            new AlertDialog.Builder(a).setTitle("Downloading · "+state.optInt("percent")+"%").setNegativeButton("Keep downloading",null).setPositiveButton("Stop download",(dialog,id)->
                a.run("Cancelling…",()->{
                    r.supported();check(r.get(SYS+"upgrade_status").getInt("status")==3,"Download already ended.");return r.get(SYS+"cancel");
                },reply->a.notice.setText("Cancellation requested."))).show();
        }else if(s==5||s==11||s==12){
            a.confirm("Install downloaded firmware?","Only approve an update you initiated. All connections will restart. Keep power connected.",
                ()->perform("Approving update…",()->{
                    r.supported();check(r.get(SYS+"upgrade_status").getInt("status")==s,"Update state changed. Check again.");
                    return r.get(SYS+"flash_permission");
                }));
        }else a.notice.setText(s==0?"No active update.":s>=6&&s<=10?"Update failed · router code "+s:"Check update status again shortly.");
    }
}
