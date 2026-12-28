package com.rafaeltechhub.myxiaomirouter;

import android.app.AlertDialog;
import android.widget.EditText;
import android.widget.LinearLayout;
import android.widget.TextView;
import org.json.JSONArray;
import org.json.JSONObject;
import java.nio.charset.StandardCharsets;
import java.util.*;
import java.util.concurrent.Callable;

/** Direct LAN editors for the RN02. Read the selected section only. */
final class Advanced {
    static final String NET="xqnetwork/", DHCP=NET+"lan_dhcp", WIFI=NET+"wifi_detail_all";
    static final String PORTS="misystem/get_ps_map", SERVICE="misystem/get_ps_service?service=";
    private final MainActivity a;
    private final RouterClient r;
    private final Snapshot profile;
    private final LinearLayout pane;
    interface Reader { void show(JSONObject value); }
    interface Builder { void build() throws Exception; }

    static void render(MainActivity a){
        if(a.data.editable||!a.data.forms.isEmpty())new Advanced(a);
    }

    private Advanced(MainActivity activity){
        a=activity;r=a.router;profile=a.data;
        LinearLayout c=a.card("Advanced settings");
        pane=a.box(c,false);
        if(!profile.editable){
            for(NetworkForm form:profile.forms)a.button(c,form.title,false,()->read(form.read,x->{
                if(!form.supports(x)){note("Settings changed. Refresh first.");return;}
                if(form==NetworkForm.DHCP)dhcp(x);
                else if(form==NetworkForm.WIFI)wifi(x);
                else wanDns(x);
            }));
            return;
        }
        a.button(c,"DHCP server",false,()->read(DHCP,this::dhcp));
        a.button(c,"Wireless networks",false,()->read(WIFI,this::wifi));
        a.button(c,"Ethernet ports",false,()->read(PORTS,this::ports));
        a.button(c,"Wi-Fi features and UPnP",false,this::switches);
    }

    private void wanDns(JSONObject x){
        final String[] old;
        try{old=NetworkForm.dns(x);}catch(Exception bad){note("Unsupported WAN DNS.");return;}
        note("Primary DHCP uplink. Leave both fields blank to use ISP DNS.");
        EditText first=edit("Primary DNS",old[0],false),second=edit("Secondary DNS",old[1],false);
        review("Review WAN DNS",()->{
            String one=val(first).trim(),two=val(second).trim();
            check(!one.isEmpty()||two.isEmpty(),"Enter primary DNS first.");
            if(!one.isEmpty())address(one);
            if(!two.isEmpty())address(two);
            Map<String,String> p=new LinkedHashMap<>();
            p.put("wanType","dhcp");p.put("dns1",one);p.put("dns2",two);
            p.put("autoset",one.isEmpty()?"1":"0");
            save(one.isEmpty()?"Use ISP DNS":"Use DNS "+one+" "+two,NetworkForm.WAN.write,p,false,
                ()->Arrays.equals(old,NetworkForm.dns(r.get(NetworkForm.WAN.read))),
                ()->Arrays.equals(new String[]{one,two},NetworkForm.dns(r.get(NetworkForm.WAN.read))));
        });
    }

    private static final String[][] SWITCHES={
        {"Target wake time",NET+"get_twt","status",NET+"set_twt","on"},
        {"Automatic channel adjustment",NET+"get_ch_adj_enable","ch_adj_en",NET+"set_ch_adj_enable","ch_adj_en"},
        {"Multi-link operation",NET+"get_hostap_mlo","mlo_enable",NET+"set_hostap_mlo","mlo_enable"},
        {"Xiaomi IoT relay",NET+"get_miotrelay_switch","enabled",NET+"miotrelay_switch","on"},
        {"UPnP port mapping","xqsystem/upnp","status","xqsystem/upnp_switch","switch"}
    };
    private void switches(){
        a.run("Checking available features…",()->{
            List<JSONObject> states=new ArrayList<>();
            for(String[] item:SWITCHES)states.add(r.optional(item[1]));
            return states;
        },states->{
            pane.removeAllViews();
            for(int i=0;i<SWITCHES.length;i++){
                String[] item=SWITCHES[i];
                JSONObject state=states.get(i);
                String current=state.optString(item[2]);
                if(!current.matches("[01]")){a.field(pane,item[0],"Unavailable");continue;}
                boolean enable=current.equals("0"),upnp=item[4].equals("switch");
                String next=enable?"1":"0",action=(enable?"Enable ":"Disable ")+item[0];
                a.field(pane,item[0],enable?"Off":"On");
                if(upnp){
                    JSONArray rows=state.optJSONArray("list");
                    if(rows!=null)for(int j=0;j<rows.length();j++){
                        JSONObject row=rows.optJSONObject(j);
                        if(row!=null)a.field(pane,row.optString("name")+" "+row.optString("protocol")+" "+row.optString("rport"),
                            row.optString("ip")+":"+row.optString("cport"));
                    }
                }
                a.button(pane,action,false,()->save(action+(enable&&upnp?
                    ". Devices can automatically open incoming ports.":"."),
                    item[3],Collections.singletonMap(item[4],next),upnp,
                    ()->current.equals(r.get(item[1]).optString(item[2])),
                    ()->next.equals(r.get(item[1]).optString(item[2]))));
            }
        });
    }

