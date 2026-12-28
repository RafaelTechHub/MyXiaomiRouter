package com.rafaeltechhub.myxiaomirouter;

import java.io.*;

public class IppTest {
    public static void main(String[] args) throws Exception {
        for(String host:new String[]{"127.0.0.1","8.8.8.8","localhost","192.168.1.1:80"}){
            try{new Ipp(host);throw new AssertionError();}catch(IOException expected){}
        }
        byte[] reply={1,1,0,0,0,0,0,1,4,35,0,1,120,0,4,0,0,0,3,3};
        assert "3".equals(Ipp.parse(new DataInputStream(new ByteArrayInputStream(reply))).get(0).get("x"));
        java.util.Map<String,String> info=new java.util.HashMap<>();
        info.put("document-format-supported","image/urf application/pdf");
        assert Ipp.pdfSupported(info);
        assert Ipp.PDF.startsWith("%PDF-");
        info.put("document-format-supported","text/plain");
        assert !Ipp.pdfSupported(info);
        for(String reason:new String[]{"media-empty-error","media-jam","offline","media-needed","toner-empty"}){
            info.put("printer-state-reasons","toner-low-warning "+reason);
            try{Ipp.pdfSupported(info);throw new AssertionError();}catch(Ipp.NotReady expected){}
            assert Ipp.describe(info).contains("Toner low");
        }
        info.put("printer-state-reasons","media-jam-error media-empty-warning");
        assert Ipp.describe(info).contains("Paper jam")&&Ipp.describe(info).contains("Out of paper");
        System.out.println("Printer status and PDF checks passed");
        if(args.length>0){
            Ipp client=new Ipp(args[0]);
            assert client.find().containsKey("/printers/Office");
            System.out.println(client.request(10,"/printers/Office"));
            System.out.println(client.request(2,"/printers/Office"));
        }
    }
}
