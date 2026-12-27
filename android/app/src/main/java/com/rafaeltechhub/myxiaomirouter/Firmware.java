package com.rafaeltechhub.myxiaomirouter;

import java.io.*;
import java.security.MessageDigest;
import java.util.*;
import java.util.regex.*;
import static java.nio.charset.StandardCharsets.US_ASCII;
import static com.rafaeltechhub.myxiaomirouter.WanSettings.check;

/** RN02 release layout. Structural checks do not authenticate a publisher. */
final class Firmware {
    static final int MAX=128*1024*1024;
    final String version,hash;
    Firmware(String version,String hash){this.version=version;this.hash=hash;}

    static int compare(String version)throws Exception{
        check(version.matches("[0-9]{1,6}(\\.[0-9]{1,6}){2}"),"Invalid release version.");
        String[] parts=version.split("\\.");
        int[] installed={1,0,64};
        for(int i=0;i<3;i++){
            int diff=Integer.parseInt(parts[i])-installed[i];
            if(diff!=0)return diff;
        }
        return 0;
    }
    static long number(RandomAccessFile f,long offset)throws Exception{
        f.seek(offset);
        return Integer.reverseBytes(f.readInt())&0xffffffffL;
    }
    static void section(RandomAccessFile f,long start,long stop,String name)throws Exception{
        long size=number(f,start+8);
        check(number(f,start)==0xbabe&&size>0&&start+48+((size+3)&~3L)==stop,"Invalid firmware section length.");
        byte[] label=new byte[32];f.seek(start+16);f.readFully(label);
        check(Arrays.equals(label,Arrays.copyOf(name.getBytes(US_ASCII),32)),"Unexpected firmware section.");
    }
    static String digest(File file)throws Exception{
        MessageDigest sha=MessageDigest.getInstance("SHA-256");
        try(FileInputStream in=new FileInputStream(file)){
            byte[] buffer=new byte[65536];
            for(int n;(n=in.read(buffer))!=-1;)sha.update(buffer,0,n);
        }
        StringBuilder result=new StringBuilder();
        for(byte b:sha.digest())result.append(String.format(Locale.ROOT,"%02x",b&255));
        return result.toString();
    }
    static Firmware inspect(File file)throws Exception{
        try(RandomAccessFile f=new RandomAccessFile(file,"r")){
            check(f.length()>1048576&&f.length()<=MAX&&f.readInt()==0x48445231,"Select a Xiaomi HDR1 firmware file.");
            long end=number(f,4),meta=number(f,16),root=number(f,20);
            check((number(f,12)>>>16)==95&&end+272==f.length()&&meta>=144&&root>meta+48&&root<end-48&&
                  root-meta<=1048576,"Wrong router model or truncated image.");
            section(f,meta,root,"xiaoqiang_version");section(f,root,end,"root.ubi");
            check(number(f,root+48)==0x23494255,"Missing UBI data.");
            byte[] config=new byte[(int)(root-meta-48)];f.seek(meta+48);f.readFully(config);
            Matcher m=Pattern.compile("option\\s+(HARDWARE|CHANNEL|ROM)\\s+'([^']+)'").matcher(new String(config,US_ASCII));
            Map<String,String> info=new HashMap<>();
            while(m.find())check(info.put(m.group(1),m.group(2))==null,"Ambiguous metadata.");
            check("RN02".equals(info.get("HARDWARE"))&&"release".equals(info.get("CHANNEL")),"Only RN02 release builds are supported.");
            String version=info.getOrDefault("ROM","");
            check(compare(version)>=0,"Firmware downgrades are blocked.");
            return new Firmware(version,digest(file));
        }
    }
}
