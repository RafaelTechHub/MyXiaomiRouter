package com.rafaeltechhub.myxiaomirouter;

import android.app.AlertDialog;
import android.database.Cursor;
import android.database.sqlite.SQLiteDatabase;
import android.graphics.*;
import android.os.SystemClock;
import android.view.*;
import android.widget.*;
import java.text.DateFormat;
import java.util.*;

final class HealthMonitor {
    final MainActivity a;
    private final Map<String,Health.Measurement> measurements=new HashMap<>();
    private Health current;
    private LinearLayout panel;
    private long sampled;
    private int days=1;
    private boolean storageError;
    private final Runnable poll=this::refresh;
    HealthMonitor(MainActivity activity){a=activity;}

    void pause(){a.main.removeCallbacks(poll);}
    void reset(){pause();measurements.clear();current=null;panel=null;days=1;sampled=0;}
    void schedule(){
        pause();
        if(a.visible&&a.router!=null)
            a.main.postDelayed(poll,Math.max(1000,Health.MINUTE-(SystemClock.elapsedRealtime()-sampled)));
    }

    private void refresh(){
        if(!a.visible||a.router==null)return;
        if(a.busy||a.polling){a.main.postDelayed(poll,5000);return;}
        RouterClient r=a.router;
        Snapshot profile=a.data;
        int session=a.generation;
        a.io.execute(()->{
            if(!a.visible)return;
            Snapshot d=new Snapshot();
            d.editable=profile.editable;d.dualEnabled=profile.dualEnabled;d.dualDetected=profile.dualDetected;
            try{Snapshot.links(d,r);}catch(Exception unavailable){d=new Snapshot();}
            if(!a.visible)return;
            if(d.wan2.isEmpty()&&!profile.wan2.isEmpty()&&d.policy.equals("Routing mode unavailable"))
                d.dualEnabled=true;
            for(String note:profile.health)
                if(!note.startsWith("WAN")&&!note.startsWith("Backup"))d.health.add(note);
            final Snapshot reading=d;
            a.main.post(()->{
                if(a.visible&&session==a.generation&&profile==a.data)observe(reading);
            });
        });
    }

    private SQLiteDatabase open(){
        return a.openOrCreateDatabase("health.db",0,null);
    }
    int keep(){return a.prefs.getInt("health.days",30);}
    private void prune(SQLiteDatabase db,int retention){
        db.delete("health","stamp < ?",new String[]{Long.toString(System.currentTimeMillis()-retention*Health.DAY)});
    }
    void observe(Snapshot data){
        long when=SystemClock.elapsedRealtime();
        measurements.entrySet().removeIf(e->!e.getValue().applies(when,
                e.getKey().equals("WAN1")?data.wan1:data.wan2));
        Health reading=new Health(data,measurements,when);
        current=reading;sampled=SystemClock.elapsedRealtime();schedule();
        String host=a.router.host;
        long time=System.currentTimeMillis();
        a.io.execute(()->{
            boolean failed=false;
            try(SQLiteDatabase db=open()){
                db.execSQL("CREATE TABLE IF NOT EXISTS health(stamp INTEGER,host TEXT,first INTEGER,second INTEGER,PRIMARY KEY(stamp,host))");
                db.execSQL("INSERT OR REPLACE INTO health VALUES(?,?,?,?)",new Object[]{time,host,reading.first,reading.second});
                prune(db,keep());
            }catch(RuntimeException unavailable){failed=true;}
            final boolean error=failed;
            a.main.post(()->{
                if(current!=reading||a.isDestroyed())return;
                storageError=error;
                if(a.tab==0&&panel!=null)render(panel);
            });
        });
    }

