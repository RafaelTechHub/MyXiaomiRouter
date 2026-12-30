package com.rafaeltechhub.myxiaomirouter;

import android.widget.*;
import java.net.*;
import java.io.*;
import javax.net.ssl.*;
import java.util.*;
import java.util.concurrent.*;
import java.util.concurrent.atomic.AtomicBoolean;
import org.json.JSONObject;

/** One verified IPv4 path at a time. The Wi-Fi link itself may constrain phone scores. */
final class Performance {
    static final String HOST="speed.cloudflare.com";
    static final String[] PHASE={"Idle","Download","Upload"};
    final Adaptive test;
    final Map<String,Report> reports=new LinkedHashMap<>();
    boolean verified,qualityOnly;
    final Map<String,Long> times=new HashMap<>();
    void idle(String wan)throws Exception{
        test.route();
        Report report=new Report();
        ExecutorService pool=Executors.newFixedThreadPool(3);
        AtomicBoolean done=new AtomicBoolean();
        try{
            List<Future<Reading>> readings=new ArrayList<>();
            for(String target:new String[]{"1.1.1.1","8.8.8.8",test.r.host})
                readings.add(pool.submit(()->monitor(target,done)));
            for(int i=0;i<36;i++){test.active();Thread.sleep(250);}
            done.set(true);
            for(int i=0;i<3;i++)report.rows[0][i]=readings.get(i).get(5,TimeUnit.SECONDS);
            test.route();
            reports.put(wan,report);
            times.put(wan,android.os.SystemClock.elapsedRealtime());
        }finally{done.set(true);pool.shutdownNow();}
    }
    static Health.Measurement quality(Report report,long stamp,String address){
        Reading x=report.rows[0][0],y=report.rows[0][1],local=report.rows[0][2];
        if(x==null||y==null||local==null||local.sent<5||local.loss()>0||x.sent<5||y.sent<5)return null;
        return new Health.Measurement(stamp,address,true,(x.loss()+y.loss())/2,
                (x.median()+y.median())/2,(x.jitter()+y.jitter())/2);
    }
    Performance(Adaptive test){this.test=test;}
    static final class Reading {
        int sent;
        List<Double> replies=new ArrayList<>();
        double loss(){return sent==0?Double.NaN:100.0*(sent-replies.size())/sent;}
        double median(){
            List<Double> sorted=new ArrayList<>(replies);
            Collections.sort(sorted);int n=sorted.size();
            return n==0?Double.NaN:(sorted.get(n/2)+sorted.get((n-1)/2))/2;
        }
        double jitter(){
            if(replies.size()<2)return Double.NaN;
            double sum=0;
            for(int i=1;i<replies.size();i++)sum+=Math.abs(replies.get(i)-replies.get(i-1));
            return sum/(replies.size()-1);
        }
    }
    static final class Report {
        double[] mbps=new double[3],single=new double[3];
        Reading[][] rows=new Reading[3][3];
        double delay(int phase,int host){
            Reading base=rows[0][host],loaded=rows[phase][host];
            if(Math.min(base.replies.size(),loaded.replies.size())<5)return Double.NaN;
            return loaded.median()-base.median();
        }
        String advice(){
            for(Reading[] row:rows)if(row[2].loss()>0||row[2].median()>10)
                return "Retest near the router. Local Wi-Fi delay or missed replies may affect these readings.";
            for(int i=1;i<=2;i++)if(Math.min(delay(i,0),delay(i,1))>=20)
                return PHASE[i]+" adds ≥20 ms on both targets. Check competing traffic and queue management.";
            for(Reading[] row:rows)for(Reading x:row)if(x.loss()>0||x.jitter()>=15)
                return "Repeat at another time to confirm missed replies or unstable latency. Ping responses can be rate limited.";
            for(int i=1;i<=2;i++)for(int j=0;j<2;j++)if(Double.isNaN(delay(i,j)))
                return "Too few replies for a complete loaded latency comparison. Retest before drawing conclusions.";
            return "No strong queueing or loss signal. Compare with a wired test before changing settings.";
        }
    }

