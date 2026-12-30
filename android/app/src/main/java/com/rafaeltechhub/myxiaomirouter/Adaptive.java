package com.rafaeltechhub.myxiaomirouter;

import android.net.*;
import android.os.SystemClock;
import android.widget.*;
import java.util.*;
import java.util.concurrent.*;
import java.util.regex.*;
import java.net.*;
import java.io.*;
import javax.net.ssl.HttpsURLConnection;
import org.json.*;

/** Foreground RN02 phone-only routing tests. Never infer per-WAN loss from combined traffic. */
final class Adaptive {
    static final String RULES="xqnetwork/get_multiwan_dev_policies";
    static final String MULTI="misystem/get_ps_service?service=multiwan";
    static final String[] TARGETS={"8.8.8.8","1.1.1.1","9.9.9.9"};
    final MainActivity a;
    final RouterClient r;
    final TextView out;
    final String mac;
    final Controller controller=new Controller();
    Network wifi;
    String ports;
    int base1,base2;
    Map<String,String> original;
    boolean manual;
    int policy;
    List<String> resolvers;
    Performance performance;
    final List<List<String>> passed=Arrays.asList(new ArrayList<>(),new ArrayList<>());
    final String[] results=new String[2];
    long completed=-1;
    static class Stop extends Exception { Stop(String why){super(why);} }
    static void check(boolean valid,String why)throws Stop{if(!valid)throw new Stop(why);}
    Adaptive(MainActivity activity, TextView output){
        a=activity; r=a.router; out=output;
        mac=r.clientMac==null?"":r.clientMac.toUpperCase(Locale.US);
    }

