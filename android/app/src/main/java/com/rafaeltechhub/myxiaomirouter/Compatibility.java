package com.rafaeltechhub.myxiaomirouter;

import android.app.AlertDialog;
import android.widget.LinearLayout;
import java.util.*;
import org.json.JSONObject;

/** Show observed capabilities. Only an explicit check may contact Xiaomi via the router. */
final class Compatibility {
    private static final String CHECK="xqsystem/check_rom_update";

    static boolean version(String value){
        return value!=null&&value.matches("[0-9]{1,9}(\\.[0-9]{1,9}){2}");
    }
    static boolean eligible(Snapshot d){
        return d!=null&&d.model!=null&&d.model.matches("[A-Z][A-Z0-9_-]{1,23}")&&version(d.firmware);
    }
    static boolean newer(String offered,String installed){
        if(!version(offered)||!version(installed))return false;
        String[] x=offered.split("\\."),y=installed.split("\\.");
        for(int i=0;i<3;i++){
            int a=Integer.parseInt(x[i]),b=Integer.parseInt(y[i]);
            if(a!=b)return a>b;
        }
        return false;
    }
    static String offer(JSONObject response,String installed)throws WanSettings.Problem{
        String state=response.optString("needUpdate");
        if("0".equals(state))return "Xiaomi reports no newer release.";
        if(!"1".equals(state))throw new WanSettings.Problem("This router did not report an update status.");
        String next=response.optString("version");
        if(!newer(next,installed))throw new WanSettings.Problem("Could not verify a newer version. Check Xiaomi’s router interface.");
        String size=response.optString("fileSize","");
        long bytes=size.matches("[0-9]{1,18}")?Long.parseLong(size):0;
        return "Xiaomi offers "+next+(bytes>0?String.format(Locale.US," · %.1f MiB",bytes/1048576.0):"")
            +".\n\nReview the release in Xiaomi’s router interface before installing. A new version may limit app support.";
    }
    static void verify(Snapshot d,JSONObject status)throws WanSettings.Problem{
        JSONObject hw=Snapshot.obj(status,"hardware");
        if(!eligible(d)||!(d.model.equals(hw.optString("platform"))||(d.checkAdvertised&&ModelControl.matches(d,status)))||!d.firmware.equals(hw.optString("version")))
            throw new WanSettings.Problem("Could not verify the router model and firmware. Refresh before checking again.");
    }
    static String check(RouterClient router,Snapshot d)throws Exception{
        verify(d,router.get(RouterClient.STATUS));
        return offer(router.get(CHECK),d.firmware);
    }

    static Map<String,String> features(Snapshot d){
        Map<String,String> rows=new LinkedHashMap<>();
        rows.put("Router settings",d.editable?"Editable":d.detected.isEmpty()&&d.forms.isEmpty()?"Read only":(d.detected.size()+d.forms.size())+" editable");
        rows.put("Device list",d.hasClients?"Available":"No data");
        rows.put("Wi-Fi details",d.wireless.isEmpty()?"No data":"Available");
        rows.put("Dual WAN",!d.wan2.isEmpty()?"Enabled":"Single WAN".equals(d.policy)?"Off":"Unknown");
        rows.put("Adaptive balancing",!d.editable?"Unavailable":"Load balancing".equals(d.policy)?"Available":"Needs load balancing");
        if(d.editable)rows.put("Performance assessment","Load balancing".equals(d.policy)?"Compare both WANs":"Active WAN");
        rows.put("DNS benchmark",d.editable&&!d.wan2.isEmpty()?"Phone and both WANs":"Phone route");
        if(d.editable){
            rows.put("LAN and forwarding","Router → Network services");
            rows.put("Dynamic DNS","Router → Network services");
            rows.put("VPN and QoS","Single WAN".equals(d.policy)?"Available":"Requires single WAN");
        }
        for(NetworkForm form:d.forms)rows.put(form.title,"Advanced settings");
        if(!d.wanTypes.isEmpty())rows.put("Primary WAN",String.join(" / ",d.wanTypes).toUpperCase(Locale.ROOT));
        if(d.dualDetected)rows.put("Dual WAN",d.dualEnabled?"Policy editable":"Disabled");
        if(d.uploadAdvertised)rows.put("Local firmware files","Upload detected · Locked");
        if(d.approvalDetected)rows.put("Install staged firmware",d.stagedVersion==null?"No matching release":d.stagedVersion);
        if(!d.upgradeStatus.isEmpty())rows.put("Firmware update",d.upgradeStatus);
        rows.put("Firmware check",eligible(d)?"On request":"Unknown version or model");
        return rows;
    }
    static void render(MainActivity a){
        a.facts("Feature support",features(a.data));
        if(!eligible(a.data))return;
        LinearLayout card=a.card("Xiaomi firmware");
        a.text(card,"Installed "+a.data.firmware+" · Checks run only with your approval.",14,a.muted,false);
        Snapshot before=a.data;
        RouterClient router=a.router;
        if(before.stagedVersion!=null)a.button(card,"Install staged "+before.stagedVersion,false,()->
            a.confirm("Install "+before.stagedVersion+" on "+before.model+"?",
                "Only approve an update you initiated. The router will restart. Keep power connected.",()->
                a.run("Approving firmware installation…",()->{router.approveStaged(before);return true;},ok->a.logout())));
        a.button(card,"Check for firmware updates",false,()->ask(a,null));
    }
    static void prompt(MainActivity a){
        if(!a.visible||a.isFinishing()||!eligible(a.data)||a.router==null)return;
        String key="firmwarePrompt."+a.router.host+"."+a.data.model+"."+a.data.firmware;
        if(!a.prefs.getBoolean(key,false))ask(a,key);
    }
    private static void ask(MainActivity a,String key){
        RouterClient router=a.router;
        Snapshot d=a.data;
        new AlertDialog.Builder(a).setTitle("Check Xiaomi for firmware updates?")
            .setMessage(d.model+" · "+d.firmware+"\n\nYour router will contact Xiaomi over the internet once. No firmware will be downloaded or installed. You can check again under Router.")
            .setNegativeButton("Skip",null)
            .setOnDismissListener(dialog->{if(key!=null)a.prefs.edit().putBoolean(key,true).apply();})
            .setPositiveButton("Check now",(dialog,index)->{
                if(a.router!=router||a.data!=d||a.busy||!a.visible)return;
                a.run("Checking for Xiaomi firmware…",()->check(router,d),result->{
                    if(a.visible&&!a.isFinishing()&&a.router==router)new AlertDialog.Builder(a)
                        .setTitle("Firmware · "+d.model).setMessage(result).setPositiveButton("Done",null).show();
                });
            }).show();
    }
}
