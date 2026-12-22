package com.rafaeltechhub.myxiaomirouter;

import java.io.*;
import java.util.*;
import java.util.concurrent.*;
import java.util.concurrent.atomic.AtomicBoolean;
import java.net.*;
import javax.net.ssl.HttpsURLConnection;

final class PhoneTest {
    static int transfer(int size,boolean upload,AtomicBoolean stop)throws Exception{
        if(stop.get())throw new InterruptedException();
        URL url=new URL("https://speed.cloudflare.com/"+(upload?"__up":"__down?bytes="+size+"&nonce="+UUID.randomUUID()));
        HttpsURLConnection c=(HttpsURLConnection)url.openConnection(Proxy.NO_PROXY);
        c.setUseCaches(false);c.setInstanceFollowRedirects(false);
        c.setConnectTimeout(5000);c.setReadTimeout(8000);
        c.setRequestProperty("Accept-Encoding","identity");
        try{
            byte[] block=new byte[32768];
            if(upload){
                c.setRequestMethod("POST");c.setDoOutput(true);c.setFixedLengthStreamingMode(size);
                try(OutputStream stream=c.getOutputStream()){
                    for(int n=0;n<size;n+=block.length){
                        if(stop.get())throw new InterruptedException();
                        stream.write(block,0,Math.min(size-n,block.length));
                    }
                }
            }
            if(c.getResponseCode()!=200||c.getContentType()==null||
                !c.getContentType().startsWith(upload?"text/plain":"application/octet-stream"))throw new IOException();
            int count=0;
            try(InputStream input=c.getInputStream()){
                for(int n;(n=input.read(block))!=-1;){
                    if(stop.get())throw new InterruptedException();
                    count+=n;
                    if(count>(upload?4096:size))throw new IOException();
                }
            }
            if(!upload&&count!=size)throw new IOException();
            return size;
        }finally{c.disconnect();}
    }
    static double phase(ExecutorService workers,boolean upload,AtomicBoolean stop)throws Exception{
        List<Future<Integer>> jobs=new ArrayList<>();
        long start=System.nanoTime();
        for(int i=0;i<4;i++)jobs.add(workers.submit(()->{
            int bytes=0;
            int size=upload?250000:1000000;
            for(int n=0;n<5;n++){
                bytes+=transfer(size,upload,stop);
                if(System.nanoTime()-start>5000000000L)break;
                size=Math.min(upload?1250000:5000000,size*2);
            }
            return bytes;
        }));
        int total=0;
        for(Future<Integer> job:jobs)total+=job.get(25,TimeUnit.SECONDS);
        return total*8000.0/(System.nanoTime()-start);
    }
    static String measure(AtomicBoolean cancel){
        ExecutorService pool=Executors.newFixedThreadPool(4);
        try{
            transfer(1024,false,cancel);
            double down=phase(pool,false,cancel);
            double up=phase(pool,true,cancel);
            return String.format(Locale.US,"Download   %.2f Mbps\nUpload   %.2f Mbps",down,up);
        }catch(Exception e){
            return cancel.get()?"Test stopped.":"Measurement failed. Check internet access and retry.";
        }finally{cancel.set(true);pool.shutdownNow();}
    }
}
