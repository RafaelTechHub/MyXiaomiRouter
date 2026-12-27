package com.rafaeltechhub.myxiaomirouter;

import java.util.*;
import org.json.*;

public final class AdvancedTest {
    static void rejects(Runnable task){
        try{task.run();throw new AssertionError("Unsafe configuration accepted");}
        catch(IllegalArgumentException expected){}
    }
    public static void main(String[] args)throws Exception{
        String router="192.168.31.1";
        String[] lease={"20","239","120","8.8.8.8","8.8.4.4",""};
        Map<String,String> p=Advanced.pool(router,false,lease);
        assert p.get("limit").equals("220")&&p.get("leasetime").equals("120m");
        lease[0]="1";
        rejects(()->Advanced.pool(router,false,lease));
        lease[0]="192.168.31.2";lease[1]="192.168.32.2";
        assert Advanced.pool(router,true,lease).get("limit").equals("257");
        lease[5]="192.167.31.1";
        rejects(()->Advanced.pool(router,true,lease));
        lease[5]="";lease[3]="";
        rejects(()->Advanced.pool(router,true,lease));
        JSONObject x=new JSONObject().put("channel","auto").put("status",1).put("bandwidth","80");
        Map<String,String> w=new HashMap<>();
        w.put("bsd","1");
        for(int i=1;i<=2;i++)Advanced.band(w,x,i,"Home","testpass","psk2","max",false);
        assert w.get("channel2").equals("0")&&w.get("bandwidth2").equals("80");
        rejects(()->Advanced.band(w,x,1,"Home","short","psk2","max",false));
        x.put("ssid","Home").put("password","testpass").put("txpwr","max").put("hidden",0).put("encryption","psk2");
        JSONObject wifi=new JSONObject().put("bsd",1).put("info",new JSONArray().put(x).put(x));
        assert Advanced.wifiMatches(wifi,w);
        x.put("password","changed");
        assert !Advanced.wifiMatches(wifi,w);
        JSONArray ports=new JSONArray();
        for(String role:new String[]{"WAN","WAN2","LAN","游戏网口"})
            ports.put(new JSONObject().put("port",ports.length()+1).put("service",role));
        JSONObject map=new JSONObject().put("ports",ports),state=new JSONObject().put("ports","4");
        assert Advanced.available(map,"game",state).equals(Arrays.asList("3","4"));
        assert Advanced.available(map,"lag",state).equals(Collections.singletonList("3"));
        System.out.println("Advanced validation passed.");
    }
}
