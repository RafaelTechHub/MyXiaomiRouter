package com.rafaeltechhub.myxiaomirouter;

import android.widget.EditText;
import java.util.*;
import org.json.*;
import static com.rafaeltechhub.myxiaomirouter.Advanced.NET;

final class Filters {
    final Services ui;
    final int page,mode;
    final boolean admin,on;
    final Set<String> members;
    final String self;
    static String path(int page){return page==9?"misystem/web_access_info":NET+"wifi_macfilter_info";}
    static String address(String mac)throws JSONException{
        return Services.mac(new JSONObject().put("mac",mac.trim().replace('-',':')));
    }
    static Set<String> list(JSONObject data,boolean admin)throws JSONException{
        Set<String> set=new LinkedHashSet<>();
        JSONArray rows=data.optJSONArray(admin?"list":"macfilter");
        if(rows==null&&admin)throw new JSONException("Missing authorized clients");
        if(rows!=null)for(int i=0;i<rows.length();i++)
            set.add(admin?address(rows.getString(i)):Services.mac(rows.getJSONObject(i)));
        return set;
    }
    Filters(Services ui,int page,JSONObject data)throws Exception{
        this.ui=ui;this.page=page;admin=page==9;
        int enabled=data.getInt(admin?"open":"enable");
        mode=admin?1:data.getInt("model");
        if((enabled&~1)!=0||(mode&~1)!=0)throw new JSONException("Unknown filter mode");
        on=enabled==1;members=list(data,admin);
        String id="";
        try{id=address(ui.r.clientMac);}catch(Exception ignored){}
        self=id;
    }
    Filters current()throws Exception{return new Filters(ui,page,ui.read(page));}
    static boolean safe(String self,int mode,Set<String> set){
        return !self.isEmpty()&&set.contains(self)==(mode==1);
    }
    void apply(boolean enable,int model,String mac,boolean remove,String name){
        Set<String> expected=new LinkedHashSet<>(members);
        Map<String,String> p=new LinkedHashMap<>();
        String endpoint=admin?"misystem/web_access_opt":NET+"set_wifi_macfilter";
        if(admin)p.put("open",enable?"1":"0");else p.put("model",""+model);
        if(mac!=null){
            if(!(remove?expected.remove(mac):expected.add(mac)))throw new IllegalArgumentException("Device list already matches.");
            if(!admin)endpoint=NET+(remove?"edit_device":"manually_add");
            p.put("mac",mac);p.put(admin?"opt":"option",remove?"1":"0");
            if(!admin&&!remove){
                if(name.isEmpty()||name.length()>100||name.matches("(?s).*[\\p{Cntrl}<>].*"))throw new IllegalArgumentException("Enter a short device name.");
                p.put("name",name);
            }
        }else if(!admin)p.put("enable",enable?"1":"0");
        if(enable&&!safe(self,model,expected))throw new IllegalArgumentException("Keep this phone authorized. Check the phone MAC and list first.");
        String detail=mac==null?(enable?"Enable":"Select or disable"):(remove?"Remove ":"Add ")+mac+" in";
        ui.save(page,detail+(admin?" admin access":" Wi-Fi "+(model==1?"allow list":"block list"))+". This may disconnect devices.",endpoint,p,!admin,
            ()->matches(current(),on,mode,members),()->matches(current(),enable,model,expected));
    }
    boolean matches(Filters now,boolean enabled,int model,Set<String> set){
        return now.on==enabled&&now.mode==model&&now.members.equals(set);
    }
    void show(){
        ui.title((admin?"Admin access":mode==1?"Wi-Fi allow list":"Wi-Fi block list")+(on?" · On":" · Off"));
        ui.note("This phone · "+(self.isEmpty()?"Unknown":self));
        ui.note(mode==1?"Only listed devices are allowed when enabled.":"Listed devices are blocked when enabled.");
        ui.button(on?"Disable filter":"Enable filter",()->apply(!on,mode,null,false,""));
        if(!admin&&!on)ui.button(mode==1?"Use block list":"Use allow list",()->{
            Map<String,String> p=new HashMap<>();p.put("model",""+(1-mode));p.put("enable","0");
            ui.save(page,"Switch lists with filtering off.",NET+"set_wifi_macfilter",p,true,
                ()->matches(current(),false,mode,members),()->{Filters f=current();return !f.on&&f.mode!=mode;});
        });
        for(String id:members)ui.button("Remove "+id,()->apply(on,mode,id,true,""));
        if(admin&&!on){ui.note("To enable restrictions, this phone must already be on the router's allowed list.");return;}
        EditText id=ui.field("Client MAC",mode==1&&!members.contains(self)?self:"");
        EditText label=admin?null:ui.field("Device name","");
        ui.button("Add to list",()->apply(on,mode,address(id.getText().toString()),false,admin?"":label.getText().toString().trim()));
    }
}
