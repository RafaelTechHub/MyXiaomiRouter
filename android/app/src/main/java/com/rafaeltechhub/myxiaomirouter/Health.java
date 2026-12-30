package com.rafaeltechhub.myxiaomirouter;

import java.util.*;

/** IPv4 readiness with optional route-verified quality. Missing evidence never becomes a failed link. */
final class Health {
    static final int UNKNOWN=-1, ABSENT=-2;
    static final long MINUTE=60_000L, DAY=1440*MINUTE;
    final int first,second;
    final List<String> notes=new ArrayList<>();

    static final class Measurement {
        final long stamp;
        final String address;
        final boolean available;
        final double loss,latency,jitter;
        Measurement(long stamp,String address,boolean up,double loss,double latency,double jitter){
            this.stamp=stamp;this.address=address;available=up;
            this.loss=loss;this.latency=latency;this.jitter=jitter;
        }
        boolean applies(long now,Map<String,String> row){
            return now>=stamp&&now-stamp<=5*MINUTE&&address!=null&&valid(address)
                    &&address.equals(row.get("IPv4 address"))&&"Connected".equals(row.get("Link"));
        }
        boolean complete(){
            return Double.isFinite(loss)&&loss>=0&&loss<100&&Double.isFinite(latency)&&latency>=0
                    &&Double.isFinite(jitter)&&jitter>=0;
        }
        int score(int readiness){
            if(readiness<=0)return readiness;
            if(!available)return 0;
            if(!complete())return UNKNOWN;
            double cost=Math.min(50,loss*5)+Math.min(25,Math.max(0,latency-40)/4)
                    +Math.min(25,Math.max(0,jitter-5));
            return Math.max(1,(int)Math.round(readiness-cost));
        }
    }
    private int source(NativeWan tracker,Map<String,String> row,String name,Measurement probe,long now){
        double[] v=tracker.samples.get(name);
        if(v!=null&&!"Disconnected".equals(row.get("Link"))){
            notes.add(name+" · Native tracker · "+Performance.fmt(v[0])+"% loss · "+
                Performance.fmt(v[1])+" ms latency · "+(Double.isFinite(v[2])?Performance.fmt(v[2])+" ms jitter":"Jitter unavailable"));
            if(tracker.complete(name)&&(probe==null||probe.available||!probe.applies(now,row))){
                return new Measurement(now,row.get("IPv4 address"),true,v[0],v[1],v[2]).score(grade(row,name));
            }
        }else notes.add(name+" · No fresh native metrics · using standard checks");
        return adjusted(row,name,probe,now);
    }

    private int adjusted(Map<String,String> row,String name,Measurement m,long now){
        int readiness=grade(row,name);
        if(m==null||!m.applies(now,row)){
            if(readiness>0)notes.add(name+" · IPv4 readiness only. Internet not measured.");
            return readiness;
        }
        if(!m.available)notes.add(name+" · Router reports no internet twice. Check the modem and repeat.");
        else{
            notes.add(name+" · HTTPS verified · "+Performance.fmt(m.loss)+"% loss · "+
                Performance.fmt(m.latency)+" ms latency · "+Performance.fmt(m.jitter)+" ms jitter");
            if(!m.complete())notes.add(name+" · Insufficient ping replies. Quality score unavailable.");
            else if(m.loss>0||m.latency>40||m.jitter>5)
                notes.add(name+" · Repeat near the router or on Ethernet to separate Wi-Fi and ISP issues.");
        }
        return m.score(readiness);
    }
    Health(Snapshot d){this(d,Collections.emptyMap(),0);}
    Health(Snapshot d,Map<String,Measurement> measurements,long now){
        first=source(d.tracker,d.wan1,"WAN1",measurements.get("WAN1"),now);
        second=d.wan2.isEmpty()?(d.dualEnabled?UNKNOWN:ABSENT):source(d.tracker,d.wan2,"WAN2",measurements.get("WAN2"),now);
        if(d.wan2.isEmpty()&&d.tracker.samples.containsKey("WAN2"))
            source(d.tracker,d.wan2,"WAN2",null,now);
        for(String warning:d.health)
            if(!warning.startsWith("WAN1 ")&&!warning.startsWith("WAN2 "))notes.add(warning);
    }

    static boolean valid(String addresses){
        if(addresses==null)return false;
        for(String ip:addresses.split("[,;\\s]+")){
            String[] parts=ip.split("\\.",-1);
            if(parts.length!=4)continue;
            boolean ok=true;
            for(String p:parts)if(!p.matches("[0-9]{1,3}")||Integer.parseInt(p)>255){ok=false;break;}
            if(ok&&Integer.parseInt(parts[0])>0&&Integer.parseInt(parts[0])<224)return true;
        }
        return false;
    }

    private int grade(Map<String,String> row,String wan){
        if("Disconnected".equals(row.get("Link"))){
            notes.add(wan+" · High confidence · Router reports link down. Check the modem and Ethernet cable.");
            return 0;
        }
        if(!"Connected".equals(row.get("Link"))){
            notes.add(wan+" · Link unknown. Refresh or check the router session.");
            return UNKNOWN;
        }
        boolean ip=valid(row.get("IPv4 address")),gw=valid(row.get("Gateway")),dns=valid(row.get("DNS"));
        if(!ip)notes.add(wan+" · Medium confidence · No usable IPv4 address reported. Check the lease or ISP login.");
        else if(!gw)notes.add(wan+" · Medium confidence · Gateway missing from router data. Verify the WAN route.");
        if(!dns)notes.add(wan+" · Medium confidence · No IPv4 DNS reported. Verify with DNS benchmark.");
        return 40+(ip?35:0)+(gw?10:0)+(dns?15:0);
    }

    static int combined(int one,int two){
        if(two==ABSENT)return one;
        return one<0||two<0?UNKNOWN:(one+two+1)/2;
    }

    static final class Event {
        final long time;
        final String description;
        Event(long time,String description){this.time=time;this.description=description;}
    }

    /** Average valid readings in 24 time buckets. Track individual outages independently. */
    static final class Trend {
        final long end,span;
        final int[][] rows=new int[3][24],sum=new int[3][24],count=new int[3][24];
        final int[] previous={UNKNOWN,UNKNOWN};
        final ArrayDeque<Event> events=new ArrayDeque<>();
        int samples,known;
        long last;
        boolean dual;
        Trend(long now,int days){
            end=now;span=days*DAY;
            for(int[] r:rows)Arrays.fill(r,UNKNOWN);
        }
        void add(long at,int one,int two){
            if(at<end-span||at>end)return;
            int slot=Math.min(23,(int)((at-end+span)*24/span));
            int score=combined(one,two);
            if(score>=0)known++;
            if(two!=ABSENT)dual=true;
            record(0,slot,score);record(1,slot,one);record(2,slot,two);
            transition(0,at,one);transition(1,at,two);
            last=at;samples++;
        }
        void record(int row,int slot,int value){
            if(value<0)return;
            int total=sum[row][slot]+=value;
            int n=++count[row][slot];
            rows[row][slot]=(total+n/2)/n;
        }
        void transition(int port,long at,int value){
            int before=at-last>2*MINUTE?UNKNOWN:previous[port];
            if(value==0&&before!=0||value>0&&before==0){
                events.addFirst(new Event(at,"WAN"+(port+1)+(value==0?" · Down observed":" · Positive score restored")));
                if(events.size()>10)events.removeLast();
            }
            previous[port]=value;
        }
    }
}
