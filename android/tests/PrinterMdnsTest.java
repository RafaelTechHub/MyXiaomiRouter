package com.rafaeltechhub.myxiaomirouter;

import java.io.*;
import java.util.*;
import org.json.*;

public class PrinterMdnsTest {
    public static void main(String[] args)throws Exception{
        byte[] q=PrinterMdns.query("_ipp");
        assert new PrinterMdns(q).printer()==null;
        q[2]=(byte)132;
        q[7]=1;
        ByteArrayOutputStream raw=new ByteArrayOutputStream();
        raw.write(q);
        raw.write(new byte[]{-64,12,0,12,0,1,0,0,0,60,0,6,3,'L','a','b',-64,12});
        byte[] response=raw.toByteArray();
        assert "Lab".equals(new PrinterMdns(response).printer());
        response[response.length-1]=(byte)255;
        try{new PrinterMdns(response).printer();throw new AssertionError();}catch(IOException ok){}
        Snapshot snapshot=new Snapshot();
        snapshot.clients(new JSONObject("{\"list\":[{\"online\":1,\"ip\":[{\"ip\":\"192.168.1.4\"}]}]}"));
        Map<String,String> hosts=new HashMap<>();
        hosts.put("192.168.1.4","Lab");
        hosts.put("192.168.1.6","Extra");
        snapshot.printers(hosts);
        assert snapshot.devices.size()==1 && "Lab".equals(snapshot.devices.get(0).printer);
        assert snapshot.extraPrinters.size()==1;
        snapshot.printers(Collections.emptyMap());
        assert snapshot.extraPrinters.isEmpty()&&snapshot.devices.get(0).printer==null;
        if(args.length>0)System.out.println(new PrinterMdns(java.nio.file.Files.readAllBytes(java.nio.file.Paths.get(args[0]))).printer());
        System.out.println("Printer discovery checks passed");
    }
}
