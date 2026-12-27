package com.rafaeltechhub.myxiaomirouter;

import android.widget.EditText;
import org.json.*;
import java.util.*;
import static com.rafaeltechhub.myxiaomirouter.Advanced.*;

final class Quality {
    static final String BASE="misystem/",PATH=BASE+"qos_info";
    final Services ui;
    final RouterClient r;
    Quality(Services ui){this.ui=ui;r=ui.r;}
    static double amount(String s,double min,double max){
        check(s.matches("[0-9]{1,5}(\\.[0-9]{1,2})?"),"Enter a number with up to two decimal places.");
        double n=Double.parseDouble(s);
        check(n>=min&&n<=max,"Allowed range: "+min+" to "+max);
        return n;
    }
    static boolean unchanged(JSONObject d,JSONObject fresh)throws Exception{
        return same(d.getJSONObject("band"),fresh.getJSONObject("band"),"upload download")&&
            same(d.getJSONObject("status"),fresh.getJSONObject("status"),"on mode");
    }
    boolean ready(JSONObject d)throws Exception{return ui.single()&&unchanged(d,r.get(PATH));}
    static boolean near(JSONObject x,String key,double value){
        return Math.abs(x.optDouble(key,Double.NaN)-value)<.0001;
    }
    void show(JSONObject d)throws Exception{
        JSONObject status=d.getJSONObject("status"),band=d.getJSONObject("band");
        int on=status.getInt("on");
        check(on==0||on==1,"Unknown QoS status.");
        ui.title("Quality of service · "+(on==1?"On":"Off"));
        EditText up=ui.field("Upload (Mbps)",band.get("upload").toString());
        EditText down=ui.field("Download (Mbps)",band.get("download").toString());
        ui.button("Review bandwidth",()->{
            double u=amount(up.getText().toString(),.01,10000),v=amount(down.getText().toString(),8,10000);
            Map<String,String> p=new HashMap<>();
            p.put("manual","1");p.put("upload",""+u);p.put("download",""+v);
            ui.save(5,"Set "+v+" Mbps down and "+u+" Mbps up?",BASE+"set_band",p,false,()->ready(d),()->{
                JSONObject b=r.get(PATH).getJSONObject("band");return near(b,"upload",u)&&near(b,"download",v);
            });
        });
        String action=on==1?"Disable QoS":"Enable QoS";
        ui.button(action,()->{
            check(on==1||band.getDouble("upload")>0&&band.getDouble("download")>0,"Save bandwidth first.");
            ui.save(5,action+" for this network?",BASE+"qos_switch",Collections.singletonMap("on",""+(1-on)),true,
                ()->ready(d),()->r.get(PATH).getJSONObject("status").getInt("on")==1-on);
        });
        if(on==0)return;
        if(status.optInt("mode")!=3){
            ui.button("Enable per-device limits",()->ui.save(5,"Switch to per-device limits?",BASE+"qos_mode",
                Collections.singletonMap("mode","3"),true,()->ready(d),()->r.get(PATH).getJSONObject("status").getInt("mode")==3));
            return;
        }
        JSONObject guest=d.getJSONObject("guest");
        ui.title("Guest network share");
        EditText gu=ui.field("Upload (%)",""+Math.round(guest.getDouble("percent_up")*10000)/100.0);
        EditText gd=ui.field("Download (%)",""+Math.round(guest.getDouble("percent")*10000)/100.0);
        ui.button("Review guest share",()->{
            double u=amount(gu.getText().toString(),0,100)/100,v=amount(gd.getText().toString(),0,100)/100;
            Map<String,String> p=new HashMap<>();p.put("percent_up",""+u);p.put("percent",""+v);
            ui.save(5,"Set guest share to "+(100*v)+"% down and "+(100*u)+"% up?",BASE+"qos_guest",p,true,
                ()->ready(d)&&same(guest,r.get(PATH).getJSONObject("guest"),"percent_up percent"),()->{
                    JSONObject now=r.get(PATH).getJSONObject("guest");
                    return near(now,"percent_up",u)&&near(now,"percent",v);
                });
        });
        JSONArray rows=d.getJSONArray("list");
        for(int i=0;i<rows.length();i++){
            JSONObject row=rows.getJSONObject(i);
            if(row.optInt("port")==3)continue;
            String id=Services.mac(row);
            ui.button("Limits · "+id,()->limits(d,id,row.getJSONObject("qos")));
        }
    }
    static JSONArray payload(JSONArray rows,String id,double up,double down)throws Exception{
        JSONArray result=new JSONArray();boolean found=false;
        for(int i=0;i<rows.length();i++){
            JSONObject row=rows.getJSONObject(i);
            if(row.optInt("port")==3)continue;
            JSONObject limits=row.getJSONObject("qos");
            String mac=Services.mac(row);boolean selected=id.equals(mac);
            found|=selected;
            result.put(new JSONObject().put("mac",mac).put("maxup",selected?up:limits.getDouble("upmax"))
                .put("maxdown",selected?down:limits.getDouble("downmax")));
        }
        check(found,"Client unavailable.");return result;
    }
    void limits(JSONObject d,String id,JSONObject old)throws Exception{
        ui.pane.removeAllViews();((android.widget.ScrollView)ui.a.body.getParent()).scrollTo(0,0);
        ui.title(id);
        EditText up=ui.field("Max upload (KB/s)",old.get("upmax").toString());
        EditText down=ui.field("Max download (KB/s)",old.get("downmax").toString());
        ui.button("Review limits",()->{
            JSONObject band=d.getJSONObject("band");
            double u=amount(up.getText().toString(),0,128*band.getDouble("upload")),v=amount(down.getText().toString(),0,128*band.getDouble("download"));
            String json=payload(d.getJSONArray("list"),id,u,v).toString();
            ui.save(5,"Set "+id+" to "+v+" KB/s down and "+u+" KB/s up?",BASE+"qos_limits",Collections.singletonMap("data",json),false,
                ()->{
                    if(!ui.single())return false;
                    JSONObject now=r.get(PATH);
                    JSONArray rows=now.getJSONArray("list");
                    return unchanged(d,now)&&same(old,Services.find(rows,id).getJSONObject("qos"),"upmax downmax")&&
                        json.equals(payload(rows,id,u,v).toString());
                },()->{
                    JSONObject x=Services.find(r.get(PATH).getJSONArray("list"),id).getJSONObject("qos");
                    return near(x,"upmax",u)&&near(x,"downmax",v);
                });
        });
    }
}
