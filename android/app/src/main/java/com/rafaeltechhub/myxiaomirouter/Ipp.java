package com.rafaeltechhub.myxiaomirouter;

import java.io.*;
import java.net.*;
import java.util.*;

final class Ipp {
    final String host;
    Ipp(String host) throws IOException {
        if (!host.matches("[0-9]{1,3}(\\.[0-9]{1,3}){3}") ||
                !InetAddress.getByName(host).isSiteLocalAddress())
            throw new IOException("Use a private IPv4 address");
        this.host=host;
    }

    static void attr(DataOutputStream out,int type,String key,String value) throws IOException {
        out.writeByte(type);
        out.writeUTF(key); // Request fields are ASCII.
        out.writeUTF(value);
    }

    static List<Map<String,String>> parse(DataInputStream in) throws IOException {
        int version=in.readUnsignedShort()>>8;
        if(version<1 || version>2 || in.readUnsignedShort()>=256 || in.readInt()!=1)
            throw new IOException("IPP declined");
        List<Map<String,String>> rows=new ArrayList<>();
        Map<String,String> row=null;
        for(int count=0;count<4096;count++){
            int tag=in.readUnsignedByte();
            if(tag==3)return rows;
            if(tag<16){
                row=null;
                if((tag==2||tag==4)&&rows.size()<100){row=new HashMap<>();rows.add(row);}
                continue;
            }
            String name=in.readUTF();
            int n=in.readUnsignedShort();
            if(n>4096)throw new IOException();
            byte[] v=new byte[n];
            in.readFully(v);
            if(row!=null&&!name.isEmpty()){
                int number=0;
                for(byte b:v)number=(number<<8)|(b&255);
                row.put(name,tag>=33&&tag<=35?Integer.toString(number):new String(v,"UTF-8"));
            }
        }
        throw new IOException();
    }

    List<Map<String,String>> request(int op,String path) throws IOException {
        if(!path.matches("/(ipp/print|printers/[A-Za-z0-9_.-]{1,127})?"))throw new IOException();
        ByteArrayOutputStream bytes=new ByteArrayOutputStream();
        DataOutputStream out=new DataOutputStream(bytes);
        out.writeShort(257);out.writeShort(op);out.writeInt(1);out.writeByte(1);
        attr(out,71,"attributes-charset","utf-8");
        attr(out,72,"attributes-natural-language","en");
        if(!path.equals("/"))attr(out,69,"printer-uri","ipp://"+host+":631"+path);
        if(op==2){
            attr(out,66,"requesting-user-name","myxiaomi");
            attr(out,66,"job-name","Printer check");
            attr(out,73,"document-format","text/plain");
        }else{
            String fields=op==10?"job-id job-state":"printer-name printer-state queued-job-count printer-is-shared";
            String key="requested-attributes";
            for(String field:fields.split(" ")){attr(out,68,key,field);key="";}
        }
        out.writeByte(3);
        if(op==2)out.writeBytes("MyXiaomiRouter\n\nPrinter connection test\n\n0123456789 ABCDEFGHIJKLMNOPQRSTUVWXYZ\n");
        HttpURLConnection c=(HttpURLConnection)new URL("http://"+host+":631"+path).openConnection(Proxy.NO_PROXY);
        try{
            c.setInstanceFollowRedirects(false);
            c.setConnectTimeout(4000);c.setReadTimeout(4000);
            c.setRequestMethod("POST");c.setDoOutput(true);
            c.setFixedLengthStreamingMode(bytes.size());
            c.setRequestProperty("Content-Type","application/ipp");
            try(OutputStream stream=c.getOutputStream()){bytes.writeTo(stream);}
            if(c.getResponseCode()!=200||!"application/ipp".equalsIgnoreCase(c.getContentType()))throw new IOException();
            try(DataInputStream in=new DataInputStream(new BufferedInputStream(c.getInputStream()))){return parse(in);}
        }finally{c.disconnect();}
    }

    Map<String,Map<String,String>> find() throws IOException {
        Map<String,Map<String,String>> result=new LinkedHashMap<>();
        try{
            for(Map<String,String> row:request(0x4002,"/")){
                String name=row.get("printer-name");
                if(name!=null&&name.matches("[A-Za-z0-9_.-]{1,127}")&&!"0".equals(row.get("printer-is-shared")))
                    result.put("/printers/"+name,row);
            }
        }catch(IOException ignored){}
        if(result.isEmpty())for(Map<String,String> row:request(11,"/ipp/print"))result.put("/ipp/print",row);
        if(result.isEmpty())throw new IOException();
        return result;
    }
}
