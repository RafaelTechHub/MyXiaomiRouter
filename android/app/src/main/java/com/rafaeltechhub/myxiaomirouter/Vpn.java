package com.rafaeltechhub.myxiaomirouter;

import android.widget.*;
import org.json.*;
import java.util.*;
import static com.rafaeltechhub.myxiaomirouter.Advanced.*;

/** Xiaomi's legacy router-side client, not an Android VPN service. */
final class Vpn {
    static final String PATH=Services.SYS+"vpn",STATUS=Services.SYS+"vpn_status";
    final Services ui;
    final RouterClient r;
    Vpn(Services ui){this.ui=ui;r=ui.r;}
    boolean ready(JSONObject before)throws Exception{
        if(!ui.single())return false;
        JSONObject now=r.get(PATH);
        return same(now.getJSONObject("current"),before.getJSONObject("current"),"id auto")
            &&now.getJSONArray("list").toString().equals(before.getJSONArray("list").toString())
            &&r.get(STATUS).getInt("status")==before.getJSONObject("connection").getInt("status");
    }
    static final String SMART="misystem/smartvpn_info";
    static int mode(JSONObject data)throws Exception{
        if(data.getInt("switch")==0)return 0;
        int m=data.getInt("mode");
        check(data.getInt("switch")==1&&(m==1||m==2),"Unsupported VPN mode.");
        return m;
    }
    static Set<String> rules(JSONObject data,int m)throws Exception{
        Set<String> out=new TreeSet<>(String.CASE_INSENSITIVE_ORDER);
        JSONArray rows=data.optJSONArray(m==2?"mlist":"ulist");
        if(rows!=null)for(int i=0;i<rows.length();i++)out.add(rows.getString(i));
        return out;
    }
    boolean unchanged(int m,Set<String> old)throws Exception{
        JSONObject current=ui.read(10);
        return mode(current)==m&&rules(current,m).equals(old);
    }
    void rule(int m,Set<String> before,String raw,boolean remove)throws Exception{
        String id=m==2?Filters.address(raw):Providers.domain(raw);
        Set<String> after=new TreeSet<>(String.CASE_INSENSITIVE_ORDER);after.addAll(before);
        check(remove?after.remove(id):after.add(id),"Check the current rule list.");
        Map<String,String> p=new HashMap<>();
        p.put("opt",remove?"1":"0");p.put(m==2?"macs":"url",id);
        ui.save(10,(remove?"Remove ":"Route ")+id+(remove?" from":" through")+" Smart VPN?",
            "misystem/smartvpn_"+(m==2?"mac":"url"),p,false,()->unchanged(m,before),()->unchanged(m,after));
    }
    void smart(JSONObject data)throws Exception{
        int m=mode(data);
        String[] names={"Off","Domain","Device"};
        ui.title("Smart VPN · "+names[m]);
        Set<String> before=rules(data,m);
        for(int i=0;i<3;i++){
            final int target=i;
            if(i==m)continue;
            ui.button("Switch to "+names[i],()->{
                Map<String,String> p=new HashMap<>();
                p.put("enable",target==0?"0":"1");p.put("mode",""+(target==0?m:target));
                ui.save(10,"Switch Smart VPN to "+names[target]+"? Routing may change for all clients.",
                    "misystem/smartvpn_switch",p,true,()->unchanged(m,before),()->mode(ui.read(10))==target);
            });
        }
        if(m==0)return;
        EditText entry=ui.field(m==2?"Device MAC":"Domain","");
        ui.button("Add VPN rule",()->rule(m,before,entry.getText().toString(),false));
        for(String id:before)ui.button("Remove "+id,()->rule(m,before,id,true));
    }
    void show(JSONObject data)throws Exception{
        ui.button("Smart VPN",()->ui.load(10));
        JSONObject current=data.getJSONObject("current");
        int status=data.getJSONObject("connection").getInt("status");
        String[] states={"Connected","Connecting","Failed","Disconnected","Inactive"};
        ui.title("Router VPN · "+states[status]);
        ui.note("These legacy protocols affect network traffic through the router. Use only a trusted service.");
        JSONArray list=data.getJSONArray("list");
        for(int i=0;i<list.length();i++){
            JSONObject item=list.getJSONObject(i);
            String id=item.get("id").toString(),name=item.getString("oname");
            boolean selected=id.equals(current.optString("id")),active=selected&&status<=1;
            ui.title(name);
            ui.note(item.optString("proto")+" · "+item.optString("server"));
            Map<String,String> p=new HashMap<>();p.put("id",id);p.put("conn",active?"0":"1");
            String action=active?"Disconnect VPN":"Connect VPN";
            ui.button(action,()->ui.save(6,action+" · "+name+"? Network traffic may be interrupted or rerouted.",Services.SYS+"vpn_switch",p,true,
                ()->ready(data),()->{
                    int now=r.get(STATUS).getInt("status");
                    return active?(now==3||now==4):(now==0&&id.equals(r.get(PATH).getJSONObject("current").get("id").toString()));
                }));
            if(!active){
                ui.button("Edit profile",()->form(data,item));
                ui.button("Delete profile",()->ui.save(6,"Delete "+name+"?",Services.SYS+"del_vpn",
                    Collections.singletonMap("id",id),true,()->ready(data),()->{
                        JSONArray rows=r.get(PATH).getJSONArray("list");
                        for(int j=0;j<rows.length();j++)if(id.equals(rows.getJSONObject(j).get("id").toString()))return false;
                        return true;
                    }));
            }
            if(selected&&current.has("auto")){
                int next=1-current.getInt("auto");
                String title=(next==1?"Enable":"Disable")+" automatic connection";
                ui.button(title,()->ui.save(6,title+" for "+name+"?",Services.SYS+"set_vpnauto",
                    Collections.singletonMap("auto",""+next),true,()->ready(data),()->{
                        JSONObject now=r.get(PATH).getJSONObject("current");
                        return id.equals(now.get("id").toString())&&now.getInt("auto")==next;
                    }));
            }
        }
        ui.button("Create profile",()->form(data,new JSONObject()));
    }
    static String server(String text){
        String s=text.trim();
        check(s.length()<=253&&!s.isEmpty(),"Enter a host name or IPv4 address.");
        for(String part:s.split("\\.",-1))check(part.matches("[A-Za-z0-9](?:[a-zA-Z0-9-]{0,61}[A-Za-z0-9])?"),"Enter a server without a URL, path or port.");
        if(s.matches("[0-9.]+"))address(s);
        return s;
    }
    void form(JSONObject data,JSONObject x){
        ui.pane.removeAllViews();((ScrollView)ui.a.body.getParent()).scrollTo(0,0);
        EditText name=ui.field("Profile name",x.optString("oname"));
        TextView protocol=new Providers(ui).choose("Protocol",new String[]{"L2TP","PPTP"},x.optString("proto").equals("pptp")?1:0);
        EditText endpoint=ui.field("Server",x.optString("server")),user=ui.field("Username",x.optString("username"));
        ui.note("Enter the VPN password again to save.");
        EditText pw=ui.a.input(ui.pane,"Password","",true);
        ui.button("Review VPN profile",()->{
            String title=name.getText().toString().trim(),login=user.getText().toString().trim(),key=pw.getText().toString();
            check(!title.isEmpty()&&!login.isEmpty()&&!key.isEmpty(),"Complete all VPN fields.");
            JSONArray rows=data.getJSONArray("list");
            for(int i=0;i<rows.length();i++){
                JSONObject other=rows.getJSONObject(i);
                check(!title.equals(other.getString("oname"))||other.get("id").toString().equals(x.optString("id")),"Choose a unique name.");
            }
            Map<String,String> fields=new HashMap<>();
            if(x.has("id"))fields.put("id",x.get("id").toString());
            fields.put("oname",title);fields.put("proto",protocol.getText().toString().toLowerCase(Locale.US));
            fields.put("server",server(endpoint.getText().toString()));fields.put("username",login);fields.put("password",key);
            ui.save(6,"Save "+title+" for "+fields.get("server")+"?"+(r.secure?"":" HTTP sends these credentials in clear text."),
                Services.SYS+"set_vpn",fields,false,()->ready(data),()->{
                    JSONArray now=r.get(PATH).getJSONArray("list");
                    for(int i=0;i<now.length();i++){
                        JSONObject item=now.getJSONObject(i);boolean matches=true;
                        for(String k:fields.keySet())matches&=fields.get(k).equals(item.optString(k));
                        if(matches)return true;
                    }
                    return false;
                });
            pw.setText("");
        });
    }
}
