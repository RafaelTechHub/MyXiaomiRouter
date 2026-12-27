package com.rafaeltechhub.myxiaomirouter;

import android.os.SystemClock;
import android.view.View;
import android.widget.LinearLayout;
import android.widget.TextView;
import java.io.IOException;
import org.json.*;

/** Foreground observation only. The user controls WAN1 service on a second device. */
final class Failover {
    private static final String RESUME="Restore WAN1 internet now, then tap WAN1 restored.";
    final MainActivity a;
    final RouterClient r;
    final Adaptive observer;
    final TextView status,paused,restored,stop;
    volatile boolean running,asked,confirmed,resumed,restoreDue;

    static void render(MainActivity a){
        if(!a.data.editable||a.data.wan2.isEmpty())return;
        LinearLayout card=a.card("Guided failover test");
        if(!"Load balancing".equals(a.data.policy)){
            a.text(card,"Available in load balancing mode. This test never changes your routing policy.",14,a.muted,false);
            return;
        }
        new Failover(a,card);
    }
    private Failover(MainActivity activity,LinearLayout card){
        a=activity;r=a.router;
        a.text(card,"Keep this phone on your router’s Wi-Fi and this screen open. Use another device to pause WAN1 upstream. Leave both cables connected.",14,a.muted,false);
        status=a.text(card,"Keep both links online until prompted.",14,a.ink,true);
        observer=new Adaptive(a,status);
        a.button(card,"Start guided test",true,()->a.confirm("Check WAN2 backup?",
            "Pausing WAN1 may interrupt every device. The test checks IPv4 HTTPS with ipify, sends DNS queries to Google DNS, and reads Xiaomi diagnostics. No router settings change. Restore WAN1 within 45 seconds, even if this app stops.",this::start));
        paused=a.button(card,"WAN1 paused",true,()->{});
        restored=a.button(card,"WAN1 restored",true,()->{});
        stop=a.button(card,"Stop test",false,()->{});
        paused.setOnClickListener(v->{
            if(running&&asked&&!confirmed&&!resumed){
                confirmed=true;paused.setVisibility(View.GONE);
                status.setText("Measuring connectivity. Restore WAN1 within 45 seconds.");
                a.main.postDelayed(reminder,45000);
            }
        });
        restored.setOnClickListener(v->{
            if(running&&asked){
                resumed=true;stopReminder();status.setText("Checking both links after restoration…");
            }
        });
        stop.setOnClickListener(v->{
            if(running){
                a.cancel.set(true);
                status.setText(asked&&!resumed?"Stopped. Restore WAN1 internet now.":"Stopping…");
            }
        });
        hide();
    }
    private final Runnable reminder=this::remind;
    private void remind(){
        if(running&&confirmed&&!resumed){
            restoreDue=true;status.setText(RESUME);
        }
    }
    private void stopReminder(){
        a.main.removeCallbacks(reminder);
        paused.setVisibility(View.GONE);restored.setVisibility(View.GONE);
    }
    private void hide(){stopReminder();stop.setVisibility(View.GONE);status.setKeepScreenOn(false);}
    private void start(){
        if(a.busy||running||r!=a.router)return;
        a.cancel.set(false);running=true;asked=confirmed=resumed=restoreDue=false;
        observer.wifi=null;
        status.setKeepScreenOn(true);
        status.setText("Verifying both links. Leave WAN1 online.");
        stop.setVisibility(View.VISIBLE);
        a.run("Monitoring failover…",()->{
            try{return monitor();}
            catch(Exception e){
                String reason=e instanceof Adaptive.Stop?e.getMessage():"Router or connection check failed.";
                return (asked&&!resumed?"Restore WAN1 internet now. ":"")+"Inconclusive. "+reason;
            }
        },message->{running=false;hide();status.setText(message);});
    }

