package com.rafaeltechhub.myxiaomirouter;

import org.json.*;

public class DeviceAccessTest {
    public static void main(String[] args)throws Exception{
        String self="AA:00:00:00:00:01";
        JSONObject x=new JSONObject("{mac:'AA:00:00:00:00:02',ip:[{ip:'192.168.31.44'}],type:2,online:1,isap:0,pctlv2:0,authority:{wan:1}}");
        Snapshot.Device device=new Snapshot.Device(x);
        JSONArray list=new JSONArray().put(x);
        assert DeviceAccess.permission(list,device,self)==1;
        try{DeviceAccess.permission(list,device,device.mac);throw new AssertionError();}
        catch(WanSettings.Problem expected){}
        x.put("isap",1);
        try{DeviceAccess.permission(list,device,self);throw new AssertionError();}
        catch(WanSettings.Problem expected){}
        assert DeviceAccess.members(new JSONObject("{model:0,enable:1,macfilter:[]}")).isEmpty();
        try{DeviceAccess.members(new JSONObject("{model:1,enable:1,macfilter:[]}"));throw new AssertionError();}
        catch(WanSettings.Problem expected){}
    }
}
