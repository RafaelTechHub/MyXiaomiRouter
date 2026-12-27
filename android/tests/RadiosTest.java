package com.rafaeltechhub.myxiaomirouter;
import java.util.*;
import org.json.*;

public class RadiosTest {
    public static void main(String[] args)throws Exception{
        String form="<form method=\"POST\" action=\"__LOCAL_WIFI_API__/wps_pbc\"><button>WPS</button></form>";
        assert "wps_pbc".equals(Radios.wps(form));
        assert Radios.wps("<!--"+form+"-->")==null;
        assert Radios.wps("<script>"+form+"</script>")==null;
        assert Radios.wps(form.replace("wps_pbc","wps"))==null;
        assert Radios.wps(form.replace("button>","button disabled>"))==null;
        assert Radios.wps(form.replace("POST","GET"))==null;
        assert Radios.wps(form.replace("__LOCAL_WIFI_API__","other"))==null;
        assert Radios.wps(form.replace("<button>","<input name='pin'><button>"))==null;
        assert "wps:pbc".equals(Radios.wps(form.replace("wps_pbc","wps").replace("<button>",
            "<input name='mode' type='hidden' value='pbc'><button>")));
        String page="<select id='countrycode'></select>\n$.pub('countrycode')";
        assert Radios.regionEnabled(page);
        assert !Radios.regionEnabled("<!--"+page+"-->");
        JSONArray bands=new JSONArray();
        for(int i=0;i<2;i++){
            JSONArray list=new JSONArray();
            for(int ch:new int[]{0,44})list.put(new JSONObject().put("c",ch).put("b",new JSONArray().put(20).put(40)));
            bands.put(new JSONObject().put("available_channels",list).put("channel","auto").put("bandwidth","0")
                .put("ssid","Sample").put("status",1).put("hidden",0).put("txpwr","max")
                .put("password","test-only").put("encryption","psk2"));
        }
        JSONObject d=new JSONObject().put("bsd",1).put("info",bands);
        String[][] settings=Radios.values(d);
        settings[1]=new String[]{"1","44","40"};
        Map<String,String> p=Radios.payload(d,settings);
        assert p.get("pwd1").equals("test-only")&&p.get("channel2").equals("44");
        assert !Radios.matches(d,settings,p);
        bands.getJSONObject(1).put("channel",44).put("bandwidth",40);
        assert Radios.matches(d,settings,p);
        settings[1][2]="80";
        try{Radios.validate(d,settings);throw new AssertionError();}catch(IllegalArgumentException expected){}
        settings[1][2]="40";settings[0][0]=settings[1][0]="0";
        try{Radios.validate(d,settings);throw new AssertionError();}catch(IllegalArgumentException expected){}
    }
}
