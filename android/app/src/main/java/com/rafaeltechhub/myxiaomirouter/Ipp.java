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

    static final Map<String,String> reasons=new HashMap<>();
    static {
        reasons.put("media-empty","Out of paper");
        reasons.put("media-needed","Load requested paper");
        reasons.put("media-jam","Paper jam");
        reasons.put("media-low","Paper low");
        reasons.put("offline","Offline");
        reasons.put("shutdown","Offline");
        reasons.put("connecting-to-device","Connecting to printer");
        reasons.put("timed-out","Printer timed out");
        reasons.put("cover-open","Cover open");
        reasons.put("door-open","Door open");
        reasons.put("toner-empty","Out of toner");
        reasons.put("toner-low","Toner low");
        reasons.put("paused","Paused");
        reasons.put("marker-supply-empty","Ink or toner empty");
        reasons.put("marker-supply-low","Ink or toner low");
        reasons.put("output-area-full","Output tray full");
        reasons.put("input-tray-missing","Paper tray missing");
    }
    static class NotReady extends IOException {
        NotReady(String message){super(message);}
    }
    static String describe(Map<String,String> row){
        Set<String> parts=new LinkedHashSet<>();
        for(String reason:row.getOrDefault("printer-state-reasons","").split(" ")){
            String key=reason.replaceFirst("-(report|warning|error)$","");
            if(!key.isEmpty()&&!key.equals("none"))parts.add(reasons.getOrDefault(key,key.replace('-',' ')));
        }
        if("0".equals(row.get("printer-is-accepting-jobs")))parts.add("Not accepting jobs");
        String state=row.get("printer-state");
        parts.add("3".equals(state)?"Idle":"4".equals(state)?"Printing":"5".equals(state)?"Stopped":"Unknown");
        return String.join(" · ",parts);
    }
    static boolean pdfSupported(Map<String,String> info)throws NotReady {
        boolean blocked="5".equals(info.get("printer-state"))||"0".equals(info.get("printer-is-accepting-jobs"));
        for(String reason:info.getOrDefault("printer-state-reasons","").split(" ")){
            if(reason.endsWith("-error")||reason.matches("(media-empty|media-needed|media-jam|offline|paused|shutdown|door-open|cover-open|toner-empty)(-warning|-report)?"))blocked=true;
        }
        if(blocked)throw new NotReady("No page sent. "+describe(info));
        List<String> formats=Arrays.asList(info.getOrDefault("document-format-supported","application/pdf").split(" "));
        if(formats.contains("application/pdf"))return true;
        if(formats.contains("text/plain"))return false;
        throw new NotReady("No PDF or plain-text support advertised. No page sent.");
    }

    static final String PDF =
        "%PDF-1.4\n" +
        "1 0 obj\n" +
        "<< /Type /Catalog /Pages 2 0 R >>\n" +
        "endobj\n" +
        "2 0 obj\n" +
        "<< /Type /Pages /Kids [3 0 R] /Count 1 >>\n" +
        "endobj\n" +
        "3 0 obj\n" +
        "<< /Type /Page /Parent 2 0 R /MediaBox [0 0 595 842] /Resources << /Font << /F1 4 0 R >> >> /Contents 5 0 R >>\n" +
        "endobj\n" +
        "4 0 obj\n" +
        "<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>\n" +
        "endobj\n" +
        "5 0 obj\n" +
        "<< /Length 529 >>\n" +
        "stream\n" +
        "0.1 0.1 0.1 rg BT /F1 24 Tf 55 743 Td (MyXiaomiRouter) Tj 0 -42 Td /F1 17 Tf (Network printer test page) Tj 0 -43 Td /F1 12 Tf (Grayscale and text quality) Tj 0 -23 Td (IPP - PDF) Tj 0 -50 Td (ABCDEFGHIJKLMNOPQRSTUVWXYZ) Tj 0 -24 Td (abcdefghijklmnopqrstuvwxyz  0123456789) Tj ET\n" +
        "0.0 g 55 475 47 45 re f\n" +
        "0.1 g 102 475 47 45 re f\n" +
        "0.2 g 149 475 47 45 re f\n" +
        "0.3 g 196 475 47 45 re f\n" +
        "0.4 g 243 475 47 45 re f\n" +
        "0.5 g 290 475 47 45 re f\n" +
        "0.6 g 337 475 47 45 re f\n" +
        "0.7 g 384 475 47 45 re f\n" +
        "0.8 g 431 475 47 45 re f\n" +
        "0.9 g 478 475 47 45 re f\n" +
        "endstream\n" +
        "endobj\n" +
        "xref\n" +
        "0 6\n" +
        "0000000000 65535 f \n" +
        "0000000009 00000 n \n" +
        "0000000058 00000 n \n" +
        "0000000115 00000 n \n" +
        "0000000241 00000 n \n" +
        "0000000311 00000 n \n" +
        "trailer\n" +
        "<< /Size 6 /Root 1 0 R >>\n" +
        "startxref\n" +
        "890\n" +
        "%%EOF\n";

    String status(String path)throws IOException {
        List<Map<String,String>> rows=request(11,path);
        if(rows.isEmpty())throw new IOException();
        return describe(rows.get(0));
    }
    static String health(String host){
        try{
            Ipp client=new Ipp(host);
            client.timeout=1000;
            try{return client.status("/ipp/print");}
            catch(IOException failure){
                List<String> queues=new ArrayList<>();
                for(Map<String,String> row:client.request(0x4002,"/")){
                    if(!"0".equals(row.get("printer-is-shared"))&&queues.size()<6)
                        queues.add(row.getOrDefault("printer-name","Printer")+" · "+describe(row));
                }
                return queues.isEmpty()?"No shared printers":String.join("; ",queues);
            }
        }catch(SocketException|SocketTimeoutException offline){return "Offline or unreachable";}
        catch(IOException failure){return "IPP status unavailable";}
    }
    int timeout=4000;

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
        String last="";
        for(int count=0;count<4096;count++){
            int tag=in.readUnsignedByte();
            if(tag==3)return rows;
            if(tag<16){
                row=null;last="";
                if((tag==2||tag==4)&&rows.size()<100){row=new HashMap<>();rows.add(row);}
                continue;
            }
            String name=in.readUTF();
            int n=in.readUnsignedShort();
            if(n>4096)throw new IOException();
            byte[] v=new byte[n];
            in.readFully(v);
            if(row!=null&&name.isEmpty()&&("printer-state-reasons".equals(last)||"document-format-supported".equals(last))&&row.get(last).length()<4096)
                row.put(last,row.get(last)+" "+new String(v,"UTF-8"));
            if(row!=null&&!name.isEmpty()){
                last=name;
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
        boolean pdf=false;
        if(op==2){
            List<Map<String,String>> info=request(11,path);
            if(info.isEmpty())throw new NotReady("No status. No page sent.");
            pdf=pdfSupported(info.get(0));
            attr(out,66,"requesting-user-name","myxiaomi");
            attr(out,66,"job-name","Printer check");
            attr(out,73,"document-format",pdf?"application/pdf":"text/plain");
        }else{
            String fields=op==10?"job-id job-state":"printer-name printer-state queued-job-count printer-is-shared printer-state-reasons printer-is-accepting-jobs document-format-supported";
            String key="requested-attributes";
            for(String field:fields.split(" ")){attr(out,68,key,field);key="";}
        }
        out.writeByte(3);
        if(op==2)out.writeBytes(pdf?PDF:"MyXiaomiRouter\n\nPrinter connection test\n\n0123456789 ABCDEFGHIJKLMNOPQRSTUVWXYZ\n");
        HttpURLConnection c=(HttpURLConnection)new URL("http://"+host+":631"+path).openConnection(Proxy.NO_PROXY);
        try{
            c.setInstanceFollowRedirects(false);
            c.setConnectTimeout(timeout);c.setReadTimeout(timeout);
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
