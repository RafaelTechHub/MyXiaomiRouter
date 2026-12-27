package com.rafaeltechhub.myxiaomirouter;

import java.util.*;
import org.json.*;

public final class UplinksTest {
    static void reject(Runnable f){
        try{f.run();throw new AssertionError();}catch(IllegalArgumentException ok){}
    }
    public static void main(String[] args)throws Exception{
        JSONObject lan=new JSONObject().put("ip","192.168.31.1").put("mask","255.255.255.0");
        Map<String,String> v=new HashMap<>();
        v.put("dns1","8.8.8.8");v.put("dns2","8.8.4.4");
        Map<String,String> p=Uplinks.payload(1,"dhcp",v,lan);
        assert p.get("autoset").equals("0")&&!p.containsKey("wan_name");
        JSONObject d=new JSONObject().put("wanType","DHCP").put("peerdns",0).put("dns",new JSONArray().put("8.8.8.8").put("8.8.4.4"));
        JSONObject info=new JSONObject().put("details",d);
        assert Uplinks.matches(info,p);
        d.put("wanType","pppoe");
        assert !Uplinks.matches(info,p);
        v.put("staticIp","192.168.15.3");v.put("staticMask","255.255.255.0");v.put("staticGateway","192.168.15.1");
        assert Uplinks.payload(2,"static",v,lan).get("wan_name").equals("WAN2");
        v.put("staticMask","255.255.0.0");
        reject(()->Uplinks.payload(1,"static",v,lan));
        v.put("staticMask","255.0.255.0");
        reject(()->Uplinks.payload(1,"static",v,lan));
        v.put("pppoeName","test");v.put("pppoePwd","example");v.put("service","");v.put("special","0");v.put("mtu","1492");
        assert Uplinks.payload(1,"pppoe",v,lan).get("mtu").equals("1492");
        v.put("mtu","1500");
        reject(()->Uplinks.payload(1,"pppoe",v,lan));
        String mac="AA:BB:CC:DD:EE:FF";
        JSONObject existing=new JSONObject().put("mac",mac).put("wan","WAN2").put("manual",1).put("oname","Laptop");
        Map<String,JSONObject> rows=Uplinks.rules(new JSONObject().put("devices",new JSONArray().put(existing)));
        assert Uplinks.policy(rows,mac,"","",true).get("wan").equals("WAN2");
        assert Uplinks.policy(rows,mac,"WAN1","",true).get("oname").equals("Laptop");
        reject(()->Uplinks.policy(rows,"01:12:34:56:78:90","WAN1","",true));
        reject(()->Uplinks.policy(rows,"02:12:34:56:78:90","","",true));
        JSONArray physical=new JSONArray();
        for(String role:new String[]{"WAN","LAN","LAN","game"})
            physical.put(new JSONObject().put("port",physical.length()+1).put("service",role));
        Map<String,String> roles=Uplinks.roles(physical);
        JSONObject single=new JSONObject().put("enable",0);
        Map<String,String> enable=Uplinks.setupPlan(single,roles,"2");
        assert enable.get("policy[mode]").equals("1");
        assert enable.get("port_map[0][port]").equals("1");
        try{Uplinks.setupPlan(single,roles,"4");throw new AssertionError();}
        catch(IllegalArgumentException ok){}
        JSONArray ports=new JSONArray();
        for(int i=1;i<=2;i++)ports.put(new JSONObject().put("name","WAN"+i).put("port",i));
        JSONObject policy=new JSONObject().put("mode",1).put("bandwidth_wan1",700).put("bandwidth_wan2",500);
        JSONObject dual=new JSONObject().put("enable",1).put("port_map",ports).put("policy",policy);
        assert Uplinks.setupMatches(dual,enable);
        assert !Uplinks.setupMatches(single,enable);
        policy.put("mode",0);
        assert !Uplinks.setupMatches(dual,enable);
        roles.put("2","wan2");
        Map<String,String> move=Uplinks.setupPlan(dual,roles,"3");
        assert move.get("policy[mode]").equals("0")&&move.get("policy[bandwidth_wan2]").equals("500");
        assert !Uplinks.setupMatches(dual,move);
        ports.getJSONObject(1).put("port",3);
        assert Uplinks.setupMatches(dual,move);
        Map<String,String> off=Uplinks.setupPlan(dual,roles,"");
        assert Uplinks.setupMatches(single,off)&&!off.containsKey("port_map[0][name]");
        JSONObject google=Uplinks.newLink();
        JSONObject automatic=new JSONObject().put("wanType","dhcp").put("peerdns",1);
        assert Uplinks.repairPair(google,automatic).equals(Arrays.asList("8.8.8.8","8.8.4.4"));
        assert !Uplinks.protectedSettings(google).equals(Uplinks.protectedSettings(automatic));
        try{Uplinks.repairPair(google,automatic.put("wanType","pppoe"));throw new AssertionError();}
        catch(WanSettings.Problem ok){}
        System.out.println("WAN protocol and routing policy tests passed.");
    }
}
