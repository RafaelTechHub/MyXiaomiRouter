package com.rafaeltechhub.myxiaomirouter;

import android.os.SystemClock;
import android.widget.*;
import java.io.IOException;
import java.util.*;
import org.json.*;

/** Keep addresses, physical assignments and DNS independent from routing preferences. */
final class WanSettings {
    static final String MULTI="misystem/get_ps_service?service=multiwan";
    static final String[] MODES={"Load balancing","Prefer WAN1 · WAN2 backup","Prefer WAN2 · WAN1 backup"};
    static final String DEFAULTS="8.8.8.8, 8.8.4.4, 1.1.1.1, 1.0.0.1, 9.9.9.9, 149.112.112.112";
    static class Problem extends IOException { Problem(String msg){super(msg);} }
    static void check(boolean ok,String msg)throws Problem{if(!ok)throw new Problem(msg);}
    static JSONObject state(RouterClient r)throws Exception{return r.get(MULTI).getJSONObject("multiwan");}
    static JSONObject config(RouterClient r,int wan)throws Exception{
        return r.get("xqnetwork/wan_info"+(wan==2?"?wan_name=WAN2":"")).getJSONObject("info").getJSONObject("details");
    }
    static String signature(JSONObject d)throws Exception{
        String protocol=d.getString("wanType").toLowerCase(Locale.US);
        return protocol+":"+d.optString("peerdns")+":"+(d.optInt("peerdns",0)==1?"auto":d.optString("dns"));
    }
    static Map<String,String> ports(JSONObject current)throws Exception{
        JSONArray map=current.getJSONArray("port_map");
        Map<String,String> result=new TreeMap<>();
        for(int i=0;i<map.length();i++){
            JSONObject entry=map.getJSONObject(i);
            String port=entry.optString("port","");
            check(port.matches("[1-9][0-9]?"),"Invalid port.");
            result.put(entry.getString("name"),port);
        }
        check(result.containsKey("WAN1")&&result.containsKey("WAN2")&&!result.get("WAN1").equals(result.get("WAN2")),"Check WAN port assignments.");
        return result;
    }
    static String revision(JSONObject state)throws Exception{
        JSONObject policy=state.getJSONObject("policy");
        return state.getInt("enable")+":"+ports(state)+":"+policy.getInt("mode")+":"+policy.optInt("bandwidth_wan1")+":"+policy.optInt("bandwidth_wan2");
    }
    static Map<String,String> payload(int mode,int first,int second)throws Problem{
        check(mode>=0&&mode<=2,"Choose a routing mode.");
        if(mode==0)check(first>0&&second>0&&Math.max(first,second)<=10000&&Math.max(first,second)<=100*Math.min(first,second),"Check capacities. Use 1–10000 Mbps, at most 100:1.");
        Map<String,String> fields=new LinkedHashMap<>();
        fields.put("service","multiwan");fields.put("enable","1");fields.put("policy[mode]",String.valueOf(mode));
        fields.put("policy[bandwidth_wan1]",String.valueOf(first));
        fields.put("policy[bandwidth_wan2]",String.valueOf(second));
        return fields;
    }
    static void mode(RouterClient r,int mode,int first,int second)throws Exception{
        mode(r,mode,first,second,null);
    }
    static void mode(RouterClient r,int mode,int first,int second,String expected)throws Exception{
        JSONObject prior=state(r);
        check(prior.getInt("enable")==1,"Enable dual WAN before switching policies.");
        String old=revision(prior);
        check(expected==null||expected.equals(old),"The policy changed. Refresh before applying.");
        JSONObject original=prior.getJSONObject("policy");
        if(mode!=0){first=original.optInt("bandwidth_wan1");second=original.optInt("bandwidth_wan2");}
        Map<String,String> fields=payload(mode,first,second);
        if(original.getInt("mode")==mode&&original.optInt("bandwidth_wan1")==first&&original.optInt("bandwidth_wan2")==second)return;
        JSONArray diag=r.get("xqnetdetect/nettb2").getJSONArray("info");
        Set<String> online=new HashSet<>();
        for(int i=0;i<diag.length();i++){
            JSONObject row=diag.getJSONObject(i);
            if(row.optInt("disabled",1)==0&&row.optInt("error",-1)==0)online.add(row.getString("name"));
        }
        check((mode==2||online.contains("wan"))&&(mode==1||online.contains("wan_2")),"The requested uplink did not pass the router check.");
        JSONObject[] before={config(r,1),config(r,2)};
        for(JSONObject d:before)signature(d);
        check(old.equals(revision(state(r))),"The policy changed. Refresh before applying.");
        try{r.post("misystem/set_ps_service",fields);}catch(IOException lost){/* verify, never replay */}
        int stable=0;
        boolean[] repaired=new boolean[2];
        for(int i=0;i<8;i++){
            Thread.sleep(i<2?1800:3000);
            JSONObject now;
            try{now=state(r);}catch(IOException unavailable){stable=0;continue;}
            JSONObject policy=now.getJSONObject("policy");
            if(now.optInt("enable")!=1||policy.optInt("mode",-1)!=mode||
               (mode==0&&(policy.optInt("bandwidth_wan1")!=first||policy.optInt("bandwidth_wan2")!=second))){
                stable=0;continue;
            }
            check(ports(prior).equals(ports(now)),"WAN ports changed unexpectedly. Check the router.");
            boolean same=true;
            for(int j=0;j<2;j++){
                JSONObject current=config(r,j+1);
                if(signature(before[j]).equals(signature(current)))continue;
                same=false;
                if(i<2)break;
                JSONArray dns=before[j].optJSONArray("dns");
                check(!repaired[j]&&"dhcp".equalsIgnoreCase(before[j].getString("wanType"))&&
                    "dhcp".equalsIgnoreCase(current.optString("wanType"))&&before[j].optInt("peerdns",-1)==0
                    &&dns!=null&&dns.length()==2,"WAN"+(j+1)+" configuration changed. Review DHCP and DNS before continuing.");
                check(revision(now).equals(revision(state(r))),"Policy changed. Review WAN settings.");
                repaired[j]=true;
                writeDns(r,j+1,Arrays.asList(dns.getString(0),dns.getString(1)));
                break;
            }
            stable=same?stable+1:0;
            if(stable>=2)return;
        }
        throw new Problem("Could not verify the policy and both WANs. Reconnect and refresh.");
    }
    static void writeDns(RouterClient r,int wan,List<String> pair)throws Exception{
        check((wan==1||wan==2)&&pair.size()==2&&DnsBenchmark.candidates(String.join(",",pair)).equals(pair),"Choose two distinct IPv4 resolvers.");
        check("dhcp".equalsIgnoreCase(config(r,wan).getString("wanType")),"DNS changes here require DHCP.");
        Map<String,String> fields=new LinkedHashMap<>();
        fields.put("wanType","dhcp");fields.put("autoset","0");fields.put("dns1",pair.get(0));fields.put("dns2",pair.get(1));
        if(wan==2){fields.put("wan_name","WAN2");fields.put("wanMode","2.5G");}
        try{r.post("xqnetwork/set_wan",fields);}catch(IOException lost){/* verify once */}
        for(int i=0;i<4;i++){
            Thread.sleep(1400);
            try{
                JSONObject now=config(r,wan);
                JSONArray dns=now.optJSONArray("dns");
                if("dhcp".equalsIgnoreCase(now.optString("wanType"))&&now.optInt("peerdns",-1)==0&&dns!=null&&dns.length()==2&&
                    pair.get(0).equals(dns.optString(0))&&pair.get(1).equals(dns.optString(1)))return;
            }catch(IOException ignored){}
        }
        throw new Problem("DNS save unconfirmed. Check WAN"+wan+" before retrying.");
    }
    static void apply(MainActivity a,int wan,List<String> passed,long stamp){
        if(passed.size()<2)return;
        List<String> pair=new ArrayList<>(passed.subList(0,2));
        RouterClient r=a.router;
        a.confirm("Change WAN"+wan+" DNS?","Recheck "+String.join(" and ",pair)+" over the current phone route, then apply to WAN"+wan+" only. Requires DHCP. Internet may briefly disconnect.",()->
            a.run("Verifying DNS…",()->{
                long age=SystemClock.elapsedRealtime()-stamp;
                check(age>=0&&age<300000,"Benchmark expired. Test again.");
                String prior=signature(config(r,wan));
                List<String> verified=new ArrayList<>();
                DnsBenchmark.run(String.join(",",pair),1,verified);
                check(verified.containsAll(pair),"Final resolver test failed. No DNS changes sent.");
                check((wan==1||state(r).getInt("enable")==1)&&prior.equals(signature(config(r,wan))),"WAN settings changed. Refresh and test again.");
                writeDns(r,wan,pair);
                return true;
            },done->a.load(r,null,null)));
    }
    static void render(MainActivity a){
        RouterClient r=a.router;
        LinearLayout c=a.card("DNS benchmark");
        a.text(c,a.data.wan2.isEmpty()?"WAN1":"WAN1 / WAN2",14,a.accent,true);
        a.text(c,"Test from this phone’s current route. Only public resolvers passing every query qualify for saving.",13,a.muted,false);
        EditText servers=a.input(c,"IPv4 servers",DEFAULTS,false);
        LinearLayout output=a.box(c,false);
        a.button(c,"Test DNS servers",true,()->{
            String input=servers.getText().toString();
            a.confirm("Run DNS benchmark?","Send ten lookups for public websites to each listed resolver? DNS settings stay unchanged.",()->{
                List<String> passed=new ArrayList<>();
                output.removeAllViews();
                a.run("Testing DNS…",()->DnsBenchmark.run(input,2,passed),reply->{
                    long stamp=SystemClock.elapsedRealtime();
                    a.text(output,reply,14,a.ink,false);
                    if(passed.size()>=2&&a.data.editable){
                        for(int i=1;i<=(a.data.wan2.isEmpty()?1:2);i++){
                            final int target=i;
                            a.button(output,"Review fastest reliable pair for WAN"+target,false,()->apply(a,target,passed,stamp));
                        }
                    }
                });
            });
        });
        if(!a.data.editable||a.data.wan2.isEmpty())return;
        LinearLayout multi=a.card("Multi-WAN");
        a.text(multi,a.data.policy,14,a.accent,true);
        LinearLayout fields=a.box(multi,false);
        a.button(multi,"Review routing preferences",false,()->a.run("Reading dual WAN…",()->state(r),s->{
            fields.removeAllViews();
            try{
                String expected=revision(s);
                JSONObject p=s.getJSONObject("policy");
                a.text(fields,"WAN1 and WAN2 capacities in Mbps. Failover keeps these values inactive.",13,a.muted,false);
                EditText x=a.input(fields,"WAN1 Mbps",p.optString("bandwidth_wan1"),false);
                EditText y=a.input(fields,"WAN2 Mbps",p.optString("bandwidth_wan2"),false);
                for(int i=0;i<3;i++){
                    final int target=i;
                    a.button(fields,MODES[i],false,()->{
                        String f=x.getText().toString(),g=y.getText().toString();
                        if(target==0&&(!f.matches("[0-9]{1,5}")||!g.matches("[0-9]{1,5}"))){a.notice.setText("Enter both capacities.");return;}
                        a.confirm("Update routing?",MODES[target]+(target==0?" · "+f+" / "+g+" Mbps":"")+". This affects all devices. Verify both WAN configurations after reload.",()->
                            a.run("Checking uplinks and applying policy…",()->{
                                mode(r,target,target==0?Integer.parseInt(f):0,target==0?Integer.parseInt(g):0,expected);
                                return true;
                            },done->a.load(r,null,null)));
                    });
                }
            }catch(Exception bad){a.notice.setText("Incomplete WAN settings. Refresh to try again.");}
        }));
    }
}
