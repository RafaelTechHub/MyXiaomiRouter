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
        if(args.length>0)System.out.println(new PrinterMdns(java.nio.file.Files.readAllBytes(java.nio.file.Paths.get(args[0]))).printer());
        System.out.println("Printer discovery checks passed");
    }
}
