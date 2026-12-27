package com.rafaeltechhub.myxiaomirouter;
import java.util.*;
public class DnsTest {
    static void check(boolean x){if(!x)throw new AssertionError();}
    public static void main(String[] args)throws Exception{
        check(DnsBenchmark.candidates("8.8.8.8, 8.8.8.8 1.1.1.1").size()==2);
        for(String ip:new String[]{"","127.0.0.1","123.256.2.2","host","010.0.0.1","255.255.255.255"}){
            try{DnsBenchmark.candidates(ip);throw new AssertionError();}catch(IllegalArgumentException expected){}
        }
        String host="www.apple.com";
        byte[] q=DnsBenchmark.query(host,42);
        byte[] answer={(byte)192,12,0,1,0,1,0,0,0,60,0,4,8,8,8,8};
        byte[] reply=Arrays.copyOf(q,q.length+answer.length);
        System.arraycopy(answer,0,reply,q.length,answer.length);
        reply[2]=(byte)129;reply[3]=(byte)128;reply[7]=1;
        check(DnsBenchmark.valid(reply,42,host));
        check(!DnsBenchmark.valid(reply,43,host));
        check(!DnsBenchmark.valid(reply,42,"www.other.com"));
        for(int i=0;i<reply.length;i++)check(!DnsBenchmark.valid(Arrays.copyOf(reply,i),42,host));
        reply[reply.length-4]=10;
        check(!DnsBenchmark.valid(reply,42,host));
        System.out.println("DNS validation passed");
    }
}
