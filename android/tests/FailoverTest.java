package com.rafaeltechhub.myxiaomirouter;

import org.json.*;

public final class FailoverTest {
    public static void main(String[] args)throws Exception{
        JSONObject one=new JSONObject().put("name","wan").put("disabled",0).put("error",0);
        JSONObject two=new JSONObject().put("name","wan_2").put("disabled","0").put("error","0");
        JSONArray diag=new JSONArray().put(two).put(one);
        assert Failover.online(Failover.health(diag));
        assert !Failover.outage(Failover.health(diag));
        for(int error:new int[]{5,10,19}){
            one.put("error",error);
            assert Failover.outage(Failover.health(diag));
        }
        for(int error:new int[]{-1,1,2,3,4,6,7}){
            one.put("error",error);
            assert !Failover.outage(Failover.health(diag));
        }
        one.put("error",10);two.put("disabled",1);
        assert !Failover.outage(Failover.health(diag));
        two.put("disabled",0);diag.put(two);
        assert !Failover.outage(Failover.health(diag));
        Failover.Samples s=new Failover.Samples();
        s.record(true,true);s.record(true,true);
        assert s.verdict(true).startsWith("Inconclusive");
        s.record(true,true);
        assert s.verdict(false).startsWith("Inconclusive");
        assert s.verdict(true).contains("stayed available");
        s.record(false,true);
        assert s.verdict(true).startsWith("Intermittent");
        for(int i=0;i<3;i++)s.record(true,true);
        assert s.verdict(true).contains("recovered");
        s=new Failover.Samples();
        for(int i=0;i<3;i++)s.record(true,false);
        assert s.verdict(true).startsWith("No IPv4");
    }
}