    static final class Sample {
        final double loss, latency, jitter;
        Sample(double l,double ms,double j){loss=l; latency=ms; jitter=j;}
        boolean good(){return loss<=1 && latency<100 && jitter<15;}
        boolean worse(Sample other){
            return other.good() && (loss>=3 || jitter>=30 && jitter>2*other.jitter
                || latency>=100 && latency>2*other.latency);
        }
    }
    static int assess(Sample[][] both){
        int votes1=0,votes2=0;
        boolean healthy=true;
        if(both[0][3].loss>0 || both[1][3].loss>0)return -1;
        for(int i=0;i<3;i++){
            Sample x=both[0][i],y=both[1][i];
            if(x.loss>=100 || y.loss>=100)return -1;
            if(x.worse(y))votes1++;
            if(y.worse(x))votes2++;
            healthy &= x.good() && y.good();
        }
        return votes1>=2?1:votes2>=2?2:healthy?0:-1;
    }
    static class Controller {
        int last=-1,count,adjusted;
        long changed=-1;
        int decide(int result,long now){
            count=result==last?count+1:1; last=result;
            if(result<0 || result==adjusted || changed>=0 && now-changed<600000)return -1;
            return count>=(result==0?3:2)?result:-1;
        }
    }
    void active() throws Stop {
        check(a.visible && !a.cancel.get() && !Thread.currentThread().isInterrupted(),"Stopped.");
    }
    void route() throws Stop {
        active();
        ConnectivityManager cm=a.getSystemService(ConnectivityManager.class);
        Network n=cm.getActiveNetwork();
        NetworkCapabilities caps=n==null?null:cm.getNetworkCapabilities(n);
        LinkProperties lp=n==null?null:cm.getLinkProperties(n);
        check(caps!=null && caps.hasTransport(NetworkCapabilities.TRANSPORT_WIFI)
            && caps.hasCapability(NetworkCapabilities.NET_CAPABILITY_NOT_VPN)
            && lp!=null && lp.getHttpProxy()==null && (wifi==null || wifi.equals(n)),
            "Use the router's Wi-Fi without a VPN or proxy.");
        wifi=n;
        boolean identified=false;
        for(Snapshot.Device device:a.data.devices){
            if(!mac.equalsIgnoreCase(device.mac))continue;
            for(LinkAddress ip:lp.getLinkAddresses()){
                if(ip.getAddress() instanceof Inet4Address &&
                    Arrays.asList(device.ip.split(", ")).contains(ip.getAddress().getHostAddress()))
                    identified=true;
            }
        }
        check(identified,"Cannot match the phone to a connected client. Refresh the device list.");
        List<String> routes=new ArrayList<>(Arrays.asList(TARGETS));
        if(resolvers!=null)routes.addAll(resolvers);
        for(String target:routes){
            RouteInfo best=null;
            try{
                InetAddress ip=InetAddress.getByName(target);
                for(RouteInfo candidate:lp.getRoutes())
                    if(candidate.matches(ip) && (best==null || candidate.getDestination().getPrefixLength()>best.getDestination().getPrefixLength()))best=candidate;
            } catch(IOException e){throw new Stop("Cannot verify phone routes.");}
            check(best!=null && best.getGateway()!=null && r.host.equals(best.getGateway().getHostAddress()),"Phone gateway differs from this router.");
        }
    }
    String exit() throws Exception {
        route();
        HttpsURLConnection c=(HttpsURLConnection)wifi.openConnection(new URL("https://api.ipify.org/"),java.net.Proxy.NO_PROXY);
        c.setConnectTimeout(5000);c.setReadTimeout(5000);c.setInstanceFollowRedirects(false);
        c.setRequestProperty("Connection","close");c.setUseCaches(false);
        try{
            check(c.getResponseCode()==200,"Cannot verify public IPv4.");
            try(BufferedReader in=new BufferedReader(new InputStreamReader(c.getInputStream(),"US-ASCII"))){
                String s=in.readLine();
                check(s!=null && s.matches("[0-9]{1,3}(\\.[0-9]{1,3}){3}"),"Cannot verify public IPv4.");
                InetAddress ip=InetAddress.getByName(s);
                check(!ip.isLoopbackAddress() && !ip.isSiteLocalAddress() && !ip.isLinkLocalAddress()
                    && !ip.isMulticastAddress() && !ip.isAnyLocalAddress(),"Expected public IPv4.");
                return ip.getHostAddress();
            }
        } finally {c.disconnect();}
    }
    static Sample parse(List<Double> times,int count)throws Stop{
        int n=times.size();
        check(n<=count,"Unexpected ping output.");
        double jitter=0;
        for(int i=1;i<n;i++)jitter+=Math.abs(times.get(i)-times.get(i-1));
        Collections.sort(times);
        return new Sample(100.0*(count-n)/count,n==0?0:(times.get((n-1)/2)+times.get(n/2))/2,jitter/Math.max(1,n-1));
    }
    Sample ping(String host,int count)throws Exception{
        List<Double> times=new ArrayList<>();
        Pattern pattern=Pattern.compile("time([=<])\\s*([0-9.]+)\\s*ms",Pattern.CASE_INSENSITIVE);
        for(int off=0;off<count;off+=5){
            active();
            ProcessBuilder pb=new ProcessBuilder("/system/bin/ping","-n","-c",String.valueOf(Math.min(5,count-off)),"-W","1",host);
            pb.environment().put("LC_ALL","C");
            Process p=pb.redirectErrorStream(true).start();
            try {
                check(p.waitFor(12,TimeUnit.SECONDS) && p.exitValue()<=1,"Ping unavailable on this phone.");
                try(BufferedReader in=new BufferedReader(new InputStreamReader(p.getInputStream()))){
                    String line;
                    while((line=in.readLine())!=null){
                        Matcher m=pattern.matcher(line);
                        if(m.find())times.add(m.group(1).equals("<")?.5:Double.parseDouble(m.group(2)));
                    }
                }
            }finally{p.destroyForcibly();}
        }
        return parse(times,count);
    }
    int speed(int wan,int degraded){
        int baseline=wan==1?base1:base2;
        return wan==degraded?Math.max(1,baseline/2):baseline;
    }
    void configuration(boolean capture,int target)throws Exception{
        JSONObject state=r.get(MULTI).getJSONObject("multiwan"),p=state.getJSONObject("policy");
        if(capture)policy=p.getInt("mode");
        check(state.getInt("enable")==1 && p.getInt("mode")==policy && (policy==0 || (resolvers!=null || performance!=null&&performance.qualityOnly) && (policy==1 || policy==2)),"Check the dual WAN routing mode.");
        JSONArray map=state.getJSONArray("port_map");
        TreeMap<String,String> ids=new TreeMap<>();
        for(int i=0;i<map.length();i++){
            JSONObject x=map.getJSONObject(i);ids.put(x.getString("name"),x.getString("port"));
        }
        check(ids.containsKey("WAN1") && ids.containsKey("WAN2") && ids.size()==2 && !ids.get("WAN1").equals(ids.get("WAN2")),"Check dual WAN ports.");
        int x=p.optInt("bandwidth_wan1",0),y=p.optInt("bandwidth_wan2",0);
        check(policy!=0 || x>0 && y>0 && x<=10000 && y<=10000,"Check the WAN capacities.");
        if(capture){ports=ids.toString();base1=x;base2=y;}
        check(ids.toString().equals(ports) && x==speed(1,target) && y==speed(2,target),"WAN settings changed externally. Review Multi-WAN.");
    }
    Map<String,String> rules() throws Exception{
        JSONObject info=r.get(RULES).getJSONObject("info");
        Map<String,String> values=new HashMap<>();
        for(Iterator<String> it=info.keys();it.hasNext();){
            JSONArray array=info.optJSONArray(it.next());
            if(array==null)continue;
            for(int i=0;i<array.length();i++){
                JSONObject row=array.getJSONObject(i);
                String id=row.getString("mac").toUpperCase(Locale.US);
                check(values.put(id,row.getString("wan"))==null,"Duplicate routing policy.");
                if(id.equals(mac))manual=row.getInt("manual")==1;
            }
        }
        return values;
    }
    Map<String,String> expected(String wan){
        Map<String,String> result=new HashMap<>(original);
        if(wan!=null)result.put(mac,wan);
        return result;
    }
    void assign(String wan,boolean remove)throws Exception{
        Map<String,String> fields=new HashMap<>();
        fields.put("mac",mac);fields.put("opt",remove?"1":"0");fields.put("wan",wan);
        fields.put("manual",manual?"1":"0");
        if(manual)fields.put("oname","MyXiaomiRouter test");
        r.post("xqnetwork/set_multiwan_dev_policy",fields);
        check(rules().equals(expected(remove?null:wan)),"Routing policy unconfirmed.");
    }
    void cleanup(Set<String> allowed)throws Stop{
        Thread.interrupted();
        for(int delay:new int[]{0,1000,3000}){
            try{
                Thread.sleep(delay);
                String current=rules().get(mac);
                if(current==null)return;
                if(!allowed.contains(current))break;
                assign(current,true);return;
            }catch(Exception ignored){}
        }
        throw new Stop("Cleanup unconfirmed. Check Multi-WAN for a remaining phone rule on "+mac+".");
    }
    void progress(String s){a.main.post(()->out.setText(s));}
    Sample[][] compare() throws Exception{
        route();configuration(false,controller.adjusted);
        JSONArray diag=r.get("xqnetdetect/nettb2").getJSONArray("info");
        Set<String> online=new HashSet<>();
        for(int i=0;i<diag.length();i++){
            JSONObject x=diag.getJSONObject(i);
            if(x.optInt("disabled",1)==0 && x.optInt("error",-1)==0)online.add(x.getString("name"));
        }
        check(online.contains("wan") && online.contains("wan_2"),"Both links must pass router diagnostics.");
        Set<String> allowed=new HashSet<>();
        String previous=null,lastExit=null;
        Sample[][] samples=new Sample[2][4];
        try{
            for(int i=0;i<2;i++){
                String wan="WAN"+(i+1);
                progress("Checking "+wan+" - keep this screen open");
                configuration(false,controller.adjusted);
                check(rules().equals(expected(previous)),"Device policies changed.");
                route();allowed.add(wan);assign(wan,false);allowed.clear();allowed.add(wan);
                previous=wan;
                Thread.sleep(3000);
                String source=exit();
                if(source.equals(lastExit)){Thread.sleep(4000);source=exit();}
                check(!source.equals(lastExit),"Both WANs share an exit. Results discarded.");
                lastExit=source;
                if(performance!=null){
                    performance.measure(wan);
                }else if(resolvers!=null){
                    results[i]=DnsBenchmark.run(String.join(",",resolvers),2,passed.get(i));
                }else{
                ExecutorService pool=Executors.newFixedThreadPool(4);
                try{
                    List<Future<Sample>> work=new ArrayList<>();
                    for(String host:new String[]{TARGETS[0],TARGETS[1],TARGETS[2],r.host})
                        work.add(pool.submit(()->ping(host,30)));
                    for(int j=0;j<4;j++)samples[i][j]=work.get(j).get();
                }finally{pool.shutdownNow();}
                }
                check(source.equals(exit()) && rules().equals(expected(wan)),"WAN path changed during measurement.");
                configuration(false,controller.adjusted);
            }
        } finally{if(!allowed.isEmpty())cleanup(allowed);}
        check(rules().equals(original),"Device routing changed.");
        configuration(false,controller.adjusted);
        return samples;
    }
    void apply(int target)throws Exception{
        configuration(false,controller.adjusted);
        check(rules().equals(original),"Routing rules changed. Check Multi-WAN.");
        WanSettings.mode(r,0,speed(1,target),speed(2,target));
        configuration(false,target);
        controller.adjusted=target;controller.changed=SystemClock.elapsedRealtime();controller.count=0;
    }
    String session(boolean auto){
        String result="Stopped.";
        try{
            route();
            check(mac.matches("([0-9A-F]{2}:){5}[0-9A-F]{2}") && !mac.equals("00:00:00:00:00:00"),"Phone MAC unavailable.");
            configuration(true,0);
            original=rules();
            check(!original.containsKey(mac) && original.size()<1000,"Review existing phone rules before testing.");
            manual=true;
            JSONArray devices=r.get("xqnetwork/get_multiwan_dev_list").getJSONArray("info");
            for(int i=0;i<devices.length();i++)if(mac.equalsIgnoreCase(devices.getJSONObject(i).getString("mac")))manual=false;
            if(performance!=null){
                check(ping("127.0.0.1",1).loss==0,"Ping unavailable on this phone.");
                compare();
                performance.verified=true;
                return "Original device routing verified.";
            }
            if(resolvers!=null){
                compare();
                active();
                completed=SystemClock.elapsedRealtime();
                return "WAN1\n"+results[0]+"\n\nWAN2\n"+results[1];
            }
            check(ping("127.0.0.1",1).loss==0,"This phone cannot run ping.");
            for(;;){
                Sample[][] samples=compare();
                int verdict=assess(samples);
                result=String.format(Locale.US,"Loss - WAN1 %.1f%%  /  WAN2 %.1f%%\n",
                    loss(samples[0]),loss(samples[1]))+(verdict<0?"Mixed evidence. Hold weights.":verdict==0?"Both links healthy.":"Reduce WAN"+verdict+" to "+speed(verdict,verdict)+" Mbps.");
                if(!auto)return result;
                int target=controller.decide(verdict,SystemClock.elapsedRealtime());
                if(target>=0){route();apply(target);}
                progress(result+"\nActive weights "+speed(1,controller.adjusted)+" / "+speed(2,controller.adjusted)+" Mbps. Next check in 5 minutes.");
                for(int j=0;j<300;j++){Thread.sleep(1000);active();}
            }
        }catch(Stop err){result=err.getMessage();}
        catch(Exception err){result="Test interrupted. Check connectivity and Multi-WAN settings.";}
        if(controller.adjusted!=0){
            try{Thread.interrupted();apply(0);result+=" Original weights restored.";}
            catch(Exception e){result+=" Restore unconfirmed. Review WAN weights "+base1+" / "+base2+".";}
        }
        return result;
    }
    static double loss(Sample[] samples){return (samples[0].loss+samples[1].loss+samples[2].loss)/3;}
    static void dns(MainActivity a){
        if(!a.data.editable || a.data.wan2.isEmpty())return;
        LinearLayout box=a.card("Compare DNS on both WANs");
        EditText ips=a.input(box,"Public DNS addresses","8.8.8.8, 8.8.4.4, 1.1.1.1, 1.0.0.1, 9.9.9.9, 149.112.112.112",false);
        TextView out=a.text(box,"Only public resolvers answering all ten checks on a link qualify for that link.",14,a.muted,false);
        LinearLayout actions=a.box(box,false);
        a.button(box,"Test WAN1 and WAN2",true,()->{
            List<String> servers;
            try{
                servers=DnsBenchmark.candidates(ips.getText().toString());
                for(String server:servers){
                    String[] p=server.split("\\.");
                    if(!DnsBenchmark.global(Integer.parseInt(p[0]),Integer.parseInt(p[1]),Integer.parseInt(p[2])))throw new IllegalArgumentException();
                }
            }catch(IllegalArgumentException e){out.setText("Enter 1-10 public IPv4 addresses.");return;}
            a.confirm("Compare DNS on each WAN?","Temporarily routes this phone through each WAN. Sends public hostname queries to the listed resolvers and checks both public IPs with ipify. Keep this screen open until cleanup finishes. No DNS settings change during testing.",()->{
                actions.removeAllViews();
                a.cancel.set(false);
                Adaptive test=new Adaptive(a,out);
                test.resolvers=servers;
                out.setKeepScreenOn(true);
                a.run("Checking both WANs...",()->test.session(false),result->{
                    out.setKeepScreenOn(false);
                    out.setText(result);
                    if(test.completed<0)return;
                    for(int i=0;i<2;i++){
                        int wan=i+1;
                        List<String> verified=test.passed.get(i);
                        if(verified.size()>=2)a.button(actions,"Review WAN"+wan+" DNS",false,()->WanSettings.apply(a,wan,verified,test.completed));
                    }
                });
            });
        });
        a.button(box,"Stop DNS comparison",false,()->{}).setOnClickListener(v->{if(a.busy && out.getKeepScreenOn())a.cancel.set(true);});
    }
    static void render(MainActivity a){
        if(!a.data.editable || !"Load balancing".equals(a.data.policy))return;
        LinearLayout box=a.card("Adaptive balancing");
        TextView out=a.text(box,"Keep Wi-Fi and this screen active. Two weak rounds halve one weight. Three healthy rounds restore it. Changes are at least ten minutes apart.",14,a.muted,false);
        for(boolean auto:new boolean[]{false,true}){
            a.button(box,auto?"Start automatic balancing":"Compare and recommend",auto,()->a.confirm("Measure both uplinks?",
                "Temporarily routes this phone through each WAN. Sends pings to Google, Cloudflare and Quad9 and checks public IPv4 with ipify. Connections may drop. "+
                (auto?"Changes affect all devices. Stop to restore original weights. ":"No weight changes. ")+"Force-closing can leave a rule or weights behind.",
                ()->{
                    a.cancel.set(false);
                    Adaptive test=new Adaptive(a,out);
                    out.setKeepScreenOn(true);
                    a.run("Testing WAN quality...",()->test.session(auto),result->{out.setKeepScreenOn(false);out.setText(result);});
                }));
        }
        a.button(box,"Stop and restore",false,()->{}).setOnClickListener(v->{if(a.busy)a.cancel.set(true);});
    }
}