    // Connect to the selected A record, preserving the original TLS hostname.
    int transfer(InetAddress ip,boolean up,int size)throws Exception{
        test.active();
        try(Socket raw=test.wifi.getSocketFactory().createSocket()){
            raw.connect(new InetSocketAddress(ip,443),5000);raw.setSoTimeout(8000);
            SSLSocketFactory factory=(SSLSocketFactory)SSLSocketFactory.getDefault();
            try(SSLSocket sock=(SSLSocket)factory.createSocket(raw,HOST,443,true)){
                SSLParameters tls=sock.getSSLParameters();
                tls.setEndpointIdentificationAlgorithm("HTTPS");sock.setSSLParameters(tls);
                sock.startHandshake();
                OutputStream out=sock.getOutputStream();
                String path=up?"POST /__up":"GET /__down?bytes="+size+"&nonce="+UUID.randomUUID();
                String request=path+" HTTP/1.1\r\nHost: "+HOST+"\r\nAccept-Encoding: identity\r\nConnection: close\r\n"+
                    (up?"Content-Type: application/octet-stream\r\nContent-Length: "+size+"\r\n":"")+"\r\n";
                out.write(request.getBytes("US-ASCII"));
                byte[] buf=new byte[65536];
                if(up)for(int left=size;left>0;left-=buf.length){
                    test.active();out.write(buf,0,Math.min(left,buf.length));
                }
                out.flush();
                InputStream in=new BufferedInputStream(sock.getInputStream(),65536);
                StringBuilder h=new StringBuilder();
                while(h.length()<16384){
                    int b=in.read();if(b<0)throw new EOFException();
                    h.append((char)b);
                    if(b==10&&h.length()>=4&&h.substring(h.length()-4).equals("\r\n\r\n"))break;
                }
                String headers=h.toString().toLowerCase(Locale.US);
                if(!headers.startsWith("http/1.1 200 ")||!headers.endsWith("\r\n\r\n")||
                    !headers.contains("\r\ncontent-type: "+(up?"text/plain":"application/octet-stream")))throw new IOException();
                if(!up){
                    if(!headers.contains("\r\ncontent-length: "+size+"\r\n"))throw new IOException();
                    for(int remaining=size;remaining>0;){
                        test.active();
                        int n=in.read(buf,0,Math.min(buf.length,remaining));
                        if(n<0)throw new EOFException();
                        remaining-=n;
                    }
                }
                return size;
            }
        }
    }
    Reading monitor(String ip,AtomicBoolean done)throws Exception{
        Reading row=new Reading();
        while(!done.get()){
            Adaptive.Sample s=test.ping(ip,1);
            if(done.get())break;
            row.sent++;
            if(s.loss==0)row.replies.add(s.latency);
            Thread.sleep(210);
        }
        return row;
    }
    void measure(String wan)throws Exception{
        if(qualityOnly){idle(wan);return;}
        Report report=new Report();
        test.route();
        InetAddress addr=null;
        for(InetAddress ip:test.wifi.getAllByName(HOST))
            if(ip instanceof Inet4Address&&!ip.isSiteLocalAddress()&&!ip.isLoopbackAddress()&&!ip.isLinkLocalAddress()){addr=ip;break;}
        if(addr==null)throw new IOException();
        final InetAddress endpoint=addr;
        for(int i=0;i<3;i++){
            test.route();test.progress(wan+" · "+PHASE[i]);
            if(i>0){
                long start=System.nanoTime();
                int bytes=transfer(endpoint,i==2,i==2?3000000:7500000);
                report.single[i]=bytes*8000.0/(System.nanoTime()-start);
                test.route();
            }
            ExecutorService workers=Executors.newFixedThreadPool(7);
            AtomicBoolean done=new AtomicBoolean();
            List<Future<Reading>> monitors=new ArrayList<>();
            try{
                for(String host:new String[]{"1.1.1.1","8.8.8.8",test.r.host})
                    monitors.add(workers.submit(()->monitor(host,done)));
                if(i==0){
                    for(int j=0;j<40;j++){test.active();Thread.sleep(250);}
                }else{
                    boolean up=i==2;
                    long start=System.nanoTime();
                    List<Future<Integer>> jobs=new ArrayList<>();
                    for(int k=0;k<4;k++)jobs.add(workers.submit(()->{
                        int count=0;
                        for(int j=0;j<12&&System.nanoTime()-start<6000000000L;j++)
                            count+=transfer(endpoint,up,up?3000000:7500000);
                        return count;
                    }));
                    int bytes=0;
                    for(Future<Integer> job:jobs)bytes+=job.get(25,TimeUnit.SECONDS);
                    report.mbps[i]=bytes*8000.0/(System.nanoTime()-start);
                }
                done.set(true);
                for(int j=0;j<3;j++)report.rows[i][j]=monitors.get(j).get(5,TimeUnit.SECONDS);
            }finally{
                done.set(true);workers.shutdownNow();workers.awaitTermination(10,TimeUnit.SECONDS);
            }
            test.route();
        }
        reports.put(wan,report);
        times.put(wan,android.os.SystemClock.elapsedRealtime());
    }
    String active() {
        try{
            test.route();
            String wan=current();
            String source=null;
            if(qualityOnly){
                Adaptive.check(test.ping("127.0.0.1",1).loss==0,"Ping unavailable on this phone.");
                Adaptive.check(!test.rules().containsKey(test.mac),"Check existing phone routing policies.");
                source=test.exit();
            }
            measure(wan);
            if(qualityOnly)Adaptive.check(source.equals(test.exit())&&!test.rules().containsKey(test.mac),"Phone route changed.");
            Adaptive.check(wan.equals(current()),"WAN changed. Retest.");
            verified=true;
            return wan+" · Active path, no changes";
        }catch(Adaptive.Stop e){return e.getMessage();}
        catch(Exception e){return "Assessment interrupted. Check Wi-Fi and retry.";}
    }
    String current()throws Exception{
        JSONObject m=WanSettings.state(test.r);
        if(m.getInt("enable")==0)return "WAN1";
        JSONObject p=m.getJSONObject("policy");
        int mode=p.getInt("mode");
        Adaptive.check(mode==1||mode==2,"Select the dual comparison during load balancing.");
        String name=p.getString("currwan");
        Adaptive.check(name.equals("wan")||name.equals("wan_2"),"Active WAN unknown.");
        return name.equals("wan")?"WAN1":"WAN2";
    }
    static String fmt(double n){return Double.isNaN(n)?"—":String.format(Locale.US,"%.1f",n);}
    void show(MainActivity a,LinearLayout area){
        double peak=1;
        for(Report r:reports.values())peak=Math.max(peak,Math.max(r.mbps[1],r.mbps[2]));
        for(String name:reports.keySet()){
            Report r=reports.get(name);
            a.text(area,name,17,a.ink,true);
            for(int i=1;i<=2;i++){
                a.field(area,PHASE[i],fmt(r.mbps[i])+" Mbps");
                a.text(area,"Single request "+fmt(r.single[i])+" Mbps",12,a.muted,false);
                ProgressBar bar=new ProgressBar(a,null,android.R.attr.progressBarStyleHorizontal);
                bar.setProgress((int)Math.round(100*r.mbps[i]/peak));area.addView(bar);
            }
            double maxDelay=1;
            for(Reading[] row:r.rows)if(row[0].replies.size()>0)maxDelay=Math.max(maxDelay,row[0].median());
            a.text(area,"Cloudflare median latency by phase",13,a.muted,false);
            for(int i=0;i<3;i++){
                if(!r.rows[i][0].replies.isEmpty()){
                    a.field(area, PHASE[i],fmt(r.rows[i][0].median())+" ms");
                    ProgressBar bar=new ProgressBar(a,null,android.R.attr.progressBarStyleHorizontal);
                    bar.setProgress((int)Math.round(100*r.rows[i][0].median()/maxDelay));area.addView(bar);
                }
            }
            for(int i=0;i<3;i++){
                a.text(area,PHASE[i]+" · Median / jitter / loss",14,a.accent,true);
                for(int j=0;j<3;j++){
                    Reading x=r.rows[i][j];
                    a.text(area,new String[]{"Cloudflare","Google","Router"}[j]+"   "+fmt(x.median())+" ms / "+fmt(x.jitter())+" ms / "+fmt(x.loss())+"% ("+x.replies.size()+"/"+x.sent+")",13,a.ink,false);
                }
                if(i>0)a.text(area,"Added delay · Cloudflare "+fmt(r.delay(i,0))+" ms · Google "+fmt(r.delay(i,1))+" ms",13,a.muted,false);
            }
            a.text(area,r.advice(),14,a.ink,true);
        }
    }
    static void render(MainActivity a){
        if(!a.data.editable)return;
        LinearLayout c=a.card("WAN performance assessment");
        a.text(c,a.data.wan2.isEmpty()?"WAN1":"WAN1 / WAN2",14,a.accent,true);
        boolean both=a.data.policy.equals("Load balancing");
        TextView out=a.text(c,both?"Compare both links through this phone.":"Assess the active link. Phone-only dual comparison requires load balancing.",14,a.muted,false);
        LinearLayout area=a.box(c,false);
        a.button(c,both?"Compare WAN1 and WAN2":"Assess active WAN",true,()->a.confirm("Run assessment?",
            (both?"Temporarily routes this phone through each WAN and checks exits with ipify. Force-closing can leave a rule behind. ":"No router settings change. ")+
            "Uses up to 515 MB per link with Cloudflare and pings Google, Cloudflare and the router. Wi-Fi affects results. Keep the app open.",()->{
                area.removeAllViews();a.cancel.set(false);out.setKeepScreenOn(true);
                Adaptive task=new Adaptive(a,out);
                Performance p=new Performance(task);task.performance=p;
                a.run("Testing WAN…",()->both?task.session(false):p.active(),summary->{
                    out.setKeepScreenOn(false);out.setText(summary);
                    if(p.verified){
                        p.show(a,area);
                        if(both)a.monitor.accept(p);
                    }
                });
            }));
        a.button(c,"Stop assessment",false,()->{}).setOnClickListener(v->{if(out.getKeepScreenOn())a.cancel.set(true);});
    }
}
