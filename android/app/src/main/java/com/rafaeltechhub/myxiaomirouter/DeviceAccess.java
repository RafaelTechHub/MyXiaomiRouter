package com.rafaeltechhub.myxiaomirouter;

import android.app.AlertDialog;
import java.util.*;
import org.json.*;

final class DeviceAccess {
    static final String FILTER="xqnetwork/wifi_macfilter_info";
    static final String WAN="xqsystem/set_mac_filter";
    static void check(boolean ok)throws WanSettings.Problem{
        WanSettings.check(ok,"Device or access rules changed. Refresh the map.");
    }
    static int permission(JSONArray clients,Snapshot.Device device,String self)throws Exception{
        String id=Filters.address(device.mac);
        JSONObject target=null;
        for(int i=0;i<clients.length();i++){
            JSONObject row=clients.getJSONObject(i);
            if(id.equalsIgnoreCase(row.optString("mac").replace('-',':'))){
                check(target==null);
                target=row;
            }
        }
        check(target!=null&&device.manageable&&Services.mac(target).equals(id));
        Snapshot.Device current=new Snapshot.Device(target);
        check(current.manageable&&current.ip.equals(device.ip)&&!Snapshot.DASH.equals(current.ip)
            &&current.link.equals(device.link)&&current.access.equals(device.access));
        int value=Services.allowed(target,self);
        check(value==0||value==1);
        return value;
    }
    static Set<String> members(JSONObject reply)throws Exception{
        check("0".equals(reply.optString("model"))&&"1".equals(reply.optString("enable"))
            &&reply.optJSONArray("macfilter")!=null);
        return Filters.list(reply,false);
    }
    static void open(MainActivity a,Snapshot.Device d){
        RouterClient r=a.router;
        a.run("Checking device access…",()->{
            permission(r.get(Services.DEV).getJSONArray("list"),d,r.clientMac);
            if(d.link.endsWith("GHz")){
                try{return members(r.get(FILTER));}catch(Exception unavailable){/* Independent permission. */}
            }
            return (Set<String>)null;
        },list->{
            boolean block=d.access.equals("Allowed");
            String internet=block?"Block internet":"Allow internet";
            boolean remove=list!=null&&list.contains(d.mac.toUpperCase(Locale.US));
            String wireless=remove?"Remove Wi-Fi block":"Block Wi-Fi";
            String[] choices=list==null?new String[]{internet}:new String[]{internet,wireless};
            new AlertDialog.Builder(a).setTitle(a.display(d)).setNegativeButton("Cancel",null)
                .setItems(choices,(dialog,index)->{
                    String warning=index==0?"Local network access stays available.":
                        "A blocked device may disappear. To undo, open Router → Wi-Fi filter and remove this MAC.";
                    a.confirm(choices[index]+"?",a.display(d)+" · "+d.mac+"\n"+warning,()->
                        a.run("Verifying rule…",()->{
                            save(r,d,index==0?null:list);
                            return true;
                        },ok->a.load(r,null,null)));
                }).show();
        });
    }
    static void save(RouterClient r,Snapshot.Device d,Set<String> before)throws Exception{
        int previous=permission(r.get(Services.DEV).getJSONArray("list"),d,r.clientMac);
        String id=Filters.address(d.mac);
        Map<String,String> p=new LinkedHashMap<>();
        p.put("mac",id);
        Set<String> expected=new HashSet<>();
        String endpoint=WAN;
        if(before==null)p.put("wan",""+(1-previous));
        else{
            check(d.link.endsWith("GHz")&&before.equals(members(r.get(FILTER))));
            expected.addAll(before);
            boolean remove=expected.remove(id);
            p.put("model","0");p.put("option",remove?"1":"0");
            if(!remove){expected.add(id);p.put("name","Device "+id.substring(12));}
            endpoint="xqnetwork/"+(remove?"edit_device":"manually_add");
        }
        r.change(endpoint,p,true);
        for(int i=1;i<=3;i++){
            Thread.sleep(500L*i);
            if(before==null){
                JSONObject row=Services.find(r.get(Services.DEV).getJSONArray("list"),id);
                if(Services.allowed(row,r.clientMac)==1-previous)return;
            }else if(expected.equals(members(r.get(FILTER))))return;
        }
        throw new WanSettings.Problem("Rule unconfirmed. Refresh before retrying.");
    }
}