    private void read(String path,Reader reader){
        a.run("Reading current configuration…",()->r.get(path),x->{
            pane.removeAllViews();
            try{reader.show(x);}
            catch(RuntimeException e){
                pane.removeAllViews();note("Unsupported configuration. Refresh and try again.");
            }
        });
    }
    private void note(String s){a.text(pane,s,13,a.muted,false);}
    private EditText edit(String name,String value,boolean secret){
        note(name);return a.input(pane,name,value,secret);
    }
    private static String val(EditText e){return e.getText().toString();}
    static void check(boolean ok,String reason){if(!ok)throw new IllegalArgumentException(reason);}
    private void review(String title,Builder build){
        a.button(pane,title,true,()->{
            try{build.build();}
            catch(IllegalArgumentException e){a.notice.setText(e.getMessage());}
            catch(Exception e){a.notice.setText("Configuration incomplete. Refresh first.");}
        });
    }
    private void save(String detail,String path,Map<String,String> fields,boolean get,
                      Callable<Boolean> unchanged,Callable<Boolean> verified){
        a.confirm("Review changes",detail+"\n\nApply to "+r.host+"? Connections may be interrupted.",()->
            a.run("Saving and checking router settings…",()->{
                if(!unchanged.call())return "Configuration changed. Refresh before saving.";
                if(profile.editable)r.change(path,fields,get);
                else r.saveForm(profile,path,fields,get);
                for(int i=1;i<=3;i++){
                    Thread.sleep(600L*i);
                    if(verified.call())return "";
                }
                return "Save unconfirmed. Refresh and inspect settings before retrying.";
            },error->{
                if(!error.isEmpty()){a.notice.setText(error);return;}
                pane.removeAllViews();
                a.load(a.router,null,null);
                android.widget.Toast.makeText(a,"Verified on router",android.widget.Toast.LENGTH_LONG).show();
            }));
    }
    static int number(String s,int min,int max){
        check(s.matches("0|[1-9][0-9]{0,5}"),"Enter a whole number from "+min+" to "+max+".");
        int n=Integer.parseInt(s);
        check(n>=min&&n<=max,"Enter a value from "+min+" to "+max+".");return n;
    }
    static long address(String ip){
        String[] parts=ip.split("\\.",-1);
        check(parts.length==4,"Enter a complete IPv4 address.");
        long out=0;
        for(String part:parts)out=out*256+number(part,0,255);
        check(out>>>24>0&&out>>>24<224&&out>>>24!=127,"Use a unicast IPv4 address.");
        return out;
    }
    static Map<String,String> pool(String router,boolean wide,String[] v){
        long ip=address(router),size=wide?65536:256,base=ip-ip%size;
        long first=wide?address(v[0]):base+number(v[0],1,254);
        long last=wide?address(v[1]):base+number(v[1],1,254);
        check(first>base&&last<base+size-1&&first<=last&&last-first<=1024,
              "Use an ordered range on this LAN of up to 1025 hosts.");
        check(ip<first||ip>last,"Exclude the router address from the pool.");
        check(!v[3].isEmpty()||v[4].isEmpty(),"Enter primary DNS first.");
        for(int i=3;i<=5;i++)if(!v[i].isEmpty()){
            long addr=address(v[i]);
            if(i==5)check(addr>base&&addr<base+size-1,"Gateway must be on this LAN.");
        }
        Map<String,String> p=new LinkedHashMap<>();
        p.put("ignore","0");p.put(wide?"startip":"start",v[0]);p.put(wide?"endip":"end",v[1]);
        p.put("limit",Long.toString(last-first+1));p.put("leasetime",number(v[2],2,2880)+"m");
        p.put("dns1",v[3]);p.put("dns2",v[4]);p.put("router",v[5]);return p;
    }
    static String[] dhcpFields(JSONObject x,boolean wide){
        String unit=x.optString("leasetimeUnit");
        check(unit.equals("h")||unit.equals("m"),"Unsupported lease duration.");
        return new String[]{x.optString(wide?"startip":"start"),
            wide?x.optString("endip"):String.valueOf(x.optInt("start")+x.optInt("limit")-1),
            String.valueOf(x.optInt("leasetimeNum")*(unit.equals("h")?60:1)),
            x.optString("dns1"),x.optString("dns2"),x.optString("router")};
    }
    static boolean same(JSONObject x,JSONObject y,String keys){
        if(x==null||y==null)return false;
        for(String k:keys.split(" "))if(!x.optString(k).equals(y.optString(k)))return false;
        return true;
    }
    private void dhcp(JSONObject d){
        JSONObject x=d.optJSONObject("info"),lan=x.optJSONArray("lanIp").optJSONObject(0);
        String ip=lan.optString("ip"),mask=lan.optString("mask");
        boolean wide=mask.equals("255.255.0.0"),enabled=x.optInt("ignore",-1)==0;
        a.field(pane,"Router",ip);a.field(pane,"Subnet mask",mask);
        a.field(pane,"DHCP",enabled?"Enabled":"Disabled");
        Callable<Boolean> unchanged=()->same(x,r.get(DHCP).optJSONObject("info"),
            "lanIp ignore start end limit startip endip leasetimeNum leasetimeUnit dns1 dns2 router");
        if(enabled&&profile.editable)a.button(pane,"Disable DHCP",false,()->save(
            "Stop issuing LAN addresses. Devices may lose access without another DHCP server.",
            NET+"set_lan_dhcp",Collections.singletonMap("ignore","1"),true,unchanged,
            ()->r.get(DHCP).getJSONObject("info").optInt("ignore",-1)==1));
        if(!wide&&!mask.equals("255.255.255.0")){note("Pool editing requires a /16 or /24 LAN.");return;}
        String[] names={wide?"First IP":"First host number",wide?"Last IP":"Last host number",
                        "Lease in minutes","Primary DNS","Secondary DNS","Gateway override"};
        String[] values=dhcpFields(x,wide);
        EditText[] fields=new EditText[6];
        for(int i=0;i<6;i++)fields[i]=edit(names[i],values[i],false);
        review(enabled?"Review DHCP changes":"Enable DHCP",()->{
            String[] v=new String[6];
            for(int i=0;i<6;i++)v[i]=val(fields[i]).trim();
            Map<String,String> p=pool(ip,wide,v);
            StringBuilder detail=new StringBuilder("Enable DHCP");
            for(int i=0;i<6;i++)detail.append("\n").append(names[i]).append("  ").append(v[i].isEmpty()?"Automatic":v[i]);
            save(detail.toString(),NET+"set_lan_dhcp",p,true,unchanged,()->{
                JSONObject after=r.get(DHCP).getJSONObject("info");
                return after.optInt("ignore",-1)==0&&Arrays.equals(v,dhcpFields(after,wide));
            });
        });
    }

