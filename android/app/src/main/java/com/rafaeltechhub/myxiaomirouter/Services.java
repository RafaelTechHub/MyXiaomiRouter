package com.rafaeltechhub.myxiaomirouter;

import android.app.AlertDialog;
import android.widget.*;
import org.json.*;
import java.util.*;
import java.util.concurrent.Callable;
import static com.rafaeltechhub.myxiaomirouter.Advanced.*;

/** RN02 LAN and inbound rules. Recheck the necessary state before each confirmed change. */
final class Services {
    static final String SYS="xqsystem/", BIND=NET+"macbind_info", DMZ=SYS+"dmz",
        PORT=SYS+"portforward?ftype=1", RANGE=SYS+"portforward?ftype=2", DEV="misystem/devicelist";
    static final String[] PROTOCOL={"TCP","UDP","TCP + UDP"};
    final MainActivity a;
    final RouterClient r;
    final LinearLayout pane,options;
    final TextView back;

    Services(MainActivity a){
        this.a=a;r=a.router;
        LinearLayout menu=a.card("Network services");
        options=a.box(menu,false);
        a.button(options,"Backup & firmware",false,()->a.tool(()->new Maintenance(a)));
        a.button(options,"Advanced networking",false,()->a.tool(()->new NetworkOptions(a)));
        LinearLayout row=a.box(options,true);
        a.button(row,"Reservations",false,()->load(0));
        a.button(row,"Access",false,()->load(1));
        row=a.box(options,true);
        a.button(row,"Port forwarding",false,()->load(2));
        a.button(row,"DMZ",false,()->load(3));
        row=a.box(options,true);
        a.button(row,"Dynamic DNS",false,()->load(4));
        a.button(row,"QoS",false,()->load(5));
        row=a.box(options,true);
        a.button(row,"VPN client",false,()->load(6));
        a.button(row,"Wi-Fi QR",false,()->load(7));
        row=a.box(options,true);
        a.button(row,"Wi-Fi filter",false,()->load(8));
        a.button(row,"Admin access",false,()->load(9));
        row=a.box(options,true);
        a.button(row,"WAN setup",false,()->a.tool(()->Uplinks.render(a)));
        a.button(row,"Radio settings",false,()->a.tool(()->Radios.render(a)));
        row=a.box(options,true);
        a.button(row,"System tools",false,()->a.tool(()->Administration.render(a)));
        a.button(row,"Failover test",false,()->a.tool(()->Failover.render(a)));
        back=a.button(menu,"All network services",false,this::menu);
        pane=a.box(menu,false);
        menu();
    }
    void menu(){
        pane.removeAllViews();
        back.setVisibility(android.view.View.GONE);
        options.setVisibility(android.view.View.VISIBLE);
    }
    static JSONObject lan(RouterClient r)throws Exception{
        return r.get(DHCP).getJSONObject("info").getJSONArray("lanIp").getJSONObject(0);
    }
    JSONObject read(int page)throws Exception{
        if(page==10){
            if(!single())throw new WanSettings.Problem("Smart VPN requires single WAN.");
            return r.get(Vpn.SMART).getJSONObject("info");
        }
        if(page==8||page==9)return r.get(Filters.path(page));
        if(page==7)return r.get(WIFI);
        if(page==4)return r.get(NET+"ddns");
        if(page==6){
            if(!single())throw new WanSettings.Problem("Router VPN requires single WAN.");
            return r.get(Vpn.PATH).put("connection",r.get(Vpn.STATUS));
        }
        if(page==5){
            if(!single())throw new WanSettings.Problem("QoS is unavailable in dual WAN mode.");
            return r.get("misystem/qos_info");
        }
        if(page==0)return r.get(BIND).put("lan",lan(r));
        if(page==1)return r.get(DEV);
        if(page==3)return r.get(DMZ);
        return new JSONObject().put("lan",lan(r)).put("single",r.get(PORT).getJSONArray("list"))
            .put("range",r.get(RANGE).getJSONArray("list"));
    }
    boolean single()throws Exception{return WanSettings.state(r).getInt("enable")==0;}
    void load(int page){
        a.run("Reading live settings…",()->read(page),data->{
            back.setVisibility(android.view.View.VISIBLE);
            options.setVisibility(android.view.View.GONE);
            pane.removeAllViews();
            ((ScrollView)a.body.getParent()).scrollTo(0,0);
            try{
                if(page==0)reservations(data);
                else if(page==1)access(data);
                else if(page==2)forwarding(data);
                else if(page==3)dmz(data);
                else if(page==4)new Providers(this).show(data);
                else if(page==5)new Quality(this).show(data);
                else if(page==6)new Vpn(this).show(data);
                else if(page==10)new Vpn(this).smart(data);
                else if(page>=8)new Filters(this,page,data).show();
                else WifiCode.show(this,data);
            }catch(Exception e){pane.removeAllViews();note("Unsupported response. Refresh the router details.");}
        });
    }
    void note(String value){a.text(pane,value,14,a.ink,false);}
    void title(String value){a.text(pane,value,16,a.accent,true);}
    EditText field(String label,String value){note(label);return a.input(pane,label,value,false);}
    void button(String label,Builder action){
        a.button(pane,label,false,()->{
            try{action.build();}
            catch(IllegalArgumentException e){a.notice.setText(e.getMessage());}
            catch(Exception e){a.notice.setText("Settings are incomplete. Refresh first.");}
        });
    }
    void save(int page,String warning,String path,Map<String,String> fields,boolean query,
              Callable<Boolean> valid,Callable<Boolean> verify){
        a.confirm("Review changes",warning+"\n\nApply to "+r.host+"?",()->a.run("Checking current settings…",()->{
            if(!valid.call())return "Configuration changed or conflicts with another rule. Reload this section.";
            try{
                r.change(path,fields,query);
                if(path.equals(SYS+"dmz_off"))r.get(SYS+"dmz_reload");
                for(int i=1;i<=3;i++){Thread.sleep(i*500L);if(verify.call())return "";}
            }catch(Exception e){return "Save unconfirmed. Reload this section before retrying.";}
            return "Could not verify the change. Reload this section.";
        },error->{
            if(!error.isEmpty()){a.notice.setText(error);return;}
            Toast.makeText(a,"Verified on router",Toast.LENGTH_SHORT).show();
            load(page);
        }));
    }

