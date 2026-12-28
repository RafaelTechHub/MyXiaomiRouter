package com.rafaeltechhub.myxiaomirouter;

import java.util.*;

final class PrinterStatus {
    final String updated=java.text.DateFormat.getDateTimeInstance().format(new Date());
    final Map<String,String> printerHealth=new LinkedHashMap<>(),knownPrinters=new LinkedHashMap<>();
    final Map<String,PrinterSnmp> supplies=new LinkedHashMap<>();
    final Map<String,String> printerHistory=new LinkedHashMap<>();
    void refreshPrinters(String host,PrinterStatus previous){
        Set<String> ipp=new LinkedHashSet<>();
        Map<String,String> found=PrinterMdns.discover(host,ipp);
        knownPrinters.putAll(found);
        if(previous!=null)for(Map.Entry<String,String> old:previous.knownPrinters.entrySet()){
            if(!found.containsKey(old.getKey())&&knownPrinters.size()<64){
                knownPrinters.put(old.getKey(),old.getValue());
                printerHealth.put(old.getKey(),"Offline or no longer advertising");
            }
        }
        if(found.isEmpty())return;
        java.util.concurrent.ExecutorService pool=java.util.concurrent.Executors.newFixedThreadPool(16);
        try{
            Map<String,java.util.concurrent.Future<String>> checks=new LinkedHashMap<>();
            Map<String,java.util.concurrent.Future<PrinterSnmp>> readings=new LinkedHashMap<>();
            for(String ip:found.keySet()){
                if(readings.size()>=8)break;
                readings.put(ip,pool.submit(()->PrinterSnmp.read(ip)));
                if(ipp.contains(ip))checks.put(ip,pool.submit(()->Ipp.health(ip)));
            }
            long end=System.nanoTime()+2500000000L;
            for(String ip:readings.keySet()){
                PrinterSnmp report=new PrinterSnmp();
                try{report=readings.get(ip).get(Math.max(1,end-System.nanoTime()),java.util.concurrent.TimeUnit.NANOSECONDS);}
                catch(Exception ignored){}
                supplies.put(ip,report);
                String status=report.state.isEmpty()?"Status unavailable":report.state;
                if(checks.containsKey(ip)){
                    try{status=checks.get(ip).get(Math.max(1,end-System.nanoTime()),java.util.concurrent.TimeUnit.NANOSECONDS);}
                    catch(Exception error){status="IPP status unavailable";}
                    if(report.available()&&(status.equals("Offline or unreachable")||status.equals("IPP status unavailable")))
                        status=(report.state.isEmpty()?"SNMP reachable":report.state)+" · IPP unavailable";
                }
                printerHealth.put(ip,status);
            }
        }finally{pool.shutdownNow();}
    }
}
