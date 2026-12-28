package com.rafaeltechhub.myxiaomirouter;

import java.util.*;
import java.util.regex.Pattern;
import org.json.*;

enum NetworkForm {
    WIFI("Wireless networks","wifi",Advanced.WIFI,"xqnetwork/set_all_wifi"),
    DHCP("DHCP server","lannetset",Advanced.DHCP,"xqnetwork/set_lan_dhcp"),
    WAN("Primary WAN","wan","xqnetwork/wan_info","xqnetwork/set_wan");

    final String title,page,read,write;
    NetworkForm(String title,String page,String read,String write){
        this.title=title;this.page=page;this.read=read;this.write=write;
    }
    static boolean advertised(String html,String endpoint){
        return html!=null&&Pattern.compile("/api/"+Pattern.quote(endpoint)+"(?=['\"?#\\s])").matcher(html).find();
    }
    static String[] dns(JSONObject reply)throws Exception{
        JSONObject d=reply.getJSONObject("info").getJSONObject("details");
        Advanced.check("dhcp".equals(d.getString("wanType")),"DHCP WAN required.");
        String peer=d.optString("peerdns");
        if(peer.equals("1"))return new String[]{"",""};
        JSONArray list=d.getJSONArray("dns");
        Advanced.check(peer.equals("0")&&list.length()>0&&list.length()<=2,"Unknown DNS.");
        for(int i=0;i<list.length();i++)Advanced.address(list.getString(i));
        return new String[]{list.getString(0),list.optString(1,"")};
    }
    boolean supports(JSONObject reply){
        try{
            if(this==WAN){
                JSONObject info=reply.getJSONObject("info"),details=info.getJSONObject("details");
                String kind=details.getString("wanType");
                if(kind.equals("dhcp"))dns(reply);
                else if(kind.equals("static")){
                    Uplinks.ip(details.getString("ipaddr"));Uplinks.mask(details.getString("netmask"));
                    Uplinks.ip(details.getString("gateway"));Uplinks.ip(details.getJSONArray("dns").getString(0));
                }else if(kind.equals("pppoe")){
                    String user=details.getString("username");
                    if(user.trim().isEmpty()||user.contains("*")||!details.optString("peerdns").matches("[01]"))return false;
                    Advanced.number(info.optString("mtu"),1280,1492);
                    Advanced.number(info.optString("special","0"),0,1);
                }else return false;
            }
            else if(this==DHCP){
                JSONObject x=reply.getJSONObject("info"),lan=x.getJSONArray("lanIp").getJSONObject(0);
                boolean wide="255.255.0.0".equals(lan.getString("mask"));
                if(x.getInt("ignore")!=0||(!wide&&!"255.255.255.0".equals(lan.getString("mask"))))return false;
                Advanced.pool(lan.getString("ip"),wide,Advanced.dhcpFields(x,wide));
            }else{
                JSONArray list=reply.getJSONArray("info");
                if(!reply.optString("bsd").matches("[01]")||list.length()!=2)return false;
                for(int i=0;i<2;i++){
                    JSONObject x=list.getJSONObject(i);
                    if(!x.optString("hidden").matches("[01]")||!x.optString("status").matches("[01]")
                        ||x.getString("ssid").trim().isEmpty()||x.getInt("ssid_len_limit")<1
                        ||!x.optString("bandwidth").matches("[0-9]+")
                        ||!Arrays.asList(Advanced.SECURITY).contains(x.getString("encryption"))
                        ||!Arrays.asList(Advanced.POWER).contains(x.getString("txpwr")))return false;
                    if(!"auto".equals(x.optString("channel")))Advanced.number(x.optString("channel"),0,196);
                }
            }
            return true;
        }catch(Exception incomplete){return false;}
    }
    static void detect(RouterClient r,Snapshot d,Map<String,String> pages){
        for(NetworkForm form:values()){
            try{
                String html=pages.get("setting/"+form.page);
                if(html==null)html=r.formPage(form);
                if(!advertised(html,form.write))continue;
                JSONObject current=r.get(form.read);
                if(!form.supports(current))continue;
                if(form==WAN){
                    String kind=current.getJSONObject("info").getJSONObject("details").getString("wanType");
                    d.wanTypes.addAll(CompatibleWan.types(html,kind));
                    if(!d.wanTypes.contains(kind))continue;
                    CompatibleWan.detectDual(r,d,html);
                }
                d.forms.add(form);
            }catch(Exception unavailable){ /* Independent page. */ }
        }
        String upgrade=pages.get("setting/upgrade");
        d.checkAdvertised=advertised(upgrade,"xqsystem/check_rom_update");
        d.uploadAdvertised=advertised(upgrade,"xqsystem/upload_rom");
        if(d.checkAdvertised){
            JSONObject reply=r.optional("xqsystem/upgrade_status");
            d.approvalDetected=advertised(upgrade,"xqsystem/flash_permission");
            if(d.approvalDetected)d.stagedVersion=CompatibleWan.staged(d,reply);
            int code=reply.optInt("status",-1);
            if(code>=0&&code<=12)d.upgradeStatus=code==3?"Downloading · "+Math.max(0,Math.min(100,reply.optInt("percent")))+"%":"Router status "+code;
        }
    }
}
