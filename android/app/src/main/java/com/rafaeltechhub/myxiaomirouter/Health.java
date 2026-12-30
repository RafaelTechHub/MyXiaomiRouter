package com.rafaeltechhub.myxiaomirouter;

import java.util.*;

/** Readiness only. Missing evidence never becomes a failed link. */
final class Health {
    static final int UNKNOWN=-1, ABSENT=-2;
    static final long MINUTE=60_000L, DAY=1440*MINUTE;
    final int first,second;
    final List<String> notes=new ArrayList<>();

    Health(Snapshot d){
        first=grade(d.wan1,"WAN1");
        second=d.wan2.isEmpty()?(d.dualEnabled?UNKNOWN:ABSENT):grade(d.wan2,"WAN2");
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
                events.addFirst(new Event(at,"WAN"+(port+1)+(value==0?" · Down observed":" · Link restored")));
                if(events.size()>10)events.removeLast();
            }
            previous[port]=value;
        }
    }
}
