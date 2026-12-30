package com.rafaeltechhub.myxiaomirouter;

import org.json.JSONArray;
import org.json.JSONObject;
import java.util.HashMap;
import java.util.Map;

/** Passive parsing only. No URL, shell or router client access. */
final class NativeWan {
    final Map<String,double[]> samples=new HashMap<>();

    private static double number(JSONObject o,String key,double max){
        Object raw=o.opt(key);
        if(!(raw instanceof Number))return Double.NaN;
        double v=((Number)raw).doubleValue();
        return v>=0&&v<=max?v:Double.NaN;
    }
    private static boolean publicTarget(String ip){
        if(!ip.matches("[0-9]{1,3}(\\.[0-9]{1,3}){3}")||!Health.valid(ip))return false;
        String[] parts=ip.split("\\.");
        int a=Integer.parseInt(parts[0]),b=Integer.parseInt(parts[1]),c=Integer.parseInt(parts[2]);
        return a!=10&&a!=127&&!(a==172&&b>=16&&b<=31)&&!(a==169&&b==254)
            &&!(a==192&&(b==168||b==0&&c<=2))&&!(a==100&&b>=64&&b<=127)
            &&!(a==198&&(b==18||b==19||b==51&&c==100))&&!(a==203&&b==0&&c==113);
    }
    void read(JSONObject reply){
        if(reply==null)return;
        for(JSONObject block:new JSONObject[]{reply,reply.optJSONObject("info"),reply.optJSONObject("multiwan")}){
            if(block==null)continue;
            for(JSONObject root:new JSONObject[]{block,block.optJSONObject("mwan3")}){
                if(root==null)continue;
                JSONObject rows=root.optJSONObject("interfaces");
                if(rows==null)continue;
                parse("WAN1",rows.optJSONObject("wan"));
                parse("WAN2",rows.optJSONObject("wan_2"));
            }
        }
    }
    private void parse(String name,JSONObject row){
        if(row==null||!"online".equals(row.optString("status"))||complete(name)
            ||!(Boolean.TRUE.equals(row.opt("running"))||number(row,"running",1)==1)
            ||Double.isNaN(number(row,"age",60)))return;
        JSONArray targets=row.optJSONArray("track_ip");
        for(int i=0;targets!=null&&i<targets.length();i++){
            JSONObject t=targets.optJSONObject(i);
            if(t==null||!"up".equals(t.optString("status"))||!publicTarget(t.optString("ip")))continue;
            double loss=number(t,"packetloss",100),latency=number(t,"latency",60000),jitter=number(t,"jitter",60000);
            if(!(loss<100&&latency>0))continue;
            if(!samples.containsKey(name)||Double.isFinite(jitter))
                samples.put(name,new double[]{loss,latency,jitter});
            if(complete(name))return;
        }
    }
    boolean complete(String name){
        double[] values=samples.get(name);
        return values!=null&&Double.isFinite(values[2]);
    }
}
