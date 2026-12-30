package com.rafaeltechhub.myxiaomirouter;

public final class HealthTest {
    public static void main(String[] args){
        assert HealthMonitor.due(300000,0,true,true,false);
        assert !HealthMonitor.due(300000,200000,true,true,false);
        assert !HealthMonitor.due(300000,0,true,true,true);
        assert !HealthMonitor.due(300000,0,true,false,false);
        assert !HealthMonitor.due(300000,0,false,true,false);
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
        String ip="192.168.1.2";
        Health.Measurement q=new Health.Measurement(now,ip,true,2,80,10);
        assert q.applies(now+5*m,d.wan1)&&!q.applies(now+5*m+1,d.wan1);
        assert q.score(100)==75;
        assert new Health(d,java.util.Collections.singletonMap("WAN1",q),now).first==75;
        assert new Health(d,java.util.Collections.singletonMap("WAN1",q),now+6*m).first==100;
        assert new Health.Measurement(now,ip,true,90,400,100).score(65)==1;
        assert new Health.Measurement(now,ip,false,0,0,0).score(100)==0;
        assert new Health.Measurement(now,ip,true,100,Double.NaN,Double.NaN).score(100)==Health.UNKNOWN;
        d.wan1.put("IPv4 address","192.168.1.3");
        assert !q.applies(now,d.wan1);
        Performance.Report report=new Performance.Report();
        for(int i=0;i<3;i++){
            Performance.Reading row=report.rows[0][i]=new Performance.Reading();
            row.sent=5;
            row.replies.addAll(java.util.Arrays.asList(15.,12.,14.,16.,17.));
        }
        assert Performance.quality(report,now,ip).score(100)==100;
        report.rows[0][0].replies.remove(4);
        assert Performance.quality(report,now,ip).loss==10;
        report.rows[0][2].replies.remove(4);
        assert Performance.quality(report,now,ip)==null;
        System.out.println("Android measured quality, health scores, gaps and incident tests passed");
    }
}
