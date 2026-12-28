package com.rafaeltechhub.myxiaomirouter;

import java.io.*;
import java.net.*;
import java.nio.charset.StandardCharsets;
import java.util.*;
import java.util.concurrent.TimeUnit;

/** Legacy mDNS queries request unicast replies on the router-facing interface. */
final class PrinterMdns {
    static final List<String> SERVICES=Arrays.asList("_ipp","_ipps","_printer","_pdl-datastream");

    static byte[] query(String type) throws IOException {
        ByteArrayOutputStream buffer=new ByteArrayOutputStream();
        DataOutputStream out=new DataOutputStream(buffer);
        out.writeShort(new Random().nextInt(65536));
        out.writeShort(0);
        out.writeShort(1);
        out.write(new byte[6]);
        for(String part:Arrays.asList(type,"_tcp","local")){
            out.writeByte(part.length());
            out.writeBytes(part);
        }
        out.writeByte(0);
        out.writeShort(12);
        out.writeShort(1);
        return buffer.toByteArray();
    }

    private final byte[] bytes;
    private int position;
    PrinterMdns(byte[] data){bytes=data;}

    int next() throws IOException {
        if(position>=bytes.length)throw new EOFException();
        return bytes[position++]&255;
    }
    int word() throws IOException {return next()*256+next();}

    List<String> name() throws IOException {
        List<String> parts=new ArrayList<>();
        int resume=-1;
        for(int i=0;i<32;i++){
            int start=position;
            int size=next();
            if(size==0){
                if(resume>=0)position=resume;
                return parts;
            }
            if((size&192)==192){
                int pointer=(size&63)*256+next();
                if(pointer>=start)throw new IOException();
                if(resume<0)resume=position;
                position=pointer;
            }else{
                if(size>63||position+size>bytes.length)throw new IOException();
                parts.add(new String(bytes,position,size,StandardCharsets.UTF_8));
                position+=size;
            }
        }
        throw new IOException();
    }

    boolean ipp;
    String printer() throws IOException {
        word();
        if((word()&32768)==0)return null;
        int questions=word(),answers=word();
        word();word();
        for(int i=0;i<questions;i++){name();word();word();}
        for(int i=0;i<answers;i++){
            List<String> owner=name();
            int type=word(),family=word()&32767,ttl=word()|word();
            int length=word(),end=position+length;
            if(end>bytes.length)throw new EOFException();
            if(type==12&&family==1&&ttl>0&&owner.size()==3&&
                    SERVICES.contains(owner.get(0).toLowerCase(Locale.ROOT))&&
                    "_tcp".equalsIgnoreCase(owner.get(1))&&"local".equalsIgnoreCase(owner.get(2))){
                List<String> target=name();
                if(position==end&&target.size()==4&&target.subList(1,4).equals(owner)){
                    String instance=target.get(0).replaceAll("\\p{C}","").trim();
                    if(!instance.isEmpty()){ipp="_ipp".equalsIgnoreCase(owner.get(0));return instance;}
                }
            }
            position=end;
        }
        return null;
    }

    static Map<String,String> discover(String router,Set<String> ippHosts){
        Map<String,String> result=new LinkedHashMap<>();
        try(MulticastSocket socket=new MulticastSocket(0)){
            InetAddress group=InetAddress.getByName("224.0.0.251");
            try(DatagramSocket route=new DatagramSocket()){
                route.connect(InetAddress.getByName(router),5353);
                socket.setNetworkInterface(NetworkInterface.getByInetAddress(route.getLocalAddress()));
            }
            socket.setTimeToLive(255);
            byte[] data=new byte[16384];
            for(int round=0;round<2;round++){
                for(String type:SERVICES){
                    byte[] q=query(type);
                    socket.send(new DatagramPacket(q,q.length,group,5353));
                }
                long until=System.nanoTime()+TimeUnit.MILLISECONDS.toNanos(700);
                while(System.nanoTime()<until&&result.size()<64){
                    socket.setSoTimeout((int)Math.max(1,(until-System.nanoTime())/1000000));
                    DatagramPacket packet=new DatagramPacket(data,data.length);
                    try{socket.receive(packet);}catch(SocketTimeoutException timeout){break;}
                    InetAddress addr=packet.getAddress();
                    if(packet.getPort()!=5353||!(addr instanceof Inet4Address)||!addr.isSiteLocalAddress()
                            ||router.equals(addr.getHostAddress()))continue;
                    try{
                        PrinterMdns parser=new PrinterMdns(Arrays.copyOf(data,packet.getLength()));
                        String label=parser.printer();
                        if(parser.ipp)ippHosts.add(addr.getHostAddress());
                        if(label!=null)result.putIfAbsent(addr.getHostAddress(),label);
                    }catch(IOException ignored){}
                }
            }
        }catch(IOException|RuntimeException ignored){ /* Manual IPP stays available. */ }
        return result;
    }
}
