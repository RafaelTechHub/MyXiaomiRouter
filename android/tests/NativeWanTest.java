package com.rafaeltechhub.myxiaomirouter;
import org.json.*;

public class NativeWanTest {
    public static void main(String[] args)throws Exception{
        JSONObject target=new JSONObject().put("status","up").put("ip","8.8.8.8")
                .put("packetloss",4).put("latency",60);
        JSONObject row=new JSONObject().put("status","online").put("running",true).put("age",4)
                .put("track_ip",new JSONArray().put(target));
        JSONObject interfaces=new JSONObject().put("wan_2",row);
        JSONObject reply=new JSONObject().put("mwan3",new JSONObject().put("interfaces",interfaces));
        Snapshot d=new Snapshot();
        d.tracker.read(reply);
        assert !d.tracker.complete("WAN2")&&d.tracker.samples.size()==1;
        target.put("jitter",9);
        d.tracker.read(reply);
        assert d.tracker.complete("WAN2")&&!d.tracker.complete("WAN1");
        d.dualEnabled=true;
        d.wan2.put("Link","Connected");
        d.wan2.put("IPv4 address","10.0.0.8");
        d.wan2.put("Gateway","10.0.0.1");
        d.wan2.put("DNS","8.8.8.8");
        assert new Health(d).second==71;
        for(Object age:new Object[]{61,-1,"5",JSONObject.NULL}){
            NativeWan bad=new NativeWan();
            row.put("age",age);
            bad.read(reply);
            assert bad.samples.isEmpty();
        }
        row.put("age",0);
        target.put("latency",0);
        NativeWan result=new NativeWan();
        result.read(reply);
        assert result.samples.isEmpty();
        System.out.println("Native WAN detection passed");
    }
}