    private TextView choose(String title,String value,String... labels){
        check(Arrays.asList(labels).contains(value),"Unknown choice.");
        note(title);
        TextView t=a.button(pane,value,false,()->{});
        t.setOnClickListener(v->{
            if(!a.busy)new AlertDialog.Builder(a).setTitle(title).setItems(labels,(dialog,i)->t.setText(labels[i])).show();
        });return t;
    }
    static final String[] SECURITY={"psk2","ccmp","psk2+ccmp"},POWER={"max","mid","min"};
    static final String[] SEC_LABEL={"WPA2","WPA3","WPA2 + WPA3"},PWR_LABEL={"High","Standard","Low"};
    static String decode(String s){
        return s.replace("&lt;","<").replace("&gt;",">").replace("&quot;","\"").replace("&#39;","'").replace("&amp;","&");
    }
    static void band(Map<String,String> p,JSONObject x,int i,String name,String pw,String sec,String power,boolean hidden){
        check(!name.isEmpty()&&name.equals(name.trim())&&!name.matches("(?s).*\\p{Cntrl}.*")&&
            name.getBytes(StandardCharsets.UTF_8).length<=Math.min(32,x.optInt("ssid_len_limit",32)),"Use a network name up to 32 bytes.");
        check(!pw.matches("[*]+")&&pw.matches("[ -~]{8,63}"),"Enter an 8–63 character printable ASCII Wi-Fi password.");
        check(Arrays.asList(SECURITY).contains(sec)&&Arrays.asList(POWER).contains(power),"Unsupported security or power.");
        String channel=x.optString("channel");
        p.put("channel"+i,"auto".equals(channel)?"0":String.valueOf(number(channel,0,196)));
        p.put("bandwidth"+i,x.optString("bandwidth"));check(!p.get("bandwidth"+i).isEmpty(),"Missing radio bandwidth.");
        p.put("on"+i,String.valueOf(number(x.optString("status"),0,1)));
        p.put("ssid"+i,name);p.put("pwd"+i,pw);p.put("encryption"+i,sec);
        p.put("hidden"+i,hidden?"1":"0");p.put("txpwr"+i,power);
    }
    static boolean wifiMatches(JSONObject d,Map<String,String> p){
        JSONArray radios=d.optJSONArray("info");
        if(radios==null||radios.length()!=2||!d.optString("bsd").equals(p.get("bsd")))return false;
        for(int i=1;i<=2;i++){
            JSONObject x=radios.optJSONObject(i-1);
            if(x==null||!decode(x.optString("ssid")).equals(p.get("ssid"+i))||
               !x.optString("password").equals(p.get("pwd"+i)))return false;
            for(String key:new String[]{"hidden","txpwr","encryption"})
                if(!x.optString(key).equals(p.get(key+i)))return false;
        }return true;
    }
    private void wifi(JSONObject d){
        JSONArray bands=d.optJSONArray("info");boolean shared=d.optInt("bsd")==1;
        check(bands!=null&&bands.length()==2&&d.has("bsd"),"Two radios required.");
        note("Saved passwords are hidden. Enter a key if the router withheld it. Channels and bandwidth stay unchanged.");
        EditText[] names=new EditText[2],pw=new EditText[2];
        TextView[] sec=new TextView[2],power=new TextView[2],hidden=new TextView[2];
        for(int i=0;i<2;i++){
            JSONObject x=bands.optJSONObject(i);String saved=x.optString("password","");x.remove("password");
            a.field(pane,i==0?"2.4 GHz":"5 GHz","Channel "+x.optString("channel"));
            if(!shared||i==0){
                names[i]=edit(shared?"Unified Wi-Fi name":"Wi-Fi name",decode(x.optString("ssid")),false);
                EditText key=edit("Wi-Fi password",saved.matches("[*•●]+")?"":saved,true);
                pw[i]=key;
                sec[i]=choose("Security",SEC_LABEL[Arrays.asList(SECURITY).indexOf(x.optString("encryption"))],SEC_LABEL);
                hidden[i]=choose("Visibility",x.optInt("hidden")==1?"Hidden":"Visible","Visible","Hidden");
            }
            power[i]=choose("Transmit power",PWR_LABEL[Arrays.asList(POWER).indexOf(x.optString("txpwr"))],PWR_LABEL);
        }
        review("Review wireless changes",()->{
            Map<String,String> p=new LinkedHashMap<>();p.put("bsd",shared?"1":"0");
            for(int i=0;i<2;i++){
                int j=shared?0:i;
                band(p,bands.optJSONObject(i),i+1,val(names[j]),val(pw[j]),
                    SECURITY[Arrays.asList(SEC_LABEL).indexOf(sec[j].getText().toString())],
                    POWER[Arrays.asList(PWR_LABEL).indexOf(power[i].getText().toString())],
                    hidden[j].getText().toString().equals("Hidden"));
            }
            int channel=Integer.parseInt(p.get("channel2"));
            p.put("isDFS",p.get("on2").equals("1")&&((channel>=52&&channel<=64)||p.get("bandwidth2").equals("0"))?"1":"0");
            save("Replace Wi-Fi credentials for "+p.get("ssid1")+(shared?"":" and "+p.get("ssid2"))+". Reconnect using the new settings.",
                NET+"set_all_wifi",p,false,()->{
                    JSONObject now=r.get(WIFI);
                    if(!same(d,now,"bsd"))return false;
                    for(int i=0;i<2;i++)if(!same(bands.optJSONObject(i),now.getJSONArray("info").optJSONObject(i),
                        "ssid channel bandwidth status hidden txpwr encryption"))return false;
                    return true;
                },()->wifiMatches(r.get(WIFI),p));
        });
    }
    static String role(String key){
        switch(key){
            case "游戏网口":case "game":return "Gaming port";
            case "聚合口":case "lag":return "Link aggregation";
            case "iptv":return "IPTV";
            default:return key;
        }
    }
    static List<String> available(JSONObject map,String key,JSONObject state){
        List<String> ports=new ArrayList<>();
        JSONArray list=map.optJSONArray("ports");
        if(list==null)return ports;
        List<String> prior=Arrays.asList(state.optString("ports").trim().split("\\s+"));
        for(int i=0;i<list.length();i++){
            JSONObject p=list.optJSONObject(i);
            String n=p.optString("port"),service=p.optString("service");
            if(n.matches("[1-9][0-9]?")&&("LAN".equalsIgnoreCase(service)||
                (role(service).equalsIgnoreCase(role(key))&&prior.contains(n))))ports.add(n);
        }return ports;
    }
    private void ports(JSONObject map){
        JSONArray list=map.optJSONArray("ports");
        for(int i=0;i<list.length();i++){
            JSONObject x=list.optJSONObject(i);
            a.field(pane,"Port "+x.optString("port")+"  "+x.optString("speed"),role(x.optString("service")));
        }
        for(String key:new String[]{"game","lag","iptv"})
            a.button(pane,role(key),false,()->read(SERVICE+key,d->service(map,key,d.optJSONObject(key))));
    }
    private void service(JSONObject map,String key,JSONObject x){
        boolean enabled=x.optInt("enable")==1;
        String read=SERVICE+key;
        List<String> free=available(map,key,x);
        a.field(pane,role(key),enabled?"Port "+x.optString("ports"):"Disabled");
        int count=key.equals("lag")?2:1;
        List<TextView> picks=new ArrayList<>();
        String[] prior=x.optString("ports").trim().split("\\s+");
        if(free.size()>=count){
            for(int i=0;i<count;i++){
                String initial=enabled&&i<prior.length&&free.contains(prior[i])?prior[i]:free.get(i);
                picks.add(choose("Port "+(i+1),initial,free.toArray(new String[0])));
            }
        }else note("Not enough available LAN ports.");
        boolean iptv=key.equals("iptv");
        TextView profile=iptv?choose("Profile",x.optInt("profile")==1?"Bridge":"Custom","Custom","Bridge"):null;
        EditText vid=iptv?edit("VLAN ID for custom profile",x.optString("vid"),false):null;
        EditText priority=iptv?edit("Priority for custom profile",x.optString("priority"),false):null;
        for(boolean on:new boolean[]{true,false}){
            if(on?picks.isEmpty():!enabled)continue;
            review(on?"Review assignment":"Release ports",()->{
                Set<String> chosen=new LinkedHashSet<>();
                if(on)for(TextView t:picks)chosen.add(t.getText().toString());
                check(!on||chosen.size()==count,"Choose distinct ports.");
                Map<String,String> p=new LinkedHashMap<>();
                p.put("service",key);p.put("enable",on?"1":"0");p.put("ports",String.join(" ",chosen));
                if(iptv){
                    boolean bridge=profile.getText().toString().equals("Bridge");
                    p.put("profile",bridge?"1":"0");
                    p.put("vid",!on||bridge?"0":String.valueOf(number(val(vid),1,4094)));
                    p.put("priority",!on||bridge?"0":String.valueOf(number(val(priority),0,7)));
                    if(on&&!bridge)check(!Arrays.asList(x.optString("forbid_vid").split("\\D+")).contains(p.get("vid")),"Reserved VLAN ID.");
                }else if(x.has("mode"))p.put("mode",x.optString("mode"));
                save((on?"Assign "+role(key)+" to port "+p.get("ports"):"Disable "+role(key))+
                     ". Port connectivity may change.","misystem/set_ps_service",p,false,()->{
                    JSONObject now=r.get(read).getJSONObject(key);
                    return same(x,now,"ports enable mode vid profile priority forbid_vid")&&
                        (!on||available(r.get(PORTS),key,now).containsAll(chosen));
                },()->{
                    JSONObject after=r.get(read).getJSONObject(key);
                    if(!after.optString("enable").equals(p.get("enable")))return false;
                    if(!on)return true;
                    if(!chosen.equals(new HashSet<>(Arrays.asList(after.optString("ports").trim().split("\\s+")))))return false;
                    if(iptv){
                        if(!p.get("profile").equals(after.optString("profile")))return false;
                        if(p.get("profile").equals("0"))return p.get("vid").equals(after.optString("vid"))&&p.get("priority").equals(after.optString("priority"));
                    }
                    return true;
                });
            });
        }
    }
}