    void render(LinearLayout parent){
        panel=parent;
        panel.removeAllViews();
        if(current==null)return;
        boolean stale=SystemClock.elapsedRealtime()-sampled>5*Health.MINUTE;
        int score=Health.combined(current.first,current.second);
        a.text(panel,stale?"Reading expired":score<0?"Score unavailable":score+" / 100",24,a.accent,true);
        if(!stale){
            a.field(panel,"WAN1",label(current.first));
            if(current.second!=Health.ABSENT)a.field(panel,"WAN2",label(current.second));
            for(String note:current.notes)a.text(panel,note,14,a.ink,false);
        }
        a.text(panel,"Readiness sampled each minute. Verified internet results adjust scores for five minutes.",13,a.muted,false);
        if(a.data.editable){
            if(a.data.dualEnabled)a.button(panel,"Test both WANs",true,()->test(true));
            if(!a.data.policy.equals("Load balancing"))
                a.button(panel,"Test active WAN",false,()->test(false));
        }
        if(storageError)a.text(panel,"Local history unavailable. Check free storage.",14,a.ink,true);
        a.button(panel,"History and diagnostics",false,()->history(days));
    }
    void accept(Performance p){accept(p,a.data);}
    void accept(Performance p,Snapshot fresh){
        if(!p.verified||!a.visible||p.test.r!=a.router)return;
        int count=0;
        for(Map.Entry<String,Performance.Report> e:p.reports.entrySet()){
            String wan=e.getKey();
            Map<String,String> row=wan.equals("WAN1")?fresh.wan1:fresh.wan2;
            Health.Measurement m=Performance.quality(e.getValue(),p.times.get(wan),row.get("IPv4 address"));
            measurements.remove(wan);
            if(m!=null&&m.applies(SystemClock.elapsedRealtime(),row)){
                measurements.put(wan,m);count++;
            }
        }
        if(count<p.reports.size())a.notice.setText("Some results unavailable. Check local Wi-Fi and refresh the WAN links.");
        observe(fresh);
    }

    private void test(boolean both){
        a.confirm(both?"Measure both WANs?":"Measure the active WAN?",
                (both?"Temporarily routes this phone through each WAN. Force-closing may leave a rule. ":"No routing changes. ")+
                "Checks Xiaomi WAN status and public IPv4 with ipify. Pings Google, Cloudflare and the router. Keep this app open until finished.",()->{
            a.cancel.set(false);
            Adaptive task=new Adaptive(a,a.notice);
            Performance test=new Performance(task);
            task.performance=test;test.qualityOnly=true;
            Snapshot fresh=new Snapshot();
            fresh.editable=a.data.editable;
            fresh.dualEnabled=a.data.dualEnabled;
            Map<String,Health.Measurement> outages=new HashMap<>();
            a.notice.setKeepScreenOn(true);
            a.run("Checking internet availability…",()->{
                try{
                    task.route();
                    int[] status=Failover.health(task.r.get("xqnetdetect/nettb2").getJSONArray("info"));
                    if(isDown(status[0])||a.data.dualEnabled&&isDown(status[1])){
                        Thread.sleep(2000);task.route();
                        int[] again=Failover.health(task.r.get("xqnetdetect/nettb2").getJSONArray("info"));
                        for(int i=0;i<(a.data.dualEnabled?2:1);i++){
                            if(isDown(status[i])&&isDown(again[i])){
                                String ip=(i==0?a.data.wan1:a.data.wan2).get("IPv4 address");
                                outages.put("WAN"+(i+1),new Health.Measurement(SystemClock.elapsedRealtime(),ip,false,
                                        Double.NaN,Double.NaN,Double.NaN));
                            }
                        }
                        if(!outages.isEmpty()&&both)return "Router reported a WAN failure. Dual test skipped.";
                    }
                    return both?task.session(false):test.active();
                }catch(Adaptive.Stop stop){return stop.getMessage();}
                catch(Exception unavailable){return "Unable to verify this path. Check the router and Wi-Fi.";}
                finally{
                    if(a.visible&&!a.cancel.get())Snapshot.links(fresh,task.r);
                }
            },result->{
                a.notice.setKeepScreenOn(false);
                a.notice.setText(result);
                if(!a.visible||a.router!=task.r)return;
                if(fresh.wan1.isEmpty())return;
                measurements.clear();
                measurements.putAll(outages);
                if(test.verified)accept(test,fresh);else observe(fresh);
            });
        });
    }
    static boolean isDown(int code){return code==5||code==10||code==19;}
    static String label(int n){return n<0?"Unknown":n==0?"Down · 0":n+" / 100";}

