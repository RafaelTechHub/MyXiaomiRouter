package com.rafaeltechhub.myxiaomirouter;

import android.widget.EditText;
import android.widget.LinearLayout;
import org.json.*;
import java.util.*;

final class CompatibleWan {
    static Set<String> types(String html,String current){
        Set<String> result=new LinkedHashSet<>();
        if(current.equals("dhcp")||(html.contains("autoset")&&html.toLowerCase(Locale.ROOT).contains("dhcp")))result.add("dhcp");
        if(html.contains("staticIp")&&html.contains("staticGateway")&&html.contains("staticMask"))result.add("static");
        if(html.contains("pppoeName")&&html.contains("pppoePwd")&&html.contains("special")
             &&html.contains("mtu")&&html.contains("service"))result.add("pppoe");
        return result;
    }
    static String staged(Snapshot d,JSONObject state){
        int code=state.optInt("status",-1);
        String next=state.optString("version");
        return (code==5||code==11||code==12)&&d.model.equals(state.optString("hardware"))
            &&Compatibility.newer(next,d.firmware)?next:null;
    }
    static boolean advertised(String page){
        return NetworkForm.advertised(page,"misystem/set_ps_service")&&page.contains("multiwan");
    }
    static List<String> links(RouterClient r)throws Exception{
        List<String> list=new ArrayList<>();
        for(String suffix:new String[]{"","?wan_name=WAN2"}){
            JSONObject reply=r.get(NetworkForm.WAN.read+suffix);
            WanSettings.check(NetworkForm.WAN.supports(reply),"Unsupported WAN configuration.");
            list.addAll(Uplinks.fingerprint(reply.getJSONObject("info")));
        }
        return list;
    }
    static void detectDual(RouterClient r,Snapshot d,String page){
        if(!advertised(page))return;
        try{
            JSONObject state=WanSettings.state(r);
            if(state.getInt("enable")==0){d.dualDetected=true;return;}
            if(state.getInt("enable")!=1||state.getJSONArray("port_map").length()!=2)return;
            WanSettings.revision(state);
            JSONObject p=state.getJSONObject("policy");
            Advanced.number(p.optString("mode"),0,2);
            Advanced.number(p.optString("bandwidth_wan1"),0,10000);
            Advanced.number(p.optString("bandwidth_wan2"),0,10000);
            links(r);
            d.dualEnabled=d.dualDetected=true;
        }catch(Exception unsupported){ /* Single WAN editors stay independent. */ }
    }
    static void policy(MainActivity a){
        Snapshot d=a.data;
        RouterClient r=a.router;
        a.run("Checking dual WAN…",()->WanSettings.state(r),state->{
            try{
                String revision=WanSettings.revision(state);
                JSONObject p=state.getJSONObject("policy");
                int mode=Advanced.number(p.optString("mode"),0,2);
                a.tool(()->{
                    LinearLayout box=a.card("Dual WAN policy");
                    a.field(box,"Current",WanSettings.MODES[mode]);
                    a.text(box,"WAN1 and WAN2 capacity in Mbps for load balancing",13,a.muted,false);
                    EditText first=a.input(box,"WAN1",p.optString("bandwidth_wan1"),false);
                    EditText second=a.input(box,"WAN2",p.optString("bandwidth_wan2"),false);
                    for(int i=0;i<3;i++){
                        int target=i;
                        a.button(box,WanSettings.MODES[i],false,()->{
                            String v1=target==0?first.getText().toString():p.optString("bandwidth_wan1");
                            String v2=target==0?second.getText().toString():p.optString("bandwidth_wan2");
                            a.confirm(WanSettings.MODES[target]+"?","Keep the current ports. All connections may be interrupted.",()->
                                a.run("Verifying dual WAN…",()->{
                                    update(r,d,revision,target,Advanced.number(v1,0,10000),Advanced.number(v2,0,10000));
                                    return true;
                                },ok->a.load(r,null,null)));
                        });
                    }
                });
            }catch(Exception changed){a.notice.setText("Refresh dual WAN settings.");}
        });
    }
    static void update(RouterClient r,Snapshot d,String revision,int mode,int first,int second)throws Exception{
        Map<String,String> payload=WanSettings.payload(mode,first,second);
        List<String> prior=links(r);
        JSONArray diag=r.get("xqnetdetect/nettb2").getJSONArray("info");
        Set<String> online=new HashSet<>();
        for(int i=0;i<diag.length();i++){
            JSONObject row=diag.getJSONObject(i);
            if(row.optInt("disabled",1)==0&&row.optInt("error",-1)==0)online.add(row.getString("name"));
        }
        WanSettings.check((mode==2||online.contains("wan"))&&(mode==1||online.contains("wan_2")),"Uplink check failed.");
        JSONObject current=WanSettings.state(r);
        WanSettings.check(current.getInt("enable")==1&&revision.equals(WanSettings.revision(current)),"Refresh dual WAN.");
        JSONObject policy=current.getJSONObject("policy");
        if(policy.getInt("mode")==mode&&policy.getInt("bandwidth_wan1")==first&&policy.getInt("bandwidth_wan2")==second)return;
        policy.put("mode",mode).put("bandwidth_wan1",first).put("bandwidth_wan2",second);
        String expected=WanSettings.revision(current);
        r.compatiblePolicy(d,payload);
        int stable=0;
        for(int i=0;i<8;i++){
            Thread.sleep(2000);
            try{
                stable=expected.equals(WanSettings.revision(WanSettings.state(r)))&&prior.equals(links(r))?stable+1:0;
                if(stable==2)return;
            }catch(Exception unavailable){stable=0;}
        }
        throw new WanSettings.Problem("Policy or WAN settings unconfirmed. Refresh before retrying.");
    }
}
