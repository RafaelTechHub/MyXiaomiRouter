package com.rafaeltechhub.myxiaomirouter;

import java.util.*;
import java.util.regex.*;
import org.json.*;

enum ModelControl {
    NAME("Router name","home","misystem/router_name","name","misystem/set_router_name","name"),
    LED("Status LED","setting/upgrade","","","misystem/led","on"),
    TWT("Target wake time","setting/wifi","xqnetwork/get_twt","status","xqnetwork/set_twt","on"),
    CHANNEL("Automatic channel adjustment","setting/wifi","xqnetwork/get_ch_adj_enable","ch_adj_en","xqnetwork/set_ch_adj_enable","ch_adj_en"),
    MLO("Multi-link operation","setting/wifi","xqnetwork/get_hostap_mlo","mlo_enable","xqnetwork/set_hostap_mlo","mlo_enable"),
    IOT("Xiaomi IoT relay","setting/wifi","xqnetwork/get_miotrelay_switch","enabled","xqnetwork/miotrelay_switch","on"),
    UPNP("UPnP port mapping","prosetting/upnp","xqsystem/upnp","status","xqsystem/upnp_switch","switch");

    final String title,page,read,key,write,param;
    ModelControl(String title,String page,String read,String key,String write,String param){
        this.title=title;this.page=page;this.read=read;this.key=key;this.write=write;this.param=param;
    }
    static boolean matches(Snapshot d,JSONObject status){
        JSONObject hw=Snapshot.obj(status,"hardware");
        Object model=hw.opt("platform");
        if(model==null||"".equals(model))model=hw.opt("model");
        return model instanceof String && hw.opt("version") instanceof String
            && d.model.equals(model)&&d.firmware.equals(hw.opt("version"))
            && !d.model.trim().isEmpty()&&!d.firmware.trim().isEmpty()
            && !"Unknown".equals(d.model)&&!"Unknown".equals(d.firmware);
    }
    boolean valid(String value){
        if(this!=NAME)return "0".equals(value)||"1".equals(value);
        return !value.isEmpty()&&value.equals(value.trim())&&value.getBytes(java.nio.charset.StandardCharsets.UTF_8).length<=31
            && !value.matches("(?s).*[\\p{Cntrl}<>&].*");
    }
    List<String> read(RouterClient r,String html)throws Exception{
        if(!Pattern.compile("/api/"+Pattern.quote(write)+"(?=['\"?#\\s])").matcher(html).find())return null;
        if(this==LED){
            Matcher tag=Pattern.compile("<[^>]+\\bid=\"ledswitch\"[^>]*>").matcher(html);
            if(!tag.find())return null;
            Matcher flag=Pattern.compile("data-on=\"([01])\"").matcher(tag.group());
            return flag.find()?Arrays.asList(flag.group(1),""):null;
        }
        JSONObject response=r.get(read);
        String value=response.optString(key,"");
        if(this==NAME){
            if(!(response.opt(key) instanceof String)||!(response.opt("locale") instanceof String)
                    ||value.trim().isEmpty()||response.getString("locale").isEmpty())return null;
            return Arrays.asList(value,response.getString("locale"));
        }
        return valid(value)?Arrays.asList(value,""):null;
    }
    static void detect(RouterClient r,Snapshot d){
        Map<String,String> pages=new HashMap<>();
        for(ModelControl control:values()){
            try{
                if(!pages.containsKey(control.page)){
                    pages.put(control.page,"");
                    pages.put(control.page,r.controlPage(control));
                }
                List<String> current=control.read(r,pages.get(control.page));
                if(current!=null)d.detected.put(control,current);
            }catch(Exception unavailable){ /* Other controls remain independent. */ }
        }
        NetworkForm.detect(r,d,pages);
    }
}