    void history(int range){
        String host=a.router.host;
        days=range;
        a.run("Reading local history…",()->{
            long now=System.currentTimeMillis();
            Health.Trend trend=new Health.Trend(now,range);
            try(SQLiteDatabase db=open(); Cursor c=db.rawQuery(
                "SELECT stamp,first,second FROM health WHERE host=? AND stamp BETWEEN ? AND ? ORDER BY stamp",
                new String[]{host,String.valueOf(now-trend.span),String.valueOf(now)})){
                while(c.moveToNext())trend.add(c.getLong(0),c.getInt(1),c.getInt(2));
            }catch(RuntimeException error){throw new WanSettings.Problem("Local health history unavailable.");}
            return trend;
        },this::show);
    }

    private void show(Health.Trend trend){
        if(!a.visible)return;
        ScrollView scroll=new ScrollView(a);
        LinearLayout body=a.box(null,false);
        body.setBackgroundColor(a.panel);body.setPadding(a.dp(16),a.dp(12),a.dp(16),a.dp(16));
        scroll.addView(body);
        AlertDialog dialog=new AlertDialog.Builder(a).setTitle("Network health").setView(scroll)
                .setNegativeButton("Close",null).create();
        LinearLayout ranges=a.box(body,true);
        for(int n:new int[]{1,7,30})a.button(ranges,n==1?"24 h":n+" d",n==days,()->{
            dialog.dismiss();history(n);
        });
        a.text(body,trend.known+" of "+trend.samples+" readings scored",15,a.ink,true);
        a.text(body,"Average score per interval, oldest first. Gray ticks mean no score.",13,a.muted,false);
        for(int i=0;i<(trend.dual?3:2);i++){
            String title=i==0?"Network":"WAN"+i;
            a.text(body,title,14,a.ink,true);
            int[] row=trend.rows[i];
            View chart=new View(a){
                final Paint pen=new Paint(Paint.ANTI_ALIAS_FLAG);
                @Override protected void onDraw(Canvas c){
                    float w=getWidth()/24f,h=getHeight()-a.dp(4);
                    for(int j=0;j<24;j++){
                        int score=row[j];
                        pen.setColor(score<0?a.soft:score==0?0xffdf5948:score<100?0xffc57a18:a.accent);
                        float y=score<0?h/2:h*(100-score)/100f;
                        c.drawRect(j*w,y,(j+.92f)*w,y+a.dp(4),pen);
                    }
                }
            };
            IntSummaryStatistics stats=Arrays.stream(row).filter(v->v>=0).summaryStatistics();
            String desc=stats.getCount()==0?"No observations":"Lowest average "+stats.getMin()+" / 100";
            chart.setContentDescription(a.wanText(title)+" · "+desc);
            body.addView(chart,new LinearLayout.LayoutParams(-1,a.dp(64)));
            a.text(body,desc,13,a.muted,false);
        }
        a.text(body,"Link or internet outages · last 10 events",16,a.ink,true);
        if(trend.events.isEmpty())a.text(body,trend.samples==0?"No observations":"No link transitions observed",14,a.muted,false);
        DateFormat format=DateFormat.getDateTimeInstance(DateFormat.SHORT,DateFormat.SHORT);
        for(Health.Event e:trend.events)a.text(body,format.format(new Date(e.time))+" · "+e.description,14,a.ink,false);
        a.text(body,"Connected link 40 · IPv4 address +35 · gateway +10 · DNS +15. Verified paths deduct up to 50 for loss, 25 for latency and 25 for jitter. Dual WAN uses the average. Missing readings never count as outages.",13,a.muted,false);
        a.button(body,"Keep history · "+keep()+" days",false,()->{
            dialog.dismiss();retention();
        });
        dialog.show();
    }

    private void retention(){
        new AlertDialog.Builder(a).setTitle("History on this phone · all routers")
            .setItems(new String[]{"24 hours","7 days","30 days","90 days"},(d,i)->{
                int n=new int[]{1,7,30,90}[i];
                Runnable save=()->a.run("Updating history…",()->{
                    try(SQLiteDatabase db=open()){prune(db,n);}
                    a.prefs.edit().putInt("health.days",n).apply();
                    return true;
                },done->history(days));
                if(n<keep())a.confirm("Shorten history?","Delete readings older than "+n+" days for all routers on this phone?",save);
                else save.run();
            }).setNegativeButton("Cancel",null).show();
    }
}
