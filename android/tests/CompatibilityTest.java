package com.rafaeltechhub.myxiaomirouter;

import org.json.JSONObject;

public final class CompatibilityTest {
    public static void main(String[] args)throws Exception{
        Snapshot d=new Snapshot();
        assert !Compatibility.eligible(d);
        d.model="RA67";d.firmware="2.0.9";
        assert Compatibility.eligible(d);
        JSONObject hw=new JSONObject().put("platform",d.model).put("version",d.firmware);
        JSONObject status=new JSONObject().put("hardware",hw);
        Compatibility.verify(d,status);
        assert Compatibility.features(d).get("Router settings").equals("Read only");
        assert Compatibility.features(d).get("Firmware check").equals("On request");
        hw.put("platform","RN02");
        try{Compatibility.verify(d,status);throw new AssertionError();}
        catch(WanSettings.Problem expected){}
        d.model="RN02";d.firmware="1.0.64";d.editable=true;
        d.policy="Load balancing";d.wan2.put("Type","DHCP");
        assert Compatibility.features(d).get("Adaptive balancing").equals("Available");
        assert Compatibility.newer("1.0.100","1.0.64");
        assert Compatibility.newer("2.1.0","2.0.99");
        for(String bad:new String[]{"1.0.64","0.9.99","2.0","2.0.1-beta","9999999999.0.1"})
            assert !Compatibility.newer(bad,d.firmware);
        JSONObject response=new JSONObject().put("needUpdate",0);
        assert Compatibility.offer(response,d.firmware).contains("no newer");
        response.put("needUpdate","1").put("version","1.0.65").put("fileSize","1572864");
        assert Compatibility.offer(response,d.firmware).contains("1.5 MiB");
        response.put("version","1.0.63");
        try{Compatibility.offer(response,d.firmware);throw new AssertionError();}
        catch(WanSettings.Problem expected){}
        try{Compatibility.offer(new JSONObject(),d.firmware);throw new AssertionError();}
        catch(WanSettings.Problem expected){}
    }
}
