package com.rafaeltechhub.myxiaomirouter;

import java.io.*;
import java.net.*;
import java.security.SecureRandom;
import java.util.*;
import java.util.concurrent.*;

public final class DnsBenchmark {
    private static final String[] HOSTS={"www.microsoft.com","www.wikipedia.org","www.apple.com","www.mozilla.org","www.amazon.com"};
    private static final SecureRandom RANDOM=new SecureRandom();

    static List<String> candidates(String text) {
        Set<String> unique=new LinkedHashSet<>();
        for(String ip:text.trim().split("[,\\s]+")){
            if(ip.isEmpty())continue;
            String[] parts=ip.split("\\.",-1);
            if(parts.length!=4)throw new IllegalArgumentException("Invalid DNS address.");
            for(String part:parts){
                if(!part.matches("0|[1-9][0-9]{0,2}")||Integer.parseInt(part)>255)
                    throw new IllegalArgumentException("Invalid DNS address.");
            }
            int first=Integer.parseInt(parts[0]);
            if(first==0||first==127||first>=224||ip.startsWith("169.254."))
                throw new IllegalArgumentException("Choose unicast resolvers.");
            unique.add(ip);
        }
        if(unique.isEmpty()||unique.size()>10)throw new IllegalArgumentException("Enter 1–10 IPv4 resolvers.");
        return new ArrayList<>(unique);
    }

    static boolean global(int a,int b,int c) {
        return a>0&&a<224&&a!=10&&a!=127&&!(a==100&&b>=64&&b<=127)
            &&!(a==169&&b==254)&&!(a==172&&b>=16&&b<=31)
            &&!(a==192&&(b==168||(b==0&&(c==0||c==2))||(b==88&&c==99)))
            &&!(a==198&&(b==18||b==19||(b==51&&c==100)))&&!(a==203&&b==0&&c==113);
    }

    static byte[] query(String host,int id)throws IOException{
        ByteArrayOutputStream bytes=new ByteArrayOutputStream();
        DataOutputStream out=new DataOutputStream(bytes);
        out.writeShort(id); out.writeShort(256); out.writeShort(1);
        out.writeShort(0); out.writeInt(0);
        for(String s:host.split("\\.")){out.writeByte(s.length());out.writeBytes(s);}
        out.writeByte(0);out.writeShort(1);out.writeShort(1);
        return bytes.toByteArray();
    }

    static int word(byte[] b,int i){return ((b[i]&255)<<8)|(b[i+1]&255);}

    static String name(byte[] packet,int[] pos)throws IOException{
        StringBuilder result=new StringBuilder();
        int i=pos[0];
        boolean jumped=false;
        for(int hops=0;hops<128;hops++){
            int len=packet[i++]&255;
            if(len==0){
                if(!jumped)pos[0]=i;
                return result.toString().toLowerCase(Locale.ROOT);
            }
            if((len&192)==192){
                int pointer=((len&63)<<8)|(packet[i++]&255);
                if(pointer>=i-2)throw new IOException();
                if(!jumped)pos[0]=i;
                jumped=true;i=pointer;
            }else{
                if(len>63||result.length()+len>254)throw new IOException();
                if(result.length()>0)result.append('.');
                for(int n=0;n<len;n++){
                    int ch=packet[i++]&255;
                    if(ch<=32||ch>126||ch==46)throw new IOException();
                    result.append((char)ch);
                }
            }
        }
        throw new IOException();
    }

    static boolean valid(byte[] b,int id,String host){
        try{
            if(word(b,0)!=id||(word(b,2)&0xfa0f)!=0x8000||word(b,4)!=1)return false;
            int[] p={12};
            if(!host.equals(name(b,p))||word(b,p[0])!=1||word(b,p[0]+2)!=1)return false;
            p[0]+=4;
            Map<String,String> aliases=new HashMap<>();
            Set<String> answers=new HashSet<>();
            for(int i=0;i<word(b,6);i++){
                String owner=name(b,p);
                int type=word(b,p[0]),cls=word(b,p[0]+2),len=word(b,p[0]+8);
                p[0]+=10;
                int end=p[0]+len;
                if(end>b.length)return false;
                if(cls==1&&type==5){
                    aliases.put(owner,name(b,p));
                    if(p[0]!=end)return false;
                }else if(cls==1&&type==1&&len==4&&global(b[p[0]]&255,b[p[0]+1]&255,b[p[0]+2]&255))
                    answers.add(owner);
                p[0]=end;
            }
            for(int n=0;n<=aliases.size()&&host!=null;n++){
                if(answers.contains(host))return true;
                host=aliases.get(host);
            }
        }catch(IOException|IndexOutOfBoundsException ignored){}
        return false;
    }