    static String target(JSONObject net,String value)throws JSONException{
        String ip=value.trim();
        long n=address(ip),gw=address(net.getString("ip"));
        String mask=net.getString("mask");long m=0;
        String[] parts=mask.split("\\.",-1);
        check(parts.length==4,"Invalid subnet mask.");
        for(String part:parts)m=(m<<8)+number(part,0,255);
        long inverse=(~m)&0xffffffffL;
        check(m!=0&&(inverse&(inverse+1))==0&&n!=gw&&(n&m)==(gw&m)&&(n&inverse)!=0&&(n&inverse)!=inverse,
              "Use a client IP in this router's LAN.");
        return ip;
    }
    static String mac(JSONObject x)throws JSONException{
        String value=x.getString("mac").toUpperCase(Locale.US);
        check(value.matches("([0-9A-F]{2}:){5}[0-9A-F]{2}")&&!value.equals("00:00:00:00:00:00")&&
            (Integer.parseInt(value.substring(0,2),16)&1)==0,"Invalid client address.");
        return value;
    }
    static JSONObject find(JSONArray rows,String id)throws JSONException{
        for(int i=0;i<rows.length();i++){
            JSONObject row=rows.getJSONObject(i);
            if(id.equalsIgnoreCase(row.optString("mac")))return row;
        }
        return null;
    }
    static JSONObject reservation(JSONObject data,String id,String value)throws JSONException{
        String ip=target(data.getJSONObject("lan"),value);
        JSONArray clients=data.getJSONArray("devicelist"),saved=data.getJSONArray("list");
        JSONObject device=find(clients,id);
        check(device!=null&&mac(device).equals(id),"Select a known client.");
        check(find(saved,id)==null,"Client already reserved.");
        for(JSONArray list:new JSONArray[]{clients,saved})for(int i=0;i<list.length();i++){
            JSONObject x=list.getJSONObject(i);
            check(!ip.equals(x.optString("ip"))||id.equalsIgnoreCase(x.optString("mac")),"IP address already in use.");
        }
        return new JSONObject().put("mac",id).put("ip",ip).put("name",device.optString("name"));
    }
    static JSONArray batch(JSONObject data,List<String> ids)throws Exception{
        check(!ids.isEmpty(),"Select clients to reserve.");
        JSONArray rows=new JSONArray();
        Set<String> seen=new HashSet<>();
        for(String id:ids){
            JSONObject current=find(data.getJSONArray("devicelist"),id);
            check(current!=null&&seen.add(id),"Refresh the client list.");
            rows.put(reservation(data,id,current.optString("ip")));
        }
        return rows;
    }
    static boolean saved(JSONArray rows,JSONArray requested)throws Exception{
        for(int i=0;i<requested.length();i++){
            JSONObject item=requested.getJSONObject(i),found=find(rows,mac(item));
            if(found==null||!item.getString("ip").equals(found.optString("ip")))return false;
        }
        return true;
    }
    void bulk(JSONObject data,List<JSONObject> available)throws Exception{
        String[] labels=new String[available.size()];
        for(int i=0;i<labels.length;i++){
            JSONObject x=available.get(i);
            labels[i]=x.optString("name")+" · "+x.optString("ip")+"\n"+mac(x);
        }
        boolean[] selected=new boolean[labels.length];
        new AlertDialog.Builder(a).setTitle("Reserve current addresses")
            .setMultiChoiceItems(labels,selected,(dialog,i,checked)->selected[i]=checked)
            .setNegativeButton("Cancel",null).setPositiveButton("Review",(dialog,which)->{
                try{
                    List<String> ids=new ArrayList<>(),details=new ArrayList<>();
                    for(int i=0;i<selected.length;i++)if(selected[i]){
                        ids.add(mac(available.get(i)));details.add(labels[i]);
                    }
                    JSONArray rows=batch(data,ids);
                    save(0,"Reserve these addresses?\n\n"+String.join("\n",details),NET+"mac_bind",
                        Collections.singletonMap("data",rows.toString()),false,
                        ()->rows.toString().equals(batch(read(0),ids).toString()),
                        ()->saved(r.get(BIND).getJSONArray("list"),rows));
                }catch(Exception e){a.notice.setText(e instanceof IllegalArgumentException?e.getMessage():"Check the selected clients.");}
            }).show();
    }
    void reservations(JSONObject data)throws Exception{
        title("Reserved addresses");
        JSONArray list=data.getJSONArray("list"),clients=data.getJSONArray("devicelist");
        if(list.length()==0)note("No reserved addresses.");
        for(int i=0;i<list.length();i++){
            JSONObject item=list.getJSONObject(i);
            String id=mac(item),ip=item.getString("ip");
            note(item.optString("name")+" · "+id);
            button("Remove "+ip,()->save(0,"Release "+ip+" for "+id+"?",NET+"mac_unbind",Collections.singletonMap("mac",id),false,
                ()->item.toString().equals(String.valueOf(find(r.get(BIND).getJSONArray("list"),id))),
                ()->find(r.get(BIND).getJSONArray("list"),id)==null));
        }
        title("Reserve a LAN address");
        List<JSONObject> available=new ArrayList<>();
        List<String> labels=new ArrayList<>();
        for(int i=0;i<clients.length();i++){
            JSONObject x=clients.getJSONObject(i);
            if(find(list,mac(x))==null){available.add(x);labels.add(x.optString("name")+" · "+mac(x));}
        }
        if(available.isEmpty()){note("No unreserved clients.");return;}
        button("Reserve multiple devices",()->bulk(data,available));
        String[] selected={null};
        TextView selectedLabel=a.text(pane,"Choose a client below",14,a.muted,false);
        EditText ip=field("IPv4 address","");
        button("Choose client",()->new AlertDialog.Builder(a).setTitle("Reserve for").setItems(labels.toArray(new String[0]),(dialog,i)->{
            selected[0]=available.get(i).optString("mac").toUpperCase(Locale.US);
            selectedLabel.setText(labels.get(i));ip.setText(available.get(i).optString("ip"));
        }).show());
        button("Review reservation",()->{
            String id=selected[0];check(id!=null,"Choose a client first.");
            JSONObject entry=reservation(data,id,ip.getText().toString());
            String address=entry.getString("ip");
            save(0,"Reserve "+address+" for "+id+"?",NET+"mac_bind",
                Collections.singletonMap("data",new JSONArray().put(entry).toString()),false,
                ()->entry.toString().equals(reservation(read(0),id,address).toString()),
                ()->{JSONObject x=find(r.get(BIND).getJSONArray("list"),id);return x!=null&&address.equals(x.optString("ip"));});
        });
    }
    static int allowed(JSONObject client,String self){
        if(client==null||self==null||!self.matches("(?i)([0-9a-f]{2}:){5}[0-9a-f]{2}")||
            self.equals("00:00:00:00:00:00")||self.equalsIgnoreCase(client.optString("mac"))||
            client.optInt("pctlv2",0)!=0||client.optInt("isap",0)!=0)return -1;
        JSONObject auth=client.optJSONObject("authority");
        return auth==null?-1:auth.optInt("wan",-1);
    }
    void access(JSONObject data)throws Exception{
        title("Client internet access");
        note("The current phone, access points and protected clients cannot be changed.");
        JSONArray rows=data.getJSONArray("list");
        for(int i=0;i<rows.length();i++){
            JSONObject x=rows.getJSONObject(i);
            String id=mac(x);
            int old=allowed(x,r.clientMac);
            note(a.display(new Snapshot.Device(x))+" · "+id);
            if(old!=0&&old!=1){note("Read only");continue;}
            String action=old==1?"Block internet":"Allow internet";
            Map<String,String> fields=new HashMap<>();fields.put("mac",id);fields.put("wan",""+(1-old));
            button(action,()->save(1,action+" for "+id+"?",SYS+"set_mac_filter",fields,true,
                ()->allowed(find(r.get(DEV).getJSONArray("list"),id),r.clientMac)==old,
                ()->allowed(find(r.get(DEV).getJSONArray("list"),id),r.clientMac)==1-old));
        }
    }
    void dmz(JSONObject data)throws Exception{
        int state=data.getInt("status");
        title("DMZ host");
        if(state!=0&&state!=1){note("Disable port forwarding to use DMZ.");return;}
        if(state==1)button("Disable DMZ · "+data.getString("ip"),()->save(3,"Stop exposing this host?",SYS+"dmz_off",
            Collections.emptyMap(),true,()->same(data,r.get(DMZ),"status ip"),()->r.get(DMZ).getInt("status")==0));
        else note("Disabled");
        note("DMZ exposes this host to unsolicited internet traffic. Reserve its address first.");
        EditText ip=field("LAN host",data.optString("ip"));
        button("Review DMZ",()->{
            String addr=target(new JSONObject().put("ip",data.getString("lanip")).put("mask",data.getString("lanmask")),ip.getText().toString());
            save(3,"Expose "+addr+" to unsolicited incoming internet traffic?",SYS+"set_dmz",Collections.singletonMap("ip",addr),false,
                ()->same(data,r.get(DMZ),"status ip lanip lanmask")&&r.get(PORT).getJSONArray("list").length()==0&&r.get(RANGE).getJSONArray("list").length()==0,
                ()->{JSONObject now=r.get(DMZ);return now.getInt("status")==1&&addr.equals(now.getString("ip"));});
        });
    }


