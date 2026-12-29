package com.rafaeltechhub.myxiaomirouter;

import java.net.*;
import java.util.*;
import android.widget.*;
import android.app.AlertDialog;
import org.json.*;
import static com.rafaeltechhub.myxiaomirouter.WanSettings.check;

final class Internet6 {
    static final String[] MODES={"native","dhcpv6","pi_relay","static","pppoev6","off"};
    static final String[] LABELS={"Native","DHCPv6","Passthrough","Static IPv6","PPPoE IPv6","Disabled"};
    final MainActivity a;
    final RouterClient r;
    final LinearLayout pane;
    Internet6(MainActivity a,LinearLayout pane){this.a=a;r=a.router;this.pane=pane;}
    static String address(String s)throws Exception{
        check(s.matches("[0-9a-fA-F:]{2,39}")&&s.contains(":"),"Enter an IPv6 address.");
        InetAddress ip=InetAddress.getByName(s);
        check(ip instanceof Inet6Address&&!ip.isMulticastAddress()&&!ip.isLoopbackAddress()&&!ip.isAnyLocalAddress(),"Enter a unicast IPv6 address.");
        return ip.getHostAddress();
    }
    static Map<String,String> payload(String mode,Map<String,String> values,String protocol)throws Exception{
        check(Arrays.asList(MODES).contains(mode),"Unknown IPv6 mode.");
        Map<String,String> p=new LinkedHashMap<>();p.put("ipv6_mode",mode);
        if(mode.equals("native")||mode.equals("off"))return p;
        p.put("automode","0");
        if(mode.equals("pi_relay")){
            check(!protocol.equalsIgnoreCase("pppoe"),"Passthrough cannot use IPv4 PPPoE.");return p;
        }
        String primary=values.get("dns1"),secondary=values.get("dns2");
        boolean manual=!primary.isEmpty(),fixed=mode.equals("static");
        check(manual||(!fixed&&secondary.isEmpty()),"Enter primary IPv6 DNS first.");
        if(manual){p.put("dns1",address(primary));p.put("dns2",secondary.isEmpty()?"":address(secondary));}
        if(fixed){
            p.put("ip6addr",address(values.get("ip6addr")));p.put("ip6gw",address(values.get("ip6gw")));
            check(!p.get("ip6addr").equals(p.get("ip6gw")),"Gateway and address must differ.");
        }else{
            p.put("autosetipv6",manual?"1":"0");
            p.put("nat6_enabled",values.get("nat6_enabled"));
            if(mode.equals("pppoev6")){
                boolean reuse="1".equals(values.get("use_pppoev4"));
                p.put("use_pppoev4",reuse?"1":"0");
                if(reuse)check(protocol.equalsIgnoreCase("pppoe"),"IPv4 PPPoE is required to reuse credentials.");
                else for(String key:new String[]{"ipv6DialAccount","ipv6DialPassword"}){
                    String value=values.get(key);check(!value.isEmpty()&&value.length()<=128,"Enter PPPoE credentials.");p.put(key,value);
                }
            }
        }
        if(fixed||"1".equals(p.get("nat6_enabled"))){
            String bits=values.get("ip6prefixlen"),prefix=address(values.get("ip6prefix"));
            check(bits.matches("4[89]|5[0-9]|6[0-4]"),"Enter prefix length 48 to 64.");
            byte[] bytes=InetAddress.getByName(prefix).getAddress();
            for(int i=Integer.parseInt(bits);i<128;i++)check((bytes[i/8]&(128>>(i%8)))==0,"Clear host bits in the IPv6 prefix.");
            p.put("ip6prefix",prefix);p.put("ip6prefixlen",bits);
        }
        return p;
    }
    static boolean matches(JSONObject cfg,Map<String,String> p)throws Exception{
        for(String k:new String[]{"ipv6_mode","ip6prefixlen","nat6_enabled","use_pppoev4"})
            if(p.containsKey(k)&&!p.get(k).equals(cfg.optString(k)))return false;
        for(String k:new String[]{"ip6addr","ip6gw","ip6prefix"})
            if(p.containsKey(k)&&!p.get(k).equals(address(cfg.getString(k))))return false;
        if(p.containsKey("dns1")){
            List<String> dns=new ArrayList<>();
            JSONArray list=cfg.getJSONArray("dns");
            for(int i=0;i<list.length();i++)if(!list.optString(i).isEmpty())dns.add(address(list.getString(i)));
            if(!dns.equals(p.get("dns2").isEmpty()?Collections.singletonList(p.get("dns1")):Arrays.asList(p.get("dns1"),p.get("dns2"))))return false;
        }
        if("0".equals(p.get("autosetipv6"))&&cfg.optInt("peerdns")!=1)return false;
        return !p.containsKey("ipv6DialAccount")||p.get("ipv6DialAccount").equals(cfg.optString("username"));
    }
    JSONObject read()throws Exception{return r.get("xqnetwork/get_wan6_v2").getJSONObject("wan6_cfg");}
    String protocol()throws Exception{return r.get("xqnetwork/wan_info").getJSONObject("info").getJSONObject("details").getString("wanType");}
    void open(){
        a.run("Reading IPv6…",()->new JSONObject[]{read(),new JSONObject().put("type",protocol())},rows->{
            JSONObject old=rows[0];String current=old.optString("ipv6_mode");
            new AlertDialog.Builder(a).setTitle("WAN IPv6").setSingleChoiceItems(LABELS,Arrays.asList(MODES).indexOf(current),
                (dialog,index)->{dialog.dismiss();edit(index,old,rows[1].optString("type"));}).setNegativeButton("Cancel",null).show();
        });
    }
    void edit(int index,JSONObject old,String protocol){
        pane.removeAllViews();String mode=MODES[index];
        a.text(pane,LABELS[index],16,a.ink,true);
        Map<String,EditText> fields=new HashMap<>();
        Map<String,Switch> toggles=new HashMap<>();
        if(index==1||index==3||index==4){
            if(index==4){
                toggle(toggles,"use_pppoev4","Use IPv4 PPPoE login",old);
                add(fields,"ipv6DialAccount","Separate PPPoE user",old.optString("username"));
                add(fields,"ipv6DialPassword","Separate PPPoE password","");
            }
            if(index==3){
                add(fields,"ip6addr","WAN IPv6 address",old.optString("ip6addr"));
                add(fields,"ip6gw","IPv6 gateway",old.optString("ip6gw"));
            }else toggle(toggles,"nat6_enabled","NAT6",old);
            add(fields,"ip6prefix","Network prefix (static or NAT6)",old.optString("ip6prefix"));
            add(fields,"ip6prefixlen","Prefix length",old.optString("ip6prefixlen","64"));
            JSONArray dns=old.optJSONArray("dns");
            for(int i=0;i<2;i++)add(fields,"dns"+(i+1),"IPv6 DNS "+(i+1),dns==null||old.optInt("peerdns")==1?"":dns.optString(i));
        }
        a.button(pane,"Review IPv6",true,()->{
            Map<String,String> values=new HashMap<>();
            fields.forEach((k,v)->values.put(k,k.endsWith("Password")?v.getText().toString():v.getText().toString().trim()));
            toggles.forEach((k,v)->values.put(k,v.isChecked()?"1":"0"));
            try{
                Map<String,String> p=payload(mode,values,protocol);
                a.confirm("Set WAN IPv6 to "+LABELS[index]+"?","Clients may disconnect."+(r.secure?"":" HTTP sends settings in clear text."),()->
                    a.run("Applying IPv6…",()->{
                        check(protocol.equals(protocol())&&read().toString().equals(old.toString()),"Configuration changed. Refresh first.");
                        r.post("xqnetwork/set_wan6_v2",p);Thread.sleep(1000);
                        check(matches(read(),p),"Save unconfirmed. Refresh before retrying.");return true;
                    },ok->{pane.removeAllViews();a.notice.setText("WAN IPv6 verified.");}));
            }catch(Exception e){a.notice.setText(e instanceof WanSettings.Problem?e.getMessage():"Check IPv6 addresses.");}
        });
    }
    void toggle(Map<String,Switch> map,String key,String label,JSONObject old){
        Switch v=new Switch(a);a.styleToggle(v);v.setText(label);v.setTextColor(a.ink);v.setMinHeight(a.dp(48));
        v.setChecked(old.optInt(key)==1);pane.addView(v);map.put(key,v);
    }
    void add(Map<String,EditText> map,String key,String label,String value){
        a.text(pane,label,13,a.ink,false);map.put(key,a.input(pane,label,value,key.endsWith("Password")));
    }
}
