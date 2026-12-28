package com.rafaeltechhub.myxiaomirouter;
import org.json.JSONObject;
public class ModelControlTest {
    public static void main(String[] args)throws Exception{
        Snapshot d=new Snapshot();
        d.model="Redmi";d.firmware="2";
        JSONObject status=new JSONObject("{hardware:{model:'Redmi',version:'2'}}");
        assert ModelControl.matches(d,status);
        d.firmware="3";
        assert !ModelControl.matches(d,status);
        String led="<div id=\"ledswitch\" data-on=\"0\">";
        assert ModelControl.LED.read(null,led)==null;
        assert ModelControl.LED.read(null,led+"'/api/misystem/led_other'")==null;
        assert ModelControl.LED.read(null,led+"'/api/misystem/led'").get(0).equals("0");
        assert !ModelControl.NAME.valid("bad&name");
        assert !ModelControl.TWT.valid("2");
    }
}
