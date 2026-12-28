package com.rafaeltechhub.myxiaomirouter;

import java.io.*;
import java.nio.file.*;
import static com.rafaeltechhub.myxiaomirouter.PrinterSnmp.*;

public class PrinterSnmpTest {
    static byte[] reply(int group,byte[]... fields)throws Exception{
        byte[] list={},zero={2,1,0};
        for(int i=0;i<fields.length;i++)
            list=join(list,tlv(48,join(tlv(6,oid(GROUPS[group][i])),fields[i])));
        return tlv(48,join(zero,tlv(4,PUBLIC),tlv(162,join(new byte[]{2,1,7},zero,zero,tlv(48,list)))));
    }
    public static void main(String[] args)throws Exception{
        PrinterSnmp p=new PrinterSnmp();
        assert (packet(0,123456789)[13]&255)==160;
        p.parse(reply(0,new byte[]{2,1,3},new byte[]{4,1,68}),0,7);
        assert p.alerts.contains("Paper jam")&&p.alerts.contains("Out of paper");
        p.parse(reply(1,new byte[]{4,1,88},new byte[]{2,1,100},new byte[]{2,1,17}),1,7);
        assert p.percent==17&&p.summary().contains("Low supply");
        p.parse(reply(2,new byte[]{2,2,0,-6},new byte[]{2,1,-3}),2,7);
        assert p.paper.contains("unavailable");
        try{p.parse(reply(2,new byte[]{2,1,0},new byte[]{2,1,0}),2,9);throw new AssertionError();}catch(IOException ok){}
        if(args.length>0){
            p=new PrinterSnmp();
            for(int i=0;i<3;i++){
                DataInputStream in=stream(Files.readAllBytes(Paths.get(args[0],Integer.toString(i))));
                int id=in.readInt();
                byte[] data=new byte[in.available()];
                in.readFully(data);
                p.parse(data,i,id);
            }
            System.out.println(p.state+" "+p.supply+" "+p.summary());
        }
        System.out.println("SNMP read-only telemetry passed");
    }
}
