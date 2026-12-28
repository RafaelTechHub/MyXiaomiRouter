package com.rafaeltechhub.myxiaomirouter;

import android.widget.EditText;
import android.widget.LinearLayout;
import java.io.IOException;
import java.util.*;
import java.util.concurrent.Callable;
import org.json.*;
import static com.rafaeltechhub.myxiaomirouter.Advanced.check;

/** RN02 IPv4 and device preference editors. Never infer a protocol from field order. */
final class Uplinks {
    static final String[] TYPES={"dhcp","static","pppoe"};
    static final String[] LABELS={"DHCP","Static IPv4","PPPoE"};
    final MainActivity a;
    final RouterClient r;
    final LinearLayout pane;

    static void render(MainActivity a){if(a.data.editable||a.data.forms.contains(NetworkForm.WAN))new Uplinks(a);}
    private Uplinks(MainActivity activity){
        a=activity;r=a.router;
        if(!a.data.editable){
            pane=a.card("Primary WAN");
            read(1);
            return;
        }
        LinearLayout card=a.card("IPv4 and device routes");
        LinearLayout buttons=a.box(card,true);
        a.button(card,"Dual WAN setup",false,this::setup);
        pane=a.box(card,false);
        a.button(buttons,"Edit WAN1",false,()->read(1));
        if(!a.data.wan2.isEmpty()){
            a.button(buttons,"Edit WAN2",false,()->read(2));
            if(a.data.policy.equals("Load balancing"))a.button(card,"Device routing policies",false,this::routes);
        }
    }
    EditText field(LinearLayout box,String label,String val,boolean secret){
        a.text(box,label,13,a.muted,false);
        return a.input(box,label,val,secret);
    }
    static long ip(String value){
        long x=Advanced.address(value);
        check((x>>>16)!=0xa9fe,"Link-local addresses are not supported.");
        return x;
    }
    static long mask(String value){
        String[] octets=value.split("\\.",-1);
        check(octets.length==4,"Use a dotted subnet mask.");
        long m=0;
        for(String part:octets)m=m*256+Advanced.number(part,0,255);
        long inverse=m^0xffffffffL;
        check(m!=0&&inverse>=3&&(inverse&(inverse+1))==0,"Use a contiguous subnet mask up to /30.");
        return m;
    }
    static Map<String,String> payload(int wan,String type,Map<String,String> v,JSONObject lan){
        check((wan==1||wan==2)&&Arrays.asList(TYPES).contains(type),"Select an IPv4 mode.");
        Map<String,String> p=new LinkedHashMap<>();
        p.put("wanType",type);
        if(wan==2){p.put("wan_name","WAN2");p.put("wanMode","2.5G");}
        String d=v.get("dns1"),e=v.get("dns2");
        check(!d.isEmpty()||e.isEmpty(),"Enter primary DNS first.");
        if(!d.isEmpty())ip(d);
        if(!e.isEmpty()){ip(e);check(!e.equals(d),"Use distinct DNS servers.");}
        p.put("dns1",d);p.put("dns2",e);
        if(type.equals("dhcp"))p.put("autoset",d.isEmpty()?"1":"0");
        if(type.equals("static")){
            check(!d.isEmpty(),"Static IPv4 requires primary DNS.");
            long x=ip(v.get("staticIp")),g=ip(v.get("staticGateway")),m=mask(v.get("staticMask"));
            long base=x&m,last=base+(0xffffffffL^m);
            check(x>base&&x<last&&g>base&&g<last&&g!=x,"Choose distinct WAN and gateway hosts on one subnet.");
            long common=m&mask(lan.optString("mask"));
            check((x&common)!=(ip(lan.optString("ip"))&common),"WAN overlaps the LAN.");
            for(String key:new String[]{"staticIp","staticMask","staticGateway"})p.put(key,v.get(key));
        }
        if(type.equals("pppoe")){
            check(!v.get("pppoeName").trim().isEmpty()&&!v.get("pppoePwd").isEmpty(),"Enter both ISP credentials.");
            Advanced.number(v.get("mtu"),1280,1492);
            Advanced.number(v.get("special"),0,1);
            p.put("autoset","0");
            for(String key:new String[]{"pppoeName","pppoePwd","service","mtu","special"})p.put(key,v.get(key));
        }
        return p;
    }
    static boolean matches(JSONObject info,Map<String,String> p){
        JSONObject d=Snapshot.obj(info,"details");
        String type=p.get("wanType");
        if(!type.equalsIgnoreCase(d.optString("wanType")))return false;
        if(p.get("dns1").isEmpty()){
            if(d.optInt("peerdns",-1)!=1)return false;
        }else{
            JSONArray dns=d.optJSONArray("dns");
            if(dns==null||dns.length()!=(p.get("dns2").isEmpty()?1:2)||
                !p.get("dns1").equals(dns.optString(0))||!p.get("dns2").equals(dns.optString(1,"")))return false;
            if(type.equals("dhcp")&&d.optInt("peerdns",-1)!=0)return false;
        }
        if(type.equals("static"))return p.get("staticIp").equals(d.optString("ipaddr"))&&
            p.get("staticMask").equals(d.optString("netmask"))&&p.get("staticGateway").equals(d.optString("gateway"));
        if(type.equals("pppoe"))return info.optInt("status")==1&&p.get("pppoeName").equals(d.optString("username"))&&
            p.get("mtu").equals(info.optString("mtu"))&&p.get("special").equals(info.optString("special","0"))&&
            p.get("service").equals(d.optString("service",""));
        return true;
    }
    static List<String> fingerprint(JSONObject info){
        JSONObject d=Snapshot.obj(info,"details");
        List<String> keys=new ArrayList<>();
        for(String k:"wanType dns peerdns ipaddr netmask gateway username service".split(" "))keys.add(d.optString(k));
        keys.add(info.optString("mtu"));keys.add(info.optString("special"));
        return keys;
    }
    JSONObject info(int wan)throws Exception{
        if(wan==2)WanSettings.check(WanSettings.state(r).getInt("enable")==1,"WAN2 is disabled.");
        JSONObject i=r.get("xqnetwork/wan_info"+(wan==2?"?wan_name=WAN2":"")).getJSONObject("info");
        String type=i.getJSONObject("details").optString("wanType").toLowerCase(Locale.ROOT);
        WanSettings.check(Arrays.asList(TYPES).contains(type),"Saved WAN type unknown. Refresh or check Xiaomi settings.");
        return i;
    }
    JSONObject lan()throws Exception{
        return r.get(Advanced.DHCP).getJSONObject("info").getJSONArray("lanIp").getJSONObject(0);
    }
    void read(int wan){
        a.run("Reading WAN"+wan+"…",()->{
            JSONObject network;
            try{network=lan();}catch(Exception missing){
                if(a.data.editable)throw missing;
                network=new JSONObject();
            }
            return new JSONObject[]{info(wan),network};
        },data->{
            pane.removeAllViews();
            JSONObject info=data[0],d=info.optJSONObject("details");
            int current=Arrays.asList(TYPES).indexOf(d.optString("wanType").toLowerCase(Locale.ROOT));
            a.field(pane,"WAN"+wan+" saved type",LABELS[current]);
            LinearLayout choices=a.box(pane,true),form=a.box(pane,false);
            if(!a.data.editable&&!a.data.wanTypes.contains(TYPES[current])){
                a.notice.setText("WAN mode changed. Refresh first.");return;
            }
            for(String t:TYPES){
                if(!a.data.editable&&(!a.data.wanTypes.contains(t)||(t.equals("static")&&!data[1].has("mask"))))continue;
                int n=Arrays.asList(TYPES).indexOf(t);
                a.button(choices,LABELS[n],false,()->editor(form,wan,t,info,data[1]));
            }
            editor(form,wan,TYPES[current],info,data[1]);
        });
    }
    void editor(LinearLayout box,int wan,String t,JSONObject info,JSONObject lan){
        box.removeAllViews();
        JSONObject d=info.optJSONObject("details");
        String label=LABELS[Arrays.asList(TYPES).indexOf(t)];
        a.text(box,"WAN"+wan+" · "+label,15,a.accent,true);
        Map<String,EditText> fields=new LinkedHashMap<>();
        if(t.equals("static")){
            fields.put("staticIp",field(box,"WAN address",d.optString("ipaddr"),false));
            fields.put("staticMask",field(box,"Subnet mask",d.optString("netmask"),false));
            fields.put("staticGateway",field(box,"Gateway",d.optString("gateway"),false));
        }
        if(t.equals("pppoe")){
            fields.put("pppoeName",field(box,"ISP username",d.optString("username"),false));
            fields.put("pppoePwd",field(box,"ISP password","",true));
            fields.put("service",field(box,"Service (optional)",d.optString("service"),false));
            fields.put("mtu",field(box,"MTU (1280–1492)","pppoe".equalsIgnoreCase(d.optString("wanType"))?info.optString("mtu","1480"):"1480",false));
            fields.put("special",field(box,"Special dialing (0 off, 1 on)",info.optString("special","0"),false));
        }
        JSONArray dns=d.optJSONArray("dns");
        boolean auto=d.optInt("peerdns",-1)==1||dns==null;
        if(!t.equals("static"))a.text(box,"Leave both DNS fields blank to use ISP DNS.",13,a.muted,false);
        fields.put("dns1",field(box,"Primary DNS",auto?"":dns.optString(0,""),false));
        fields.put("dns2",field(box,"Secondary DNS",auto?"":dns.optString(1,""),false));
        a.button(box,"Review WAN"+wan+" changes",true,()->{
            Map<String,String> values=new HashMap<>();
            fields.forEach((key,e)->values.put(key,e.getText().toString()));
            try{
                Map<String,String> p=payload(wan,t,values,lan);
                String summary=p.get("dns1").isEmpty()?"ISP DNS":p.get("dns1")+" "+p.get("dns2");
                a.confirm("Replace WAN"+wan+" settings?",label+" · "+summary+". Internet may disconnect."+
                    (r.secure?"":" HTTP sends settings and any ISP credentials in clear text."),()->{
                        if(fields.containsKey("pppoePwd"))fields.get("pppoePwd").setText("");
                        save("xqnetwork/set_wan",p,()->fingerprint(info).equals(fingerprint(info(wan)))&&
                            (!t.equals("static")||lan.toString().equals(lan().toString())),()->matches(info(wan),p));
                    });
            }catch(IllegalArgumentException bad){a.notice.setText(bad.getMessage());}
        });
    }
    void save(String path,Map<String,String> p,Callable<Boolean> fresh,Callable<Boolean> verified){
        a.run("Saving and verifying…",()->{
            WanSettings.check(fresh.call(),"Settings changed. Refresh and review again.");
            try{
                if(a.data.editable)r.post(path,p);
                else r.saveForm(a.data,path,p,false);
            }catch(RouterClient.Rejected declined){throw declined;}
            catch(IOException unclear){/* Re-read only. Never replay the write. */}
            for(int i=1;i<=5;i++){
                Thread.sleep(1000L*i);
                try{if(verified.call())return true;}catch(IOException unreachable){}
            }
            throw new WanSettings.Problem("Save unconfirmed. Refresh before retrying.");
        },ok->a.load(r,null,null));
    }