    static int port(JSONObject row,String key)throws JSONException{
        JSONObject range=row.optJSONObject("srcport");
        return range==null?row.getInt("srcport"):range.getInt(key);
    }
    static Map<String,String> redirect(JSONObject data,String name,int proto,String address,String first,String end,String dest)throws JSONException{
        check(!name.trim().isEmpty()&&!name.matches("(?s).*\\p{Cc}.*")&&name.getBytes(java.nio.charset.StandardCharsets.UTF_8).length<=64,
              "Enter a rule name up to 64 bytes.");
        check(proto>=1&&proto<=3,"Choose a protocol.");
        int start=number(first,1,65535),last=end.isEmpty()?start:number(end,start+1,65535);
        Map<String,String> fields=new LinkedHashMap<>();
        fields.put("name",name);fields.put("proto",""+proto);fields.put("ip",target(data.getJSONObject("lan"),address));
        for(String group:new String[]{"single","range"}){
            JSONArray rows=data.getJSONArray(group);
            for(int i=0;i<rows.length();i++){
                JSONObject row=rows.getJSONObject(i);
                check((row.getInt("proto")&proto)==0||port(row,"f")>last||port(row,"t")<start,"External ports overlap an existing rule.");
            }
        }
        if(end.isEmpty()){
            fields.put("sport",first);fields.put("dport",""+number(dest.isEmpty()?first:dest,1,65535));
        }else{
            check(dest.isEmpty(),"Leave the internal port blank for ranges.");
            fields.put("fport",first);fields.put("tport",end);
        }
        return fields;
    }
    static boolean matches(JSONArray rows,Map<String,String> wanted)throws JSONException{
        boolean single=wanted.containsKey("sport");
        for(int i=0;i<rows.length();i++){
            JSONObject row=rows.getJSONObject(i);
            if(wanted.get("name").equals(row.getString("name"))&&wanted.get("ip").equals(row.getString("destip"))&&
               wanted.get("proto").equals(row.get("proto").toString())&&wanted.get(single?"sport":"fport").equals(""+port(row,"f"))&&
               wanted.get(single?"sport":"tport").equals(""+port(row,"t"))&&(!single||wanted.get("dport").equals(row.get("destport").toString())))return true;
        }
        return false;
    }
    void forwarding(JSONObject data)throws Exception{
        title("Incoming connections");
        for(String group:new String[]{"single","range"}){
            JSONArray rows=data.getJSONArray(group);
            String path=group.equals("single")?PORT:RANGE;
            for(int i=0;i<rows.length();i++){
                JSONObject row=rows.getJSONObject(i);
                int first=port(row,"f"),last=port(row,"t"),proto=row.getInt("proto");
                String desc=row.getString("name")+" · "+PROTOCOL[proto-1]+" "+first+(first==last?"":"–"+last)+" → "+row.getString("destip")+
                    (first==last?":"+row.get("destport").toString():"");
                note(desc);
                Map<String,String> fields=new HashMap<>();
                fields.put("port",""+first);fields.put("proto",""+proto);
                button("Remove rule",()->save(2,"Remove "+desc+"?",SYS+"delete_redirect",fields,false,
                    ()->rows.toString().equals(r.get(path).getJSONArray("list").toString()),()->{
                        JSONArray current=r.get(path).getJSONArray("list");
                        for(int j=0;j<current.length();j++){
                            JSONObject x=current.getJSONObject(j);
                            if(port(x,"f")==first&&x.getInt("proto")==proto)return false;
                        }
                        return true;
                    }));
            }
        }
        title("Add a forwarding rule");
        note("Allow only the incoming ports your service needs. Disable DMZ first.");
        EditText name=field("Rule name","");
        TextView protocol=a.button(pane,"TCP",false,()->{});
        protocol.setOnClickListener(v->{if(!a.busy)new AlertDialog.Builder(a).setTitle("Protocol").setItems(PROTOCOL,(d,i)->protocol.setText(PROTOCOL[i])).show();});
        EditText ip=field("LAN address",""),first=field("External port",""),last=field("Range end (optional)",""),dest=field("Internal port (optional)","");
        button("Review forwarding",()->{
            String title=name.getText().toString().trim(),address=ip.getText().toString().trim(),
                start=first.getText().toString().trim(),end=last.getText().toString().trim(),target=dest.getText().toString().trim();
            int proto=Arrays.asList(PROTOCOL).indexOf(protocol.getText().toString())+1;
            Map<String,String> fields=redirect(data,title,proto,address,start,end,target);
            boolean single=end.isEmpty();
            save(2,"Allow incoming "+PROTOCOL[proto-1]+" "+start+(single?"":"–"+end)+" to "+address+(single?":"+fields.get("dport"):"")+"?",
                SYS+(single?"add_redirect":"add_range_redirect"),fields,false,
                ()->r.get(DMZ).getInt("status")!=1&&fields.equals(redirect(read(2),title,proto,address,start,end,target)),
                ()->matches(r.get(single?PORT:RANGE).getJSONArray("list"),fields));
        });
    }
}
