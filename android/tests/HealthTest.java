package com.rafaeltechhub.myxiaomirouter;

public final class HealthTest {
    public static void main(String[] args){
        Snapshot d=new Snapshot();
        assert new Health(d).first==Health.UNKNOWN;
        assert new Health(d).second==Health.ABSENT;
        d.wan1.put("Link","Connected");
        d.wan1.put("IPv4 address","0.0.0.0");
        d.wan1.put("Gateway","999.2.3.4");
        assert new Health(d).first==40;
        d.wan1.put("IPv4 address","192.168.1.2");
        d.wan1.put("Gateway","192.168.1.1");
        d.wan1.put("DNS","0.0.0.0, 1.1.1.1");
        assert new Health(d).first==100;
        d.dualEnabled=true;
        assert new Health(d).second==Health.UNKNOWN;
        d.wan2.put("Link","Disconnected");
        Health state=new Health(d);
        assert state.second==0;
        assert Health.combined(state.first,state.second)==50;
        assert Health.combined(100,Health.UNKNOWN)==Health.UNKNOWN;
        assert Health.combined(85,Health.ABSENT)==85;
        long now=Health.DAY*100,m=Health.MINUTE;
        Health.Trend t=new Health.Trend(now,1);
        t.add(now-Health.DAY-1,0,0);
        assert t.samples==0;
        t.add(now-12*m,100,0);
        t.add(now-11*m,100,0);
        t.add(now-10*m,100,Health.UNKNOWN);
        t.add(now-9*m,100,100);
        assert t.events.size()==1;
        t.add(now-8*m,0,100);
        t.add(now-7*m,100,100);
        assert t.events.size()==3&&t.events.peekFirst().description.contains("restored");
        t.add(now-5*m,100,0);
        t.add(now,100,100);
        assert t.events.size()==4;
        assert t.rows[0][23]==71&&t.rows[1][23]==88&&t.rows[2][23]==57;
        assert t.rows[0][22]==Health.UNKNOWN;
        assert t.known==7&&t.samples==8;
        System.out.println("Android health scores, gaps and incident tests passed");
    }
}
