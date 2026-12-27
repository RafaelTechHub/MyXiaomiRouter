package com.rafaeltechhub.myxiaomirouter;

import java.util.*;
import java.io.*;
import org.json.*;
import static java.nio.charset.StandardCharsets.US_ASCII;

public class MaintenanceTest {
    interface Work{void run()throws Exception;}
    static void rejects(Work work)throws Exception{
        try{work.run();throw new AssertionError("invalid input accepted");}
        catch(WanSettings.Problem expected){}
    }
    static void section(RandomAccessFile out,int offset,int stop,String name)throws Exception{
        out.seek(offset);out.writeInt(Integer.reverseBytes(0xbabe));
        out.seek(offset+8);out.writeInt(Integer.reverseBytes(stop-offset-48));
        out.seek(offset+16);out.write(name.getBytes(US_ASCII));out.seek(offset+48);
    }
    public static void main(String[] args)throws Exception{
        File sample=File.createTempFile("sample",".bin");
        try(RandomAccessFile f=new RandomAccessFile(sample,"rw")){
            int end=2*1024*1024;
            f.setLength(end+272);f.writeBytes("HDR1");f.writeInt(Integer.reverseBytes(end));
            f.seek(14);f.writeByte(95);f.seek(16);f.writeInt(Integer.reverseBytes(256));f.writeInt(Integer.reverseBytes(1024));
            section(f,256,1024,"xiaoqiang_version");
            f.writeBytes("option HARDWARE 'RN02'\noption CHANNEL 'release'\noption ROM '1.0.65'");
            section(f,1024,end,"root.ubi");f.writeBytes("UBI#");
            String before=Firmware.inspect(sample).hash;
            f.seek(end-2);f.writeByte(1);assert !before.equals(Firmware.inspect(sample).hash);
            f.seek(304);f.writeBytes("option HARDWARE 'RN02'\noption CHANNEL 'release'\noption ROM '1.0.63'");
            rejects(()->Firmware.inspect(sample));
            f.seek(304);f.writeBytes("option HARDWARE 'RN01'\noption CHANNEL 'release'\noption ROM '1.0.65'");
            rejects(()->Firmware.inspect(sample));
            f.setLength(end);rejects(()->Firmware.inspect(sample));
        }finally{sample.delete();}
        assert Firmware.compare("1.0.100")>0;
        rejects(()->Firmware.compare("1.0.64dev"));
        Maintenance.Review review=new Maintenance.Review("id",new JSONArray().put("unknown").put("mi_lan_info").put("mi_lan_info"));
        assert review.keys.equals(Collections.singletonList("mi_lan_info"));
        rejects(()->new Maintenance.Review("id",new JSONArray().put("unknown")));
        Map<String,String> values=new HashMap<>();
        values.put("dns1","2001:db8::53");values.put("dns2","");values.put("ip6addr","2001:db8::2");
        values.put("ip6gw","2001:db8::1");values.put("ip6prefix","2001:db8::");values.put("ip6prefixlen","64");
        Map<String,String> p=Internet6.payload("static",values,"dhcp");
        assert Internet6.matches(new JSONObject(p).put("dns",new JSONArray().put("2001:db8::53")),p);
        values.put("ip6prefix","2001:db8::1");rejects(()->Internet6.payload("static",values,"dhcp"));
        rejects(()->Internet6.payload("pi_relay",values,"pppoe"));
        rejects(()->Internet6.address("::1"));
        rejects(()->Internet6.address("ff00::1"));
        assert NetworkOptions.speeds("<select id=\"wan2_speedselect\"><option value=\"2500\" selected></select>",2).get("2500").equals("yes");
        System.out.println("Backup, firmware, IPv6 and negotiation checks passed");
    }
}
