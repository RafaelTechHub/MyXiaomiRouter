package com.rafaeltechhub.myxiaomirouter;

import java.io.*;

public class IppTest {
    public static void main(String[] args) throws Exception {
        for(String host:new String[]{"127.0.0.1","8.8.8.8","localhost","192.168.1.1:80"}){
            try{new Ipp(host);throw new AssertionError();}catch(IOException expected){}
        }
        byte[] reply={1,1,0,0,0,0,0,1,4,35,0,1,120,0,4,0,0,0,3,3};
        assert "3".equals(Ipp.parse(new DataInputStream(new ByteArrayInputStream(reply))).get(0).get("x"));
        if(args.length>0){
            Ipp client=new Ipp(args[0]);
            assert client.find().containsKey("/printers/Office");
            System.out.println(client.request(10,"/printers/Office"));
            System.out.println(client.request(2,"/printers/Office"));
        }
    }
}