    static double probe(String ip,String host){
        int id=RANDOM.nextInt(65536);
        try(DatagramSocket socket=new DatagramSocket()){
            byte[] q=query(host,id);
            InetSocketAddress address=new InetSocketAddress(InetAddress.getByName(ip),53);
            socket.connect(address);socket.setSoTimeout(1500);
            DatagramPacket reply=new DatagramPacket(new byte[4096],4096);
            long start=System.nanoTime();
            socket.send(new DatagramPacket(q,q.length,address));
            socket.receive(reply);
            byte[] data=Arrays.copyOf(reply.getData(),reply.getLength());
            if(data.length>=12&&word(data,0)==id&&(word(data,2)&0x8200)==0x8200){
                try(Socket tcp=new Socket(Proxy.NO_PROXY)){
                    tcp.connect(address,1500);tcp.setSoTimeout(1500);
                    DataOutputStream out=new DataOutputStream(tcp.getOutputStream());
                    out.writeShort(q.length);out.write(q);
                    DataInputStream in=new DataInputStream(tcp.getInputStream());
                    data=new byte[in.readUnsignedShort()];in.readFully(data);
                }
            }
            if(valid(data,id,host))return (System.nanoTime()-start)/1e6;
        }catch(IOException|SecurityException ignored){}
        return -1;
    }

    static class Score {
        final String ip;
        final List<Double> values=new ArrayList<>();
        Score(String address){ip=address;}
        double median(){
            int n=values.size();
            return n==0?Double.POSITIVE_INFINITY:(values.get(n/2)+values.get((n-1)/2))/2;
        }
        double tail(){return values.isEmpty()?Double.POSITIVE_INFINITY:values.get((int)Math.ceil(values.size()*0.95)-1);}
    }

    public static String run(String servers,int rounds)throws Exception{
        return run(servers,rounds,new ArrayList<>());
    }
    public static String run(String servers,int rounds,List<String> passed)throws Exception{
        passed.clear();
        if(rounds<1||rounds>5)throw new IllegalArgumentException("Choose 1–5 rounds.");
        List<String> ips=candidates(servers);
        ExecutorService pool=Executors.newFixedThreadPool(ips.size());
        List<Future<Score>> jobs=new ArrayList<>();
        List<Score> scores=new ArrayList<>();
        try{
            for(String ip:ips)jobs.add(pool.submit(()->{
                Score score=new Score(ip);
                for(int round=0;round<rounds;round++)for(String host:HOSTS){
                    if(Thread.interrupted())throw new InterruptedException();
                    double time=probe(ip,host);
                    if(time>=0)score.values.add(time);
                }
                Collections.sort(score.values);
                return score;
            }));
            for(Future<Score> job:jobs)scores.add(job.get());
        }finally{pool.shutdownNow();}
        int total=rounds*HOSTS.length;
        scores.sort(Comparator.comparingInt((Score s)->-s.values.size()).thenComparingDouble(Score::median).thenComparingDouble(Score::tail));
        StringBuilder report=new StringBuilder("Phone route • valid answers, median, 95th percentile");
        for(Score score:scores){
            report.append("\n").append(score.ip).append("   ").append(score.values.size()).append("/").append(total);
            if(!score.values.isEmpty())report.append(String.format(Locale.US,"   %.1f ms • %.1f ms",score.median(),score.tail()));
            String[] p=score.ip.split("\\.");
            if(score.values.size()==total&&global(Integer.parseInt(p[0]),Integer.parseInt(p[1]),Integer.parseInt(p[2])))passed.add(score.ip);
        }
        return report.toString();
    }
}
