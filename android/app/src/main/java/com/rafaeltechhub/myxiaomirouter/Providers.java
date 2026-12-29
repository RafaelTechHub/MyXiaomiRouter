package com.rafaeltechhub.myxiaomirouter;

import android.app.AlertDialog;
import android.widget.*;
import org.json.*;
import java.net.IDN;
import java.util.*;
import static com.rafaeltechhub.myxiaomirouter.Advanced.*;

final class Providers {
    static final String[] NAMES={"Oray","No-IP","3322.org","Alibaba Cloud","Tencent DNSPod","Huawei Cloud","Baidu Cloud","Cloudflare","DynDNS"};
    static final String[] FAMILY={"IPv4","IPv6","IPv4 and IPv6"};
    final Services ui;
    final MainActivity a;
    final RouterClient r;
    Providers(Services ui){this.ui=ui;a=ui.a;r=ui.r;}
    static String domain(String value){
        String name=IDN.toASCII(value.trim().toLowerCase(Locale.ROOT),IDN.USE_STD3_ASCII_RULES);
        if(name.endsWith("."))name=name.substring(0,name.length()-1);
        check(name.length()<=253&&name.contains(".")&&!name.matches(".*\\.[0-9]+")&&!name.startsWith("."),"Enter a valid DNS hostname.");
        return name;
    }
    static JSONObject lookup(JSONObject data,int id)throws Exception{
        JSONArray list=data.getJSONArray("list");
        for(int i=0;i<list.length();i++)if(list.getJSONObject(i).getInt("id")==id)return list.getJSONObject(i);
        return null;
    }
    JSONObject find(int id)throws Exception{return lookup(r.get(NET+"ddns"),id);}
    void show(JSONObject data)throws Exception{
        ui.title("Dynamic DNS");
        ui.button("Reload provider service",()->a.confirm("Reload Dynamic DNS","Refresh the router’s provider service now?",()->
            a.run("Reloading…",()->r.change(NET+"ddns_reload",Collections.emptyMap(),true),result->ui.load(4))));
        ui.note("Use a limited provider token where possible. The router stores your credentials.");
        JSONArray list=data.getJSONArray("list");
        for(int i=0;i<list.length();i++){
            JSONObject x=list.getJSONObject(i);
            int id=x.getInt("id"),on=x.getInt("enabled");
            String host=x.getString("domain");
            if(id<1||id>NAMES.length||on<0||on>1)continue;
            Map<String,String> key=Collections.singletonMap("id",""+id);
            ui.title(NAMES[id-1]+" · "+host);
            ui.note(on==0?"Disabled":x.optInt("status")==1?"Connected":"Enabled · connection unconfirmed");
            Map<String,String> fields=new HashMap<>(key);fields.put("on",""+(1-on));
            String operation=on==1?"Disable":"Enable";
            ui.button(operation,()->ui.save(4,operation+" "+host+"?",NET+"ddns_switch",fields,true,
                ()->same(x,find(id),"domain enabled"),()->{JSONObject now=find(id);return now!=null&&now.getInt("enabled")==1-on;}));
            ui.button("Delete profile",()->ui.save(4,"Delete "+host+"?",NET+"ddns_del",key,true,
                ()->same(x,find(id),"domain enabled"),()->find(id)==null));
            ui.button("Edit profile",()->a.run("Reading profile…",()->r.post(NET+"ddns_get_server",key),
                current->form(data,current,id)));
        }
        ui.button("New profile",()->form(data,new JSONObject(),0));
    }
    TextView choose(String label,String[] options,int initial){
        ui.note(label);
        TextView field=a.button(ui.pane,options[Math.max(0,Math.min(initial,options.length-1))],false,()->{});
        field.setOnClickListener(v->{if(!a.busy)new AlertDialog.Builder(a).setTitle(label).setItems(java.util.Arrays.stream(options).map(a::wanText).toArray(String[]::new),(d,i)->field.setText(options[i])).show();});
        return field;
    }
    void form(JSONObject data,JSONObject x,int existing){
        ui.pane.removeAllViews();
        ((ScrollView)a.body.getParent()).scrollTo(0,0);
        ui.title(existing==0?"New DDNS profile":NAMES[existing-1]);
        TextView provider=existing==0?choose("Provider",NAMES,1):null;
        EditText host=ui.field("Hostname",x.optString("domain"));
        EditText user=ui.field("Username (skip for Cloudflare)","");
        ui.note("Provider password or token"+(r.secure?"":" · HTTP sends this in clear text"));
        EditText secret=a.input(ui.pane,"Re-enter credential","",true);
        TextView wan=choose("Uplink",a.data.wan2.isEmpty()?new String[]{"WAN1"}:new String[]{"WAN1","WAN2"},
            x.optString("wanindex").equals("WAN2")?1:0);
        TextView family=choose("Records",FAMILY,x.optInt("iptype"));
        EditText minutes=ui.field("Check interval (minutes)",x.optString("checkinterval","5"));
        EditText hours=ui.field("Force update (hours)",x.optString("forceinterval","1"));
        ui.button("Review profile",()->{
            int id=existing==0?Arrays.asList(NAMES).indexOf(provider.getText().toString())+1:existing;
            int type=Arrays.asList(FAMILY).indexOf(family.getText().toString());
            String target=domain(host.getText().toString()),link=wan.getText().toString();
            check(existing!=0||lookup(data,id)==null,"Edit the existing provider instead.");
            check(link.equals("WAN1")||type==0,"WAN2 only supports IPv4.");
            String login=id==8?"Bearer":user.getText().toString().trim(),password=secret.getText().toString();
            check(!login.isEmpty()&&!password.isEmpty(),"Enter credentials.");
            Map<String,String> p=new LinkedHashMap<>();
            p.put("id",""+id);p.put("iptype",""+type);p.put("domain",target);p.put("wanindex",link);
            p.put("checkinterval",""+number(minutes.getText().toString(),1,9999));
            p.put("forceinterval",""+number(hours.getText().toString(),1,9999));
            p.put("username",login);p.put("password",password);
            if(existing==0)p.put("enable","1");
            ui.save(4,"Register "+target+" with "+NAMES[id-1]+" on "+link+"? This shares your WAN address with the provider."+
                (r.secure?"":" HTTP sends credentials in clear text."),NET+(existing==0?"ddns_add":"ddns_edit"),p,false,()->{
                    if(link.equals("WAN2")&&ui.single())return false;
                    if(type!=0&&r.get(NET+"get_wan6_v2").getJSONObject("wan6_cfg").optString("ipv6_mode","off").equals("off"))return false;
                    JSONObject prior=find(id);
                    return existing==0?prior==null:same(prior,lookup(data,id),"enabled domain")&&
                        same(x,r.post(NET+"ddns_get_server",Collections.singletonMap("id",""+id)),"domain wanindex checkinterval forceinterval iptype");
                },()->{
                    JSONObject row=find(id);
                    if(row==null||existing==0&&row.optInt("enabled")!=1)return false;
                    JSONObject current=r.post(NET+"ddns_get_server",Collections.singletonMap("id",""+id));
                    for(String k:new String[]{"username","domain","wanindex","iptype","checkinterval","forceinterval"})
                        if(!p.get(k).equals(current.optString(k)))return false;
                    return true;
                });
            secret.setText("");
        });
    }
}
