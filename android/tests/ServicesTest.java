package com.rafaeltechhub.myxiaomirouter;

import org.json.*;
import java.util.*;

public class ServicesTest {
    interface Operation { void run()throws Exception; }
    static void reject(Operation action)throws Exception{
        try{action.run();throw new AssertionError("Expected rejection");}catch(IllegalArgumentException expected){}
    }
    public static void main(String[] args)throws Exception{
        String id="02:00:00:00:00:20",other="02:00:00:00:00:21",ip="192.168.31.25";
        JSONObject lan=new JSONObject().put("ip","192.168.31.1").put("mask","255.255.255.0");
        JSONObject client=new JSONObject().put("name","Client").put("mac",id).put("authority",new JSONObject().put("wan",1));
        JSONObject d=new JSONObject().put("lan",lan).put("devicelist",new JSONArray().put(client)).put("list",new JSONArray());
        assert Services.reservation(d,id,ip).getString("ip").equals(ip);
        d.getJSONArray("list").put(new JSONObject().put("ip",ip).put("mac",other));
        reject(()->Services.reservation(d,id,ip));
        reject(()->Services.target(lan,"192.168.31.1"));
        reject(()->Services.target(lan,"192.168.31.255"));
        reject(()->Services.target(lan,"192.168.15.5"));
        assert Services.allowed(client,id)==-1;
        assert Services.allowed(client,other)==1;
        assert Services.allowed(client.put("isap",1),other)==-1;
        d.put("single",new JSONArray()).put("range",new JSONArray());
        Map<String,String> f=Services.redirect(d,"Lab",1,ip,"8000","8010","");
        JSONObject saved=new JSONObject().put("name","Lab").put("proto",1).put("destip",ip)
            .put("srcport",new JSONObject().put("f",8000).put("t",8010));
        d.getJSONArray("range").put(saved);
        assert Services.matches(d.getJSONArray("range"),f);
        reject(()->Services.redirect(d,"Overlap",3,ip,"8001","",""));
        assert Services.redirect(d,"UDP",2,ip,"8000","","80").get("dport").equals("80");
        reject(()->Services.redirect(d,"Zero",1,ip,"0","",""));
        assert Providers.domain("LAB.Example.org.").equals("lab.example.org");
        reject(()->Providers.domain("example.com/path"));
        reject(()->Providers.domain("192.168.0.1"));
        assert Vpn.server("vpn.example.com").equals("vpn.example.com");
        reject(()->Vpn.server("https://example.org"));
        reject(()->Quality.amount("0",.01,500));
        reject(()->Quality.amount("Infinity",0,100));
        JSONObject qos=new JSONObject().put("upmax",11).put("downmax",23);
        JSONArray list=new JSONArray().put(client.put("qos",qos)).put(new JSONObject().put("mac",other).put("qos",qos));
        JSONArray limits=Quality.payload(list,id,88,99);
        assert limits.getJSONObject(0).getDouble("maxup")==88;
        assert limits.getJSONObject(1).getDouble("maxdown")==23;
        System.out.println("Network services checks passed");
    }
}
