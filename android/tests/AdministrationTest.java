package com.rafaeltechhub.myxiaomirouter;

import java.io.ByteArrayOutputStream;
import java.nio.charset.StandardCharsets;
import java.time.LocalDateTime;
import java.util.*;
import java.util.zip.GZIPOutputStream;
import org.json.JSONObject;

public final class AdministrationTest {
    static byte[] gzip(byte[] bytes)throws Exception{
        ByteArrayOutputStream data=new ByteArrayOutputStream();
        try(GZIPOutputStream out=new GZIPOutputStream(data)){out.write(bytes);}
        return data.toByteArray();
    }
    static byte[] archive(String name,String line)throws Exception{
        byte[] tar=new byte[2048], content=line.getBytes(StandardCharsets.UTF_8);
        if(name.endsWith(".gz"))content=gzip(content);
        System.arraycopy(name.getBytes(StandardCharsets.US_ASCII),0,tar,0,name.length());
        System.arraycopy(String.format(Locale.US,"%011o",content.length).getBytes(StandardCharsets.US_ASCII),0,tar,124,11);
        System.arraycopy(content,0,tar,512,content.length);
        return gzip(tar);
    }
    public static void main(String[] args)throws Exception{
        String page="TIMEZONEMAP = [{\"index\":\"2.6\",\"name\":\"(UTC-10) Test\",\"timezone\":\"HST10\"}]";
        assert Administration.zones(page).get(0)[2].equals("Honolulu (UTC-10)");
        assert Administration.zones(page.replace("-10","+3")).get(0)[2].startsWith("Router option");
        assert Administration.zones("<html>").isEmpty();
        LocalDateTime now=LocalDateTime.of(2026,12,31,23,59,45);
        assert Administration.next("00:00",now,1000000)==1015000;
        JSONObject weekly=Administration.payload(30010,"scene_setting","04:00","1,3",true,0);
        assert weekly.getJSONArray("action_list").getJSONObject(0).getJSONObject("extra").getLong("duration")==14400000;
        JSONObject timer=weekly.getJSONObject("launch").getJSONObject("timer");
        assert timer.getString("time").equals("04:00:00");
        JSONObject single=Administration.payload(30011,"scene_update","04:00","",true,1000000)
            .getJSONObject("launch").getJSONObject("timer");
        assert single.getString("repeat").equals(Administration.ONCE);
        assert !Administration.same(timer,single);
        assert Administration.same(single,new JSONObject(single.toString()));
        assert !Administration.same(single,null);
        try{Administration.payload(30010,"scene_setting","24:30","1",true,0);throw new AssertionError();}
        catch(WanSettings.Problem expected){}
        String stamp="2026-04-01T10:20:00 ";
        String event=stamp+"mwan3track[1]: Interface wan_2 is offline private-data";
        assert Administration.event(event).endsWith("WAN2 · offline");
        assert Administration.event(stamp+"wl1 driver had channel switch: freq=5180").endsWith("5180 MHz");
        assert Administration.event(stamp+"wl0 [aa:bb:cc:dd:ee:ff]station kicked out due to excessive retries").contains("Excessive retries");
        assert Administration.event(stamp+" unrelated")==null;
        assert Administration.history(archive("logs/messages.1.gz",event+"\n"+event)).size()==1;
        assert Administration.history(archive("logs/messages",event)).get(0).equals(Administration.event(event));
        assert Administration.history(archive("../messages",event)).isEmpty();
        assert Administration.history(archive("secret",event)).isEmpty();
        try{Administration.inflate(gzip(new byte[50]),20);throw new AssertionError();}
        catch(WanSettings.Problem expected){}
        System.out.println("Administration tests passed");
    }
}