    static int[] health(JSONArray info){
        int[] values={-1,-1};
        boolean[] seen=new boolean[2];
        for(int i=0;i<info.length();i++){
            JSONObject x=info.optJSONObject(i);
            if(x==null)continue;
            String name=x.optString("name");
            int w=name.equals("wan")?0:name.equals("wan_2")?1:-1;
            if(w<0)continue;
            if(seen[w])return new int[]{-1,-1};
            seen[w]=true;
            if(x.optInt("disabled",1)==0)values[w]=x.optInt("error",-1);
        }
        return values;
    }
    static boolean outage(int[] h){return h[1]==0&&(h[0]==5||h[0]==10||h[0]==19);}
    static boolean online(int[] h){return h[0]==0&&h[1]==0;}
    static final class Samples {
        int count,ok,streak,web;
        void record(boolean dns,boolean https){
            count++;
            if(https)web++;
            if(dns&&https){ok++;streak++;}else streak=0;
        }
        String verdict(boolean observed){
            if(!observed)return "Inconclusive. Xiaomi did not confirm WAN1 loss with WAN2 online.";
            if(count<3)return "Inconclusive. Fewer than three samples during the confirmed outage.";
            if(ok==count)return "Service stayed available during all sampled checks while WAN1 was down.";
            if(streak>=3)return "Service recovered. The last three DNS and HTTPS checks succeeded.";
            if(web==0)return "No IPv4 HTTPS access observed during the outage.";
            return "Intermittent connectivity. DNS or HTTPS failed during the last three checks.";
        }
    }
    private int[] diagnostics()throws Exception{
        observer.route();
        return health(r.get("xqnetdetect/nettb2").getJSONArray("info"));
    }
    private void guard(boolean initial)throws Exception{
        observer.route();observer.configuration(initial,0);
        Adaptive.check(!observer.rules().containsKey(observer.mac),"A device policy routes this phone. Cannot isolate failover.");
        for(String path:new String[]{"xqnetwork/wan_info","xqnetwork/wan_info?wan_name=WAN2"})
            Adaptive.check(r.get(path).getJSONObject("info").optInt("link",-1)==1,"Both Ethernet links must stay connected.");
    }
    private void probe(Samples samples)throws Exception{
        observer.route();
        boolean dns=DnsBenchmark.probe("8.8.8.8","api.ipify.org")>=0,web=false;
        try{observer.exit();web=true;}catch(IOException ignored){}
        observer.route();
        samples.record(dns,web);
    }
    private void healthy(boolean initial)throws Exception{
        guard(initial);
        Adaptive.check(online(diagnostics()),"Xiaomi did not report both WANs online.");
        Samples checks=new Samples();probe(checks);
        Adaptive.check(checks.ok==1,"IPv4 HTTPS or DNS failed. Check connectivity.");
    }
    private String monitor()throws Exception{
        healthy(true);
        observer.active();
        a.main.post(()->{
            if(!running||a.cancel.get()||!a.visible)return;
            asked=true;
            status.setText("Pause WAN1 upstream now. Keep Ethernet connected, then tap WAN1 paused.");
            paused.setVisibility(View.VISIBLE);restored.setVisibility(View.VISIBLE);
        });
        long limit=SystemClock.elapsedRealtime()+45000;
        while(!confirmed&&!resumed){
            observer.active();
            Adaptive.check(SystemClock.elapsedRealtime()<limit,"Pause was not confirmed in time.");
            Thread.sleep(200);
        }
        if(!confirmed)return "No outage confirmed. Test cancelled.";
        limit=SystemClock.elapsedRealtime()+45000;
        Samples samples=new Samples();
        boolean verified=false;
        while(!resumed&&!restoreDue&&SystemClock.elapsedRealtime()<limit){
            guard(false);
            if(resumed||restoreDue)break;
            int[] h=diagnostics();
            if(resumed||restoreDue)break;
            if(!outage(h)){
                if(verified||h[1]!=0){verified=false;break;}
                progress("Waiting for Xiaomi to confirm WAN1 loss…");
            }else{
                verified=true;
                Samples reading=new Samples();probe(reading);
                if(resumed||restoreDue)break;
                samples.record(reading.ok==1,reading.web==1);
                progress(samples.ok+" of "+samples.count+" DNS + HTTPS checks passed. Restore WAN1 within 45 seconds.");
                if(samples.count>=6)break;
            }
            Thread.sleep(1200);
        }
        a.main.post(this::remind);
        limit=SystemClock.elapsedRealtime()+60000;
        while(!resumed){
            observer.active();
            Adaptive.check(SystemClock.elapsedRealtime()<limit,"Restoration was not confirmed.");
            Thread.sleep(200);
        }
        String verdict=samples.verdict(verified)+"\n"+samples.ok+"/"+samples.count+" paired checks passed.";
        try{
            guard(false);
            for(int i=0;i<4;i++){
                observer.active();Thread.sleep(1800);
                if(online(diagnostics())){
                    Samples recovery=new Samples();probe(recovery);
                    guard(false);
                    if(recovery.ok==1)return verdict+"\nBoth links online. Load balancing verified.";
                }
            }
            return verdict+"\nRecovery unconfirmed. Check both WANs.";
        }catch(Adaptive.Stop e){throw e;}
        catch(Exception ignored){return "Inconclusive. Could not verify recovery and routing. Check both WANs.";}
    }
    private void progress(String message){
        a.main.post(()->{if(running&&!resumed&&!restoreDue&&!a.cancel.get())status.setText(message);});
    }
}
