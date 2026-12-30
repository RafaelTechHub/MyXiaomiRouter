package com.rafaeltechhub.myxiaomirouter;

import java.util.*;
import org.json.*;

final class Snapshot {
    static final String DASH="—";
    String model, firmware, name, policy="Single WAN";
    final Map<ModelControl,List<String>> detected=new LinkedHashMap<>();
    final Set<NetworkForm> forms=EnumSet.noneOf(NetworkForm.class);
    final Set<String> wanTypes=new LinkedHashSet<>();
    boolean dualEnabled,dualDetected,approvalDetected;
    String stagedVersion;
    boolean checkAdvertised,uploadAdvertised;
    String upgradeStatus="";
    boolean editable, hasClients;
    final NativeWan tracker=new NativeWan();
    boolean statusTracker;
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
    static class Device {
        String name,ip,mac,link,access;
        double down,up;
        long seconds;
        boolean manageable;
        Device(JSONObject x){
            manageable="0".equals(x.optString("isap"))&&"0".equals(x.optString("pctlv2"))
                &&"1".equals(x.optString("online"))&&obj(x,"authority").optString("wan").matches("[01]");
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
        d.tracker.read(status);
        d.statusTracker=!d.tracker.samples.isEmpty();
        d.model=value(hw.opt("platform"),hw.opt("model"));
        d.firmware=value(hw.opt("version"));
        d.editable=supported(status);
        if(!d.editable && ModelControl.matches(d,status))ModelControl.detect(r,d);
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
        links(d,r);
        return d;
    }
    static void links(Snapshot d,RouterClient r){
        JSONObject live=d.editable?obj(r.optional("xqnetwork/get_wan_status"),"ipv4"):new JSONObject();
        JSONObject primary=r.optional("xqnetwork/wan_info");
        d.tracker.read(primary);
        d.wan("WAN1",d.wan1,primary,live);
        JSONObject multi=(d.editable||d.dualDetected)?r.optional("misystem/get_ps_service?service=multiwan"):new JSONObject();
        d.tracker.read(multi);
        JSONObject m=obj(multi,"multiwan");
        if(m.has("enable"))d.dualEnabled=m.optInt("enable",-1)==1;
        if(m.optInt("enable",-1)==1){
            JSONObject p=obj(m,"policy");
            int mode=p.optInt("mode",-1);
            d.policy=mode==0?"Load balancing":mode==1?"WAN1 preferred":mode==2?"WAN2 preferred":"Dual WAN";
            JSONObject backup=r.optional("xqnetwork/wan_info?wan_name=WAN2");
            d.tracker.read(backup);
            d.wan("WAN2",d.wan2,backup,new JSONObject());
            String active=p.optString("currwan");
            if((mode==1&&active.equals("wan_2"))||(mode==2&&active.equals("wan")))d.health.add("Backup WAN is active. Check your preferred uplink.");
        }else if(!m.has("enable"))d.policy="Routing mode unavailable";
    }
}