    static String mac(String raw){
        String id=raw.trim().replace('-',':').toUpperCase(Locale.US);
        check(id.matches("[A-F0-9][02468ACE](:[A-F0-9]{2}){5}")&&!id.equals("00:00:00:00:00:00"),"Enter a unicast MAC address.");
        return id;
    }
    static Map<String,JSONObject> rules(JSONObject info)throws Exception{
        Map<String,JSONObject> rows=new TreeMap<>();
        for(Iterator<String> it=info.keys();it.hasNext();){
            JSONArray list=info.optJSONArray(it.next());
            if(list==null)continue;
            for(int i=0;i<list.length();i++){
                JSONObject row=list.getJSONObject(i);
                String id=mac(row.getString("mac"));
                check(row.getString("wan").matches("WAN[12]")&&row.optString("manual").matches("[01]")&&rows.put(id,row)==null,
                    "Ambiguous routing policies.");
            }
        }
        return rows;
    }
    static Map<String,String> state(Map<String,JSONObject> rows){
        Map<String,String> values=new TreeMap<>();
        rows.forEach((id,row)->values.put(id,row.optString("wan")));
        return values;
    }
    static Map<String,String> policy(Map<String,JSONObject> rows,String id,String wan,String name,boolean known){
        id=mac(id);
        JSONObject prior=rows.get(id);
        boolean remove=wan.isEmpty();
        check(prior!=null||(!remove&&rows.size()<1000),"Check policy count and selected MAC.");
        if(remove)wan=prior.optString("wan");
        check(wan.matches("WAN[12]"),"Choose an uplink.");
        boolean manual=prior==null?!known:prior.optInt("manual")==1;
        if(prior!=null)name=prior.optString("oname");
        Map<String,String> p=new LinkedHashMap<>();
        p.put("opt",remove?"1":"0");p.put("wan",wan);p.put("mac",id);p.put("manual",manual?"1":"0");
        if(manual){
            check(!name.trim().isEmpty()&&name.length()<=100&&!name.matches("(?s).*\\p{C}.*"),"Enter a printable device name.");
            p.put("oname",name);
        }
        return p;
    }
    Map<String,JSONObject> loadRules()throws Exception{
        JSONObject m=WanSettings.state(r);
        WanSettings.check(m.getInt("enable")==1&&m.getJSONObject("policy").getInt("mode")==0,"Device routes require load balancing.");
        return rules(r.get(Adaptive.RULES).getJSONObject("info"));
    }
    void routes(){
        Set<String> known=new HashSet<>();
        a.run("Reading routing preferences…",()->{
            JSONArray clients=r.get("xqnetwork/get_multiwan_dev_list").getJSONArray("info");
            for(int i=0;i<clients.length();i++)known.add(mac(clients.getJSONObject(i).getString("mac")));
            return loadRules();
        },rows->{
            pane.removeAllViews();
            a.text(pane,"Choose a device or enter a MAC. A preference overrides normal balancing for that device.",13,a.muted,false);
            EditText address=field(pane,"MAC address","",false),name=field(pane,"Name for manual entry","",false);
            LinearLayout choices=a.box(pane,true);
            for(String target:new String[]{"WAN1","WAN2",""}){
                String label=target.isEmpty()?"Remove":"Prefer "+target;
                a.button(choices,label,false,()->{
                    try{
                        String id=mac(address.getText().toString());
                        Map<String,String> p=policy(rows,id,target,name.getText().toString(),known.contains(id));
                        Map<String,String> expected=state(rows);
                        if(target.isEmpty())expected.remove(id);else expected.put(id,target);
                        a.confirm(label+" for "+id+"?","This device may briefly lose internet.",()->
                            save("xqnetwork/set_multiwan_dev_policy",p,()->state(rows).equals(state(loadRules())),
                                ()->expected.equals(state(loadRules()))));
                    }catch(IllegalArgumentException bad){a.notice.setText(bad.getMessage());}
                });
            }
            Map<String,String> labels=new LinkedHashMap<>();
            rows.forEach((id,row)->labels.put(id,row.optString("oname")));
            for(Snapshot.Device d:a.data.devices){
                try{labels.put(mac(d.mac),a.display(d));}catch(IllegalArgumentException invalid){}
            }
            labels.forEach((id,title)->a.button(pane,title+" · "+(rows.containsKey(id)?rows.get(id).optString("wan"):"Automatic")+"\n"+id,
                false,()->{address.setText(id);name.setText(title);address.requestFocus();}));
        });
    }

