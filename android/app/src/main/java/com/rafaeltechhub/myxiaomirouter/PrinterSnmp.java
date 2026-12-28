package com.rafaeltechhub.myxiaomirouter;

import java.io.*;
import java.net.*;
import java.nio.charset.StandardCharsets;
import java.util.*;
import java.util.concurrent.ThreadLocalRandom;

/** Fixed GETs for the first printer, supply and tray. No configuration operations. */
final class PrinterSnmp {
    static final String[][] GROUPS={
        {"25.3.5.1.1.1","25.3.5.1.2.1"},
        {"43.11.1.1.6.1.1","43.11.1.1.8.1.1","43.11.1.1.9.1.1"},
        {"43.8.2.1.9.1.1","43.8.2.1.10.1.1"}
    };
    static final String[] FAULTS={"Paper low","Out of paper","Toner low","Out of toner","Door open",
        "Paper jam","Offline","Service required","Paper tray missing","Output tray missing",
        "Supply missing","Output nearly full","Output full","Paper tray empty","Maintenance overdue"};
    static final byte[] PUBLIC="public".getBytes(StandardCharsets.US_ASCII);
    static byte[] join(byte[]... fields)throws IOException{
        ByteArrayOutputStream bytes=new ByteArrayOutputStream();
        for(byte[] f:fields)bytes.write(f);
        return bytes.toByteArray();
    }
    static byte[] tlv(int tag,byte[] data)throws IOException{
        if(data.length>127)throw new IOException();
        return join(new byte[]{(byte)tag,(byte)data.length},data);
    }
    static byte[] oid(String key){
        String[] ids=("43.6.1.2.1."+key).split("\\.");
        byte[] bytes=new byte[ids.length];
        for(int i=0;i<ids.length;i++)bytes[i]=Byte.parseByte(ids[i]);
        return bytes;
    }
    static byte[] packet(int group,int id)throws IOException{
        byte[] entries={},zero={2,1,0};
        for(String key:GROUPS[group])
            entries=join(entries,tlv(48,join(tlv(6,oid(key)),new byte[]{5,0})));
        byte[] request=java.nio.ByteBuffer.allocate(4).putInt(id).array();
        return tlv(48,join(zero,tlv(4,PUBLIC),tlv(160,join(tlv(2,request),zero,zero,tlv(48,entries)))));
    }
    static byte[] field(DataInputStream in,int tag)throws IOException{
        if(in.readUnsignedByte()!=tag)throw new IOException();
        int size=in.readUnsignedByte();
        if(size==129)size=in.readUnsignedByte();
        else if(size==130)size=in.readUnsignedShort();
        else if(size>=128)throw new IOException();
        if(size>in.available())throw new EOFException();
        byte[] data=new byte[size];
        in.readFully(data);
        return data;
    }
    static int number(DataInputStream in)throws IOException{
        byte[] bytes=field(in,2);
        if(bytes.length<1||bytes.length>4)throw new IOException();
        int value=bytes[0];
        for(int i=1;i<bytes.length;i++)value=(value<<8)|(bytes[i]&255);
        return value;
    }
    static DataInputStream stream(byte[] bytes){
        return new DataInputStream(new ByteArrayInputStream(bytes));
    }
    String state="",supply="",paper="";
    int percent=-1;
    final Set<String> alerts=new LinkedHashSet<>();

    void parse(byte[] raw,int group,int id)throws IOException{
        DataInputStream msg=stream(field(stream(raw),48));
        if(number(msg)!=0||!Arrays.equals(field(msg,4),PUBLIC))throw new IOException();
        DataInputStream reply=stream(field(msg,162));
        if(number(reply)!=id||number(reply)!=0||number(reply)!=0)throw new IOException();
        DataInputStream list=stream(field(reply,48));
        int[] nums=new int[3];
        byte[] value={};
        for(int i=0;i<GROUPS[group].length;i++){
            DataInputStream entry=stream(field(list,48));
            if(!Arrays.equals(field(entry,6),oid(GROUPS[group][i])))throw new IOException();
            if((group==0&&i==1)||(group==1&&i==0))value=field(entry,4);
            else nums[i]=number(entry);
        }
        if(group==0){
            state=nums[0]==3?"Idle":nums[0]==4?"Printing":nums[0]==5?"Warming up":"Unknown";
            for(int i=0;i<FAULTS.length&&i/8<value.length;i++)
                if((value[i/8]&(128>>(i%8)))!=0)alerts.add(FAULTS[i]);
        }else if(group==1){
            supply=new String(value,0,Math.min(96,value.length),StandardCharsets.UTF_8).replaceAll("\\p{C}","").trim();
            if(supply.isEmpty())supply="Printer supply";
            if(nums[1]>0&&nums[2]>=0&&nums[2]<=nums[1]){
                percent=(int)((100L*nums[2]+nums[1]/2)/nums[1]);
                if(percent<=20)alerts.add(nums[2]==0?"Supply empty":"Low supply (20% or less)");
            }
        }else{
            paper="Tray 1 · "+(nums[1]<0?"Count unavailable":Integer.toString(nums[1]));
            if(nums[0]>0)paper+=" · Capacity "+nums[0];
            if(nums[1]==0)alerts.add("Out of paper");
        }
    }

    static PrinterSnmp read(String host){
        PrinterSnmp report=new PrinterSnmp();
        try(DatagramSocket socket=new DatagramSocket()){
            InetAddress address=InetAddress.getByName(host);
            if(!(address instanceof Inet4Address)||!address.isSiteLocalAddress())return report;
            socket.connect(address,161);
            socket.setSoTimeout(550);
            for(int i=0;i<GROUPS.length;i++){
                int id=ThreadLocalRandom.current().nextInt(0x01000000,0x71000000);
                byte[] data=packet(i,id);
                socket.send(new DatagramPacket(data,data.length,address,161));
                DatagramPacket incoming=new DatagramPacket(new byte[4096],4096);
                socket.receive(incoming);
                try{report.parse(Arrays.copyOf(incoming.getData(),incoming.getLength()),i,id);}
                catch(IOException ignored){ /* Some models omit individual groups. */ }
            }
        }catch(IOException|SecurityException ignored){}
        return report;
    }
    boolean available(){return !state.isEmpty()||!paper.isEmpty()||!supply.isEmpty();}
    String summary(){
        List<String> items=new ArrayList<>();
        if(percent>=0)items.add(percent+"%");
        if(!paper.isEmpty())items.add(paper);
        items.addAll(alerts);
        return String.join(" · ",items);
    }
}
