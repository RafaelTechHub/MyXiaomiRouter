package com.rafaeltechhub.myxiaomirouter;

import android.widget.*;
import java.util.*;
import java.util.regex.*;
import java.util.concurrent.Callable;
import org.json.*;
import static com.rafaeltechhub.myxiaomirouter.WanSettings.check;

final class NetworkOptions {
    static final String NET="xqnetwork/";
    static final String[] MODES={"Automatic","DHCPv6 only","SLAAC + stateless DHCPv6","SLAAC + RDNSS"};
    final MainActivity a;
    final RouterClient r;
    final LinearLayout pane;
    NetworkOptions(MainActivity a){
        this.a=a;r=a.router;
        LinearLayout card=a.card("Advanced networking");
        LinearLayout row=a.box(card,true);
        a.button(row,"WAN1",false,()->load(1));
        if(!a.data.wan2.isEmpty())a.button(row,"WAN2",false,()->load(2));
        a.button(card,"LAN IPv6",false,()->a.run("Reading IPv6…",this::ipv6,this::edit6));
        a.button(card,"LAN IPv4 address",false,()->a.run("Reading LAN…",()->Services.lan(r),this::lan));
        pane=a.box(card,false);
        Internet6 internet=new Internet6(a,pane);
        a.button(row,"IPv6",false,internet::open);
        a.button(card,"IPv6 firewall",false,()->a.run("Reading firewall…",this::firewall,mode->{
            boolean enable=mode==0;
            a.confirm(enable?"Enable IPv6 firewall?":"Disable IPv6 firewall?",enable?"Block unsolicited inbound traffic.":"LAN clients may accept inbound internet traffic.",()->
                a.run("Updating firewall…",()->{
                    check(firewall()==mode,"Firewall changed. Refresh first.");
                    r.post(NET+"set_ipv6_firewall",Collections.singletonMap("mode",""+(1-mode)));
                    check(firewall()!=mode,"Save unconfirmed. Refresh first.");return true;
                },ok->a.notice.setText("IPv6 firewall verified.")));
        }));
    }
    static String factory(String page,int wan){
        String selector=wan==1?"btnMacRecover":"wan2_btnMacRecover";
        Matcher match=Pattern.compile("(?s)#"+selector+".{0,240}?mac:\\s*'([a-fA-F0-9:]{17})'").matcher(page);
        if(match.find())try{return Filters.address(match.group(1));}catch(Exception ignored){}
        return "";
    }
    static void validateLan(String ip,String mask,JSONArray wan)throws Exception{
        RouterClient.validateHost(ip);
        long host=Uplinks.ip(ip),bits=Uplinks.mask(mask);
        check(mask.equals("255.255.255.0")||mask.equals("255.255.0.0")&&!ip.startsWith("192.168."),"Use /24 for 192.168 networks.");
        check((host&~bits)!=0&&(host|bits)!=0xffffffffL,"Choose a host address.");
        for(int i=0;i<wan.length();i++){
            JSONObject row=wan.getJSONObject(i);
            if(row.getString("ip").equals("0.0.0.0"))continue;
            long common=bits&Uplinks.mask(row.getString("mask"));
            check((host&common)!=(Uplinks.ip(row.getString("ip"))&common),"LAN overlaps a WAN subnet.");
        }
    }
    void lan(JSONObject before){
        pane.removeAllViews();
        a.text(pane,"Router address",14,a.ink,true);
        EditText addr=a.input(pane,"LAN IPv4",before.optString("ip"),false);
        Switch wide=new Switch(a);a.styleToggle(wide);wide.setText("Use /16 instead of /24");wide.setTextColor(a.ink);wide.setMinHeight(a.dp(48));
        wide.setChecked("255.255.0.0".equals(before.optString("mask")));pane.addView(wide);
        a.button(pane,"Review LAN change",true,()->{
            String ip=addr.getText().toString().trim(),mask=wide.isChecked()?"255.255.0.0":"255.255.255.0";
            try{validateLan(ip,mask,new JSONArray());}
            catch(Exception e){a.notice.setText(e instanceof WanSettings.Problem?e.getMessage():"Enter a valid private LAN address.");return;}
            if(ip.equals(before.optString("ip"))&&mask.equals(before.optString("mask"))){a.notice.setText("Already configured.");return;}
            a.confirm("Move LAN to "+ip+"?",mask+" · All clients may disconnect. Check DHCP and reservations. Reconnect manually at the new address.",()->
                a.run("Checking for subnet conflicts…",()->{
                    JSONObject now=Services.lan(r);
                    check(now.getString("ip").equals(before.optString("ip"))&&now.getString("mask").equals(before.optString("mask")),"LAN settings changed. Refresh first.");
                    int dual=WanSettings.state(r).getInt("enable");
                    check(dual==0||dual==1,"Unknown WAN configuration.");
                    for(int i=0;i<=dual;i++){
                        JSONObject info=r.get(NET+"wan_info"+(i==0?"":"?wan_name=WAN2")).getJSONObject("info");
                        JSONArray links=info.optJSONArray("ipv4");
                        check(links!=null&&links.length()>0,"Cannot check all WAN subnets.");
                        validateLan(ip,mask,links);
                    }
                    Map<String,String> params=new HashMap<>();params.put("ip",ip);params.put("mask",mask);
                    r.change(NET+"set_lan_ip",params,true);
                    return ip;
                },next->{a.logout();a.notice.setText("Request accepted. Reconnect at "+next+" and verify the LAN.");}));
        });
    }
    int firewall()throws Exception{
        int value=r.get(NET+"get_ipv6_firewall").getInt("code");
        check(value==0||value==1,"Unknown firewall response.");return value;
    }
    static Map<String,String> speeds(String page,int wan)throws Exception{
        String id=wan==1?"speedselect":"wan2_speedselect";
        Matcher select=Pattern.compile("(?s)<select[^>]*id=\""+id+"\"[^>]*>(.*?)</select>").matcher(page);
        Map<String,String> result=new LinkedHashMap<>();
        if(select.find()){
            Matcher opt=Pattern.compile("<option[^>]*value=\"(0|100|1000|2500)\"[^>]*>").matcher(select.group(1));
            while(opt.find())result.put(opt.group(1),opt.group().contains("selected")?"yes":"no");
        }
        return result;
    }
    String mac(int wan)throws Exception{
        return Filters.address(r.get(NET+"wan_info"+(wan==2?"?wan_name=WAN2":"")).getJSONObject("info").getString("mac"));
    }
    void load(int wan){
        a.run("Reading WAN settings…",()->{
            String page=r.wanPage();
            Map<String,String> options=speeds(page,wan);
            options.put("factory",factory(page,wan));
            options.put("mac",mac(wan));return options;
        },options->{
            pane.removeAllViews();
            String old=options.remove("mac");
            a.field(pane,"WAN"+wan+" MAC",old);
            EditText value=a.input(pane,"New MAC address","",false);
            String factory=options.remove("factory");
            if(!factory.isEmpty()&&!factory.equals(old))
                a.button(pane,"Use factory MAC · "+factory,false,()->value.setText(factory));
            a.button(pane,"Clone MAC",false,()->{
                try{
                    String next=Filters.address(value.getText().toString());
                    change(wan,"MAC address",next,()->{
                        boolean dual=WanSettings.state(r).getInt("enable")==1;
                        check((wan==1||dual)&&old.equals(mac(wan))&&!next.equals(old)&&(!dual||!next.equals(mac(3-wan))),"Address in use or interface changed.");
                        return true;
                    },()->mac(wan).equals(next));
                }catch(Exception e){a.notice.setText("Enter a unicast MAC address.");}
            });
            if(!options.containsValue("yes"))return;
            a.text(pane,"Ethernet negotiation",15,a.ink,true);
            for(String speed:options.keySet()){
                boolean current=options.get(speed).equals("yes");
                String label=speed.equals("0")?"Auto negotiate":speed+" Mbps";
                a.button(pane,(current?"✓ ":"")+label,current,()->{
                    if(!current)change(wan,"link speed",speed,()->options.equals(speeds(r.wanPage(),wan)),
                        ()->"yes".equals(speeds(r.wanPage(),wan).get(speed)));
                });
            }
        });
    }
    void change(int wan,String label,String value,Callable<Boolean> before,Callable<Boolean> after){
        boolean clone=label.equals("MAC address");
        a.confirm("Change WAN"+wan+" "+label+"?",value+" · This may disconnect devices. Keep the original settings for recovery.",()->
            a.run("Checking interface…",()->{
                check(before.call(),"WAN state changed. Refresh first.");
                Map<String,String> p=new HashMap<>();
                if(wan==2)p.put("wan_name","WAN2");
                p.put(clone?"mac":"speed",value);
                r.change(NET+(clone?"mac_clone":"set_wan_speed"),p,clone);
                for(int i=0;i<3;i++){Thread.sleep(800);if(after.call())return true;}
                return false;
            },ok->{if(ok)load(wan);else a.notice.setText("Save unconfirmed. Refresh before retrying.");}));
    }
    Map<String,String> ipv6()throws Exception{
        JSONObject cfg=r.get(NET+"get_lan6_v2").getJSONObject("lan6_cfg");
        Map<String,String> p=new HashMap<>();
        check(cfg.getInt("mode")>=0&&cfg.getInt("mode")<4,"Unknown IPv6 mode.");
        p.put("mode",""+cfg.getInt("mode"));p.put("ip6assign",""+cfg.getInt("ip6assign"));return p;
    }
    void edit6(Map<String,String> old){
        pane.removeAllViews();
        a.text(pane,"Prefix length · 48 to 64",14,a.ink,true);
        EditText bits=a.input(pane,"Prefix length",old.get("ip6assign"),false);
        for(int i=0;i<4;i++){
            final int index=i;
            boolean selected=old.get("mode").equals(""+i);
            a.button(pane,(selected?"✓ ":"")+MODES[i],selected,()->{
                String prefix=bits.getText().toString().trim();
                if(!prefix.matches("4[89]|5[0-9]|6[0-4]")){a.notice.setText("Enter 48 to 64.");return;}
                Map<String,String> p=new HashMap<>();p.put("mode",""+index);p.put("ip6assign",prefix);
                a.confirm("Change LAN IPv6?",MODES[index]+" · /"+prefix+". Clients may reconnect.",()->
                    a.run("Updating IPv6…",()->{
                        check(old.equals(ipv6()),"IPv6 changed. Reload first.");
                        r.post(NET+"set_lan6_v2",p);Thread.sleep(700);
                        check(p.equals(ipv6()),"Save unconfirmed. Refresh first.");return p;
                    },result->{edit6(result);a.notice.setText("IPv6 verified.");}));
            });
        }
    }
}