    // A port change and a policy change are deliberately separate requests.
    static Map<String,String> roles(JSONArray rows)throws Exception{
        Map<String,String> result=new LinkedHashMap<>();
        int primary=0;
        for(int i=0;i<rows.length();i++){
            JSONObject row=rows.getJSONObject(i);
            String port=row.optString("port"),role=row.getString("service").toLowerCase(Locale.US);
            check(port.matches("[1-9][0-9]?")&&result.put(port,role)==null,"Duplicate or invalid Ethernet port.");
            if(role.equals("wan")||role.equals("wan1"))primary++;
        }
        check(primary==1,"Cannot identify WAN1. Check Ethernet ports.");
        return result;
    }
    static Map<String,String> setupPlan(JSONObject state,Map<String,String> roles,String port)throws Exception{
        boolean enabled=state.getInt("enable")==1;
        check(enabled||state.getInt("enable")==0,"Unknown dual WAN status.");
        boolean disable=port.isEmpty();
        check(enabled||!disable,"Dual WAN is already off.");
        JSONObject policy=enabled?state.getJSONObject("policy"):new JSONObject();
        int mode=enabled?policy.getInt("mode"):1;
        Map<String,String> fields=WanSettings.payload(mode,policy.optInt("bandwidth_wan1"),policy.optInt("bandwidth_wan2"));
        if(disable){fields.put("enable","0");return fields;}
        check("lan".equals(roles.get(port))||(!enabled&&"wan2".equals(roles.get(port))),"Choose a free LAN port.");
        String primary="";
        for(Map.Entry<String,String> row:roles.entrySet())
            if(row.getValue().matches("wan1?"))primary=row.getKey();
        check(!primary.isEmpty()&&!primary.equals(port),"Cannot identify WAN1.");
        if(enabled){
            Map<String,String> assigned=WanSettings.ports(state);
            check(primary.equals(assigned.get("WAN1"))&&!port.equals(assigned.get("WAN2")),"Select another port for WAN2.");
        }
        fields.put("port_map[0][name]","WAN1");fields.put("port_map[0][port]",primary);
        fields.put("port_map[1][name]","WAN2");fields.put("port_map[1][port]",port);
        return fields;
    }
    static boolean setupMatches(JSONObject state,Map<String,String> plan)throws Exception{
        if(!plan.get("enable").equals(state.optString("enable")))return false;
        if("0".equals(plan.get("enable")))return true;
        JSONObject policy=state.getJSONObject("policy");
        Map<String,String> ports=WanSettings.ports(state);
        if(!plan.get("port_map[0][port]").equals(ports.get("WAN1"))||
           !plan.get("port_map[1][port]").equals(ports.get("WAN2"))||
           !plan.get("policy[mode]").equals(policy.optString("mode")))return false;
        if(policy.getInt("mode")!=0)return true;
        for(int n=1;n<=2;n++)if(!plan.get("policy[bandwidth_wan"+n+"]").equals(policy.optString("bandwidth_wan"+n)))return false;
        return true;
    }
    static String rev(JSONObject state)throws Exception{
        return state.getInt("enable")==0?"off":WanSettings.revision(state);
    }
    static String protectedSettings(JSONObject d)throws Exception{
        String type=d.optString("wanType").toLowerCase(Locale.US);
        WanSettings.check(Arrays.asList(TYPES).contains(type)&&d.optString("peerdns").matches("[01]"),
            "Unknown IPv4 or DNS configuration. Review the uplink before changing ports.");
        String signature=WanSettings.signature(d);
        if(type.equals("static"))signature+=":"+d.getString("ipaddr")+":"+d.getString("netmask")+":"+d.getString("gateway");
        if(type.equals("pppoe"))signature+=":"+d.getString("username")+":"+d.optString("service");
        return signature;
    }
    static JSONObject newLink()throws Exception{
        return new JSONObject().put("wanType","dhcp").put("peerdns",0).put("dns",new JSONArray().put("8.8.8.8").put("8.8.4.4"));
    }
    static List<String> repairPair(JSONObject original,JSONObject live)throws Exception{
        JSONArray dns=original.optJSONArray("dns");
        WanSettings.check("dhcp".equalsIgnoreCase(original.optString("wanType"))&&
            "dhcp".equalsIgnoreCase(live.optString("wanType"))&&original.optInt("peerdns",-1)==0&&dns!=null&&dns.length()==2,
            "Protocol or DNS changed. Inspect both WANs manually. No protocol was overwritten.");
        return Arrays.asList(dns.getString(0),dns.getString(1));
    }
    Map<String,String> ports()throws Exception{return roles(r.get(Advanced.PORTS).getJSONArray("ports"));}
    void setup(){
        a.run("Checking WAN ports…",()->new JSONObject[]{WanSettings.state(r),r.get(Advanced.PORTS)},data->{
            pane.removeAllViews();
            try{
                JSONObject state=data[0];
                boolean enabled=state.getInt("enable")==1;
                String revision=rev(state);
                Map<String,String> mapping=roles(data[1].getJSONArray("ports"));
                String current=enabled?WanSettings.ports(state).get("WAN2"):"";
                List<String> choices=new ArrayList<>();
                mapping.forEach((key,role)->{
                    if(!key.equals(current)&&(role.equals("lan")||!enabled&&role.equals("wan2")))choices.add(key);
                });
                a.field(pane,"Dual WAN",enabled?"WAN2 on port "+current:"Off");
                if(!choices.isEmpty()){
                    a.text(pane,enabled?"Moving WAN2 retains your current routing policy. Connect the modem to the new port.":
                        "Start with WAN1 preferred and WAN2 as backup. You can switch to balancing after checking the new link.",13,a.muted,false);
                    EditText input=field(pane,"WAN2 port · choose "+String.join(", ",choices),"",false);
                    String action=enabled?"Move WAN2":"Enable dual WAN";
                    a.button(pane,action,false,()->{
                        String port=input.getText().toString().trim();
                        if(!choices.contains(port)){input.setError("Choose a listed port.");return;}
                        a.confirm(action+" on port "+port+"?","That port will stop serving LAN devices. Dual WAN conflicts with VPN, QoS and repeater mode. Internet may disconnect. "+
                            (enabled?"Keep both IPv4 configurations and restore lost manual DHCP DNS pairs.":
                                "Keep WAN1 settings. Configure Google DNS (8.8.8.8 and 8.8.4.4) on the new DHCP uplink. If WAN2 uses another protocol, review it manually."),
                            ()->applySetup(state,revision,mapping,port));
                    });
                }else a.text(pane,"No free LAN ports for WAN2.",13,a.muted,false);
                if(enabled)a.button(pane,"Disable dual WAN",false,()->a.confirm("Disable dual WAN?",
                    "Use WAN1 only and release the WAN2 port. Existing connections may drop. Verify WAN1 and restore lost manual DHCP DNS if needed.",
                    ()->applySetup(state,revision,mapping,"")));
            }catch(Exception bad){pane.removeAllViews();a.notice.setText("Incomplete port assignment. Refresh before continuing.");}
        });
    }
    void applySetup(JSONObject prior,String revision,Map<String,String> mapping,String port){
        a.run("Checking ports, applying and verifying WAN settings…",()->{
            Map<String,String> plan=setupPlan(prior,mapping,port);
            JSONArray diag=r.get("xqnetdetect/nettb2").getJSONArray("info");
            boolean online=false;
            for(int i=0;i<diag.length();i++){
                JSONObject item=diag.getJSONObject(i);
                if("wan".equals(item.optString("name"))&&item.optInt("disabled",1)==0&&item.optInt("error",-1)==0)online=true;
            }
            WanSettings.check(online,"WAN1 must be online before changing ports.");
            JSONObject[] before={WanSettings.config(r,1),port.isEmpty()?null:prior.getInt("enable")==1?WanSettings.config(r,2):newLink()};
            int count=port.isEmpty()?1:2;
            for(int i=0;i<count;i++)protectedSettings(before[i]);
            WanSettings.check(mapping.equals(ports())&&revision.equals(rev(WanSettings.state(r))),"WAN or Ethernet settings changed. Refresh first.");
            try{r.post("misystem/set_ps_service",plan);}catch(RouterClient.Rejected e){throw e;}
            catch(IOException lost){/* A successful port remap can disconnect the app. Verify only. */}
            verifySetup(plan,before,count);
            return true;
        },done->a.load(r,null,null));
    }
    void verifySetup(Map<String,String> plan,JSONObject[] before,int count)throws Exception{
        boolean[] repaired=new boolean[2];
        int stable=0,settled=0;
        for(int attempt=0;attempt<12;attempt++){
            Thread.sleep(attempt==0?5000:2500);
            JSONObject[] live=new JSONObject[2];
            JSONObject state;
            try{
                state=WanSettings.state(r);
                if(!setupMatches(state,plan)){stable=settled=0;continue;}
                for(int i=0;i<count;i++)live[i]=WanSettings.config(r,i+1);
            }catch(IOException|JSONException unavailable){stable=settled=0;continue;}
            settled++;
            int missing=-1;
            String active=Snapshot.obj(state,"policy").optString("currwan","wan");
            for(int i=0;i<count;i++){
                if(protectedSettings(before[i]).equals(protectedSettings(live[i])))continue;
                if(missing<0||!(i==0?"wan":"wan_2").equals(active))missing=i;
            }
            if(missing<0){if(++stable>=2)return;continue;}
            stable=0;
            if(settled<3)continue;
            WanSettings.check(!repaired[missing],"DNS did not persist. Review both WANs before retrying.");
            List<String> pair=repairPair(before[missing],live[missing]);
            WanSettings.check(setupMatches(WanSettings.state(r),plan)&&
                protectedSettings(live[missing]).equals(protectedSettings(WanSettings.config(r,missing+1))),
                "WAN settings changed. Check both WANs before continuing.");
            repaired[missing]=true;
            WanSettings.writeDns(r,missing+1,pair);
            settled=0;
        }
        throw new WanSettings.Problem("WAN setup unconfirmed. Reconnect and check both uplinks before retrying.");
    }
}
