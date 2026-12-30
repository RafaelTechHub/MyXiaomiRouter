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
    private Health current;
    private LinearLayout panel;
    private long sampled;
    private int days=1;
    private boolean storageError;
    private final Runnable poll=this::refresh;
    HealthMonitor(MainActivity activity){a=activity;}

    void pause(){a.main.removeCallbacks(poll);}
    void reset(){pause();current=null;panel=null;days=1;sampled=0;}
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
        Health reading=new Health(data);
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
        a.text(panel,"IPv4 readiness only. Internet access is untested. Sampled each minute while open.",13,a.muted,false);
        if(storageError)a.text(panel,"Local history unavailable. Check free storage.",14,a.ink,true);
        a.button(panel,"History and diagnostics",false,()->history(days));
    }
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
        a.text(body,"Link outages · last 10 events",16,a.ink,true);
        if(trend.events.isEmpty())a.text(body,trend.samples==0?"No observations":"No link transitions observed",14,a.muted,false);
        DateFormat format=DateFormat.getDateTimeInstance(DateFormat.SHORT,DateFormat.SHORT);
        for(Health.Event e:trend.events)a.text(body,format.format(new Date(e.time))+" · "+e.description,14,a.ink,false);
        a.text(body,"Connected link 40 · IPv4 address +35 · gateway +10 · DNS +15. Dual WAN uses the average. Missing readings never count as outages.",13,a.muted,false);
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
