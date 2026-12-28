package com.rafaeltechhub.myxiaomirouter;

import java.util.*;
import org.json.*;

final class Snapshot {
    static final String DASH="—";
    String model, firmware, name, policy="Single WAN";
    boolean editable, hasClients;
    long uptime;
    double down,up;
    final List<Device> devices=new ArrayList<>();
    final List<String> health=new ArrayList<>();
    final Map<String,String> wan1=new LinkedHashMap<>(),wan2=new LinkedHashMap<>(),wireless=new LinkedHashMap<>();

    static JSONObject obj(JSONObject o,String key){
        JSONObject v=o.optJSONObject(key);
        return v==null?new JSONObject():v;
    }
    static String value(Object... values){
        for(Object o:values){
            if(o==null||o==JSONObject.NULL)continue;
            if(o instanceof JSONObject){
                JSONObject item=(JSONObject)o;
                o=value(item.opt("ip"),item.opt("address"));
            }
            if(o instanceof JSONArray){
                JSONArray a=(JSONArray)o;
                List<String> ips=new ArrayList<>();
                for(int i=0;i<a.length();i++){
                    String ip=value(a.opt(i));
                    if(!DASH.equals(ip))ips.add(ip);
                }
                o=String.join(", ",ips);
            }
            if(!o.toString().trim().isEmpty()&&!DASH.equals(o.toString()))return o.toString();
        }
        return DASH;
    }
    static boolean supported(JSONObject status){
        JSONObject hw=obj(status,"hardware");
        return "RN02".equals(hw.optString("platform"))&&"1.0.64".equals(hw.optString("version"));
    }
    final Map<String,String> printerHealth=new LinkedHashMap<>(),knownPrinters=new LinkedHashMap<>();
    final Map<String,PrinterSnmp> supplies=new LinkedHashMap<>();
    final Map<String,String> printerHistory=new LinkedHashMap<>();
    void refreshPrinters(String host,Snapshot previous){
        Set<String> ipp=new LinkedHashSet<>();
        Map<String,String> found=PrinterMdns.discover(host,ipp);
        printers(found);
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
    final List<Device> extraPrinters=new ArrayList<>();
    void printers(Map<String,String> hosts){
        Map<String,String> pending=new LinkedHashMap<>(hosts);
        extraPrinters.clear();
        for(Device device:devices){
            device.printer=null;
            for(String ip:device.ip.split(", ")){
                String name=pending.remove(ip);
                if(name!=null)device.printer=name;
            }
        }
        for(Map.Entry<String,String> entry:pending.entrySet()){
            Device device=new Device(new JSONObject());
            device.ip=entry.getKey();
            device.name=device.printer=entry.getValue();
            extraPrinters.add(device);
        }
    }
    static class Device {
        String name,ip,mac,link,access,printer;
        double down,up;
        long seconds;
        Device(JSONObject x){
            mac=value(x.opt("mac"));
            name=value(x.opt("name"),x.opt("oname"),mac);
            ip=value(x.opt("ip"));
            int type=x.optInt("type",-1);
            link=type==1?"Ethernet":type==2?"2.4 GHz":type==3?"5 GHz":"Other";
            JSONObject stats=obj(x,"statistics");
            down=stats.optDouble("downspeed",-1);up=stats.optDouble("upspeed",-1);
            seconds=stats.optLong("online",-1);
            int allow=obj(x,"authority").optInt("wan",-1);
            access=allow==1?"Allowed":allow==0?"Blocked":"Unknown";
        }
    }
    void status(JSONObject status){
        JSONObject wan=obj(status,"wan");
        down=wan.optDouble("downspeed",-1);up=wan.optDouble("upspeed",-1);
        uptime=status.optLong("upTime",-1);
    }
    void clients(JSONObject response){
        JSONArray list=response.optJSONArray("list");
        hasClients=list!=null;
        if(list==null)return;
        for(int i=0;i<list.length();i++){
            JSONObject x=list.optJSONObject(i);
            if(x!=null&&x.optInt("online")==1)devices.add(new Device(x));
        }
        Collections.sort(devices,(a,b)->Double.compare(b.down+b.up,a.down+a.up));
    }
    void wan(String title,Map<String,String> fields,JSONObject response,JSONObject live){
        JSONObject x=obj(response,"info"),details=obj(x,"details");
        JSONArray ips=x.optJSONArray("ipv4");
        JSONObject first=ips==null?x.optJSONObject("ipv4"):ips.optJSONObject(0);
        if(first==null)first=new JSONObject();
        String link=value(x.opt("link"),x.opt("status")).toLowerCase(Locale.ROOT);
        boolean yes=link.matches("1|true|online|up|connected"), no=link.matches("0|false|offline|down|disconnected");
        fields.put("Link",yes?"Connected":no?"Disconnected":"Unknown");
        fields.put("Type",value(live.opt("proto"),details.opt("wanType"),x.opt("wanType"),x.opt("proto")).toUpperCase(Locale.ROOT));
        String address=value(live.opt("ip"),x.opt("ipv4"),x.opt("ip"),details.opt("ipaddr"));
        fields.put("IPv4 address",address);
        fields.put("Gateway",value(live.opt("gw"),x.opt("gateWay"),x.opt("gateway"),first.opt("gateway"),details.opt("gateway")));
        JSONArray dns=new JSONArray().put(x.opt("dnsAddrs")).put(x.opt("dnsAddrs1"));
        String resolver=value(details.opt("dns"),dns,x.opt("dns"),first.opt("dns"),live.opt("dns"),new JSONArray().put(x.opt("dns1")).put(x.opt("dns2")));
        fields.put("DNS",resolver);
        fields.put("MTU",value(x.opt("mtu"),details.opt("mtu")));
        if(no)health.add(title+" is disconnected. Check the modem and Ethernet link.");
        else if(!yes)health.add(title+" link status unavailable. Refresh to check again.");
        else if(DASH.equals(address)||"0.0.0.0".equals(address))health.add(title+" has no reported IPv4 address. Check the modem lease.");
        else if(DASH.equals(resolver))health.add(title+" has no reported DNS servers. Check automatic or manual DNS.");
    }
    static Snapshot read(RouterClient r)throws Exception{
        Snapshot d=new Snapshot();
        JSONObject status=r.get(RouterClient.STATUS), hw=obj(status,"hardware");
        d.status(status);
        d.model=value(hw.opt("platform"),hw.opt("model"));
        d.firmware=value(hw.opt("version"));
        d.editable=supported(status);
        d.name=value(r.optional(RouterClient.NAME).opt("name"),"Xiaomi router");
        d.clients(r.optional("misystem/devicelist"));
        JSONObject wifi=r.optional("xqnetwork/wifi_detail_all");
        JSONArray bands=wifi.optJSONArray("info");
        if(bands!=null)for(int i=0;i<bands.length();i++){
            JSONObject x=bands.optJSONObject(i);
            if(x==null)continue;
            String band=d.editable&&i<2?(i==0?"2.4 GHz":"5 GHz"):"Radio "+(i+1);
            d.wireless.put(band,value(x.opt("ssid")));
            d.wireless.put(band+" channel",value(obj(x,"channelInfo").opt("channel"),x.opt("channel")));
            String sec=value(x.opt("encryption"));
            d.wireless.put(band+" security",sec.equals("psk2")?"WPA2":sec.equals("ccmp")?"WPA3":sec.equals("psk2+ccmp")?"WPA2 / WPA3":sec);
            if(x.optInt("status",-1)==0)d.health.add(band+" is disabled.");
            else if(sec.matches("none|open"))d.health.add(band+" is open. Review wireless security.");
        }
        JSONObject live=d.editable?obj(r.optional("xqnetwork/get_wan_status"),"ipv4"):new JSONObject();
        d.wan("WAN1",d.wan1,r.optional("xqnetwork/wan_info"),live);
        JSONObject m=d.editable?obj(r.optional("misystem/get_ps_service?service=multiwan"),"multiwan"):new JSONObject();
        if(m.optInt("enable",-1)==1){
            JSONObject p=obj(m,"policy");
            int mode=p.optInt("mode",-1);
            d.policy=mode==0?"Load balancing":mode==1?"WAN1 preferred":mode==2?"WAN2 preferred":"Dual WAN";
            d.wan("WAN2",d.wan2,r.optional("xqnetwork/wan_info?wan_name=WAN2"),new JSONObject());
            String active=p.optString("currwan");
            if((mode==1&&active.equals("wan_2"))||(mode==2&&active.equals("wan")))d.health.add("Backup WAN is active. Check your preferred uplink.");
        }else if(!m.has("enable"))d.policy="Routing mode unavailable";
        return d;
    }
}
