package com.rafaeltechhub.myxiaomirouter;

import android.app.AlertDialog;
import android.widget.LinearLayout;
import android.widget.TextView;
import java.util.*;
import java.util.regex.*;
import org.json.*;
import static com.rafaeltechhub.myxiaomirouter.Advanced.*;

/** RN02 radio configuration. Read the authenticated Wi-Fi page before offering WPS or region edits. */
final class Radios {
    private final MainActivity a;
    private final RouterClient r;
    private final LinearLayout pane;
    static final String REGION="xqsystem/country_code";
    static final String[] BANDS={"2.4 GHz","5 GHz"};

    static void render(MainActivity a){if(a.data.editable)new Radios(a);}
    private Radios(MainActivity app){
        a=app;r=a.router;
        LinearLayout card=a.card("Radio controls");
        a.button(card,"Channels and widths",false,()->a.run("Reading radios…",()->r.get(WIFI),d->{
            paneClear();
            try{edit(d);}catch(RuntimeException e){paneClear();note("Radio options unavailable. Refresh and check your firmware.");}
        }));
        a.button(card,"Wireless region",false,()->a.run("Checking region…",()->{
            JSONObject d=r.get(REGION);
            boolean editable=false;
            try{editable=regionEnabled(r.wifiPage());}catch(Exception ignored){}
            return d.put("editable",editable);
        },this::region));
        a.button(card,"Check WPS support",false,()->a.run("Checking push-button pairing…",()->wps(r.wifiPage()),this::pair));
        pane=a.box(card,false);
    }
    private void paneClear(){pane.removeAllViews();}
    private void note(String s){a.text(pane,s,13,a.muted,false);}
    private TextView choice(String label,String[] options,int index){
        note(label);
        TextView t=a.button(pane,options[index],false,()->{});t.setTag(index);
        t.setOnClickListener(v->{
            if(!a.busy)new AlertDialog.Builder(a).setTitle(label).setItems(options,(dialog,i)->{
                t.setTag(i);t.setText(options[i]);
            }).show();
        });
        return t;
    }
    static String normalize(String value){return "auto".equalsIgnoreCase(value)?"0":value;}
    static Map<String,Set<String>> options(JSONObject band){
        Map<String,Set<String>> allowed=new LinkedHashMap<>();
        JSONArray list=band.optJSONArray("available_channels");
        if(list==null)return allowed;
        for(int i=0;i<list.length();i++){
            JSONObject item=list.optJSONObject(i);
            if(item==null)continue;
            String ch=normalize(item.optString("c"));
            if(!ch.matches("0|[1-9][0-9]{0,2}")||Integer.parseInt(ch)>196)continue;
            Set<String> widths=new LinkedHashSet<>();widths.add("0");
            JSONArray w=item.optJSONArray("b");
            if(w!=null)for(int j=0;j<w.length();j++){
                String n=w.optString(j);
                if(n.matches("20|40|80|160|320"))widths.add(n);
            }
            allowed.put(ch,widths);
        }
        return allowed;
    }
    static String[][] values(JSONObject d){
        JSONArray bands=d.optJSONArray("info");
        check(bands!=null&&bands.length()==2,"Two radios required.");
        String[][] result=new String[2][3];
        for(int i=0;i<2;i++){
            JSONObject band=bands.optJSONObject(i);
            check(band!=null&&band.optString("status").matches("[01]"),"Missing radio state.");
            result[i]=new String[]{band.optString("status"),normalize(band.optString("channel")),normalize(band.optString("bandwidth"))};
        }
        return result;
    }
    static void validate(JSONObject d,String[][] settings){
        check("1".equals(settings[0][0])||"1".equals(settings[1][0]),"Keep one radio enabled.");
        for(int i=0;i<2;i++){
            String[] v=settings[i];
            Set<String> widths=options(d.optJSONArray("info").optJSONObject(i)).get(v[1]);
            check(v[0].matches("[01]")&&widths!=null&&widths.contains(v[2]),
                BANDS[i]+": choose a compatible width or Automatic.");
        }
    }
    static Map<String,String> payload(JSONObject d,String[][] settings){
        validate(d,settings);
        Map<String,String> p=new LinkedHashMap<>();
        check(d.optString("bsd").matches("[01]"),"Unknown band mode.");
        p.put("bsd",d.optString("bsd"));
        for(int i=0;i<2;i++){
            JSONObject x=d.optJSONArray("info").optJSONObject(i);
            check(x.optString("hidden").matches("[01]")&&x.opt("password") instanceof String,
                "Wireless credentials unavailable.");
            int n=i+1;
            band(p,x,n,decode(x.optString("ssid")),x.optString("password"),x.optString("encryption"),
                x.optString("txpwr"),x.optInt("hidden")==1);
            p.put("on"+n,settings[i][0]);p.put("channel"+n,settings[i][1]);p.put("bandwidth"+n,settings[i][2]);
        }
        int ch=Integer.parseInt(p.get("channel2"));
        p.put("isDFS",p.get("on2").equals("1")&&((ch>=52&&ch<=64)||p.get("bandwidth2").equals("0"))?"1":"0");
        return p;
    }
    static boolean matches(JSONObject d,String[][] settings,Map<String,String> p){
        return wifiMatches(d,p)&&Arrays.deepEquals(values(d),settings);
    }
    private void edit(JSONObject d){
        String[][] old=values(d);
        TextView[][] buttons=new TextView[2][3];
        String[][][] choices=new String[2][3][];
        for(int i=0;i<2;i++){
            JSONObject x=d.optJSONArray("info").optJSONObject(i);
            x.remove("password");
            Map<String,Set<String>> opt=options(x);
            Set<String> widths=new LinkedHashSet<>();
            for(Set<String> w:opt.values())widths.addAll(w);
            choices[i]=new String[][]{{"0","1"},opt.keySet().toArray(new String[0]),widths.toArray(new String[0])};
            a.field(pane,BANDS[i],"Active channel "+Snapshot.obj(x,"channelInfo").optString("channel","—"));
            for(int j=0;j<3;j++){
                String[] list=choices[i][j],labels=list.clone();
                for(int n=0;n<list.length;n++)labels[n]=j==0?(n==0?"Off":"On"):
                    list[n].equals("0")?"Automatic":list[n]+(j==2?" MHz":"");
                buttons[i][j]=choice(new String[]{"Radio","Channel","Width"}[j],labels,Arrays.asList(list).indexOf(old[i][j]));
            }
        }
        note("Keep the phone’s current band enabled. Changing channels may interrupt Wi-Fi.");
        a.button(pane,"Review radio changes",true,()->{
            String[][] selected=new String[2][3];
            StringBuilder details=new StringBuilder();
            for(int i=0;i<2;i++){
                details.append(BANDS[i]);
                for(int j=0;j<3;j++){
                    selected[i][j]=choices[i][j][(int)buttons[i][j].getTag()];
                    details.append(j==1?" · Channel ":" · ").append(buttons[i][j].getText());
                }
                details.append("\n");
            }
            if(Arrays.deepEquals(selected,old)){a.notice.setText("Radio settings unchanged.");return;}
            try{validate(d,selected);}catch(IllegalArgumentException e){a.notice.setText(e.getMessage());return;}
            a.confirm("Apply radio settings?",details+"\nWireless devices may disconnect. Network names and passwords will be reused.",
                ()->a.run("Applying radio settings…",()->apply(d,old,selected),message->{
                    paneClear();note(message);
                }));
        });
    }
    private String apply(JSONObject before,String[][] old,String[][] selected)throws Exception{
        JSONObject fresh=r.get(WIFI);
        if(!same(fresh,before,"bsd")||!Arrays.deepEquals(values(fresh),old))return "Radio settings changed. Reload before saving.";
        for(int i=0;i<2;i++)if(!same(fresh.optJSONArray("info").optJSONObject(i),before.optJSONArray("info").optJSONObject(i),
            "ssid encryption txpwr hidden"))return "Wireless settings changed. Reload before saving.";
        Map<String,String> p;
        try{p=payload(fresh,selected);}catch(IllegalArgumentException e){return "Could not safely reuse the current credentials or radio settings. No change sent.";}
        r.post(NET+"set_all_wifi",p);
        for(int i=1;i<=4;i++){
            Thread.sleep(i*750L);
            try{if(matches(r.get(WIFI),selected,p))return "Both radio settings verified. Refresh for current channel data.";}
            catch(java.io.IOException e){if(Thread.currentThread().isInterrupted())throw e;}
        }
        return "The router accepted the change. Reconnect and reload channels to verify before retrying.";
    }
    static boolean regionEnabled(String page){
        String clean=page.replaceAll("(?s)<!--.*?-->|/\\*.*?\\*/","");
        return Pattern.compile("<select\\b[^>]*\\bid=['\"]countrycode['\"]").matcher(clean).find()
            &&Pattern.compile("(?m)^\\s*\\$\\.pub\\(\\s*['\"]countrycode['\"]\\s*\\)").matcher(clean).find();
    }
    static Map<String,String> countries(JSONObject d){
        Map<String,String> out=new TreeMap<>();
        JSONArray list=d.optJSONArray("list");
        if(list!=null)for(int i=0;i<list.length();i++){
            JSONObject x=list.optJSONObject(i);
            if(x==null)continue;
            String code=x.optString("code");
            if(code.matches("[A-Z]{2}"))out.put(new Locale("",code).getDisplayCountry(Locale.ENGLISH)+" · "+code,code);
        }
        return out;
    }
    private void region(JSONObject d){
        paneClear();
        String active=d.optString("current","Unknown");
        Map<String,String> options=countries(d);
        if(!d.optBoolean("editable")||!options.containsValue(active)){
            a.field(pane,"Current region",active.matches("[A-Z]{2}")?new Locale("",active).getDisplayCountry(Locale.ENGLISH):"Unknown");
            note("Read only. No active region selector was found.");return;
        }
        TextView picker=choice("Country where the router operates",options.keySet().toArray(new String[0]),
            new ArrayList<>(options.values()).indexOf(active));
        a.button(pane,"Review region",false,()->{
            String code=options.get(picker.getText().toString());
            if(active.equals(code)){a.notice.setText("Already active.");return;}
            a.confirm("Set region to "+picker.getText()+"?","The router may restart and permitted channels may change.",()->
                a.run("Applying region…",()->{
                    JSONObject fresh=r.get(REGION);
                    if(!active.equals(fresh.optString("current"))||!countries(fresh).containsValue(code)||!regionEnabled(r.wifiPage()))
                        return "Region options changed. Reload before saving.";
                    r.post("xqsystem/set_country_code",Collections.singletonMap("country",code));
                    Thread.sleep(1500);
                    return code.equals(r.get(REGION).optString("current"))?"Region verified.":"Reconnect and check the region after the restart.";
                },msg->{paneClear();note(msg);}));
        });
    }

    // Only accept a simple POST to this session's advertised endpoint. Never guess a WPS path.
    static String wps(String page){
        String clean=page.replaceAll("(?is)<!--.*?-->|<(script|template|noscript|textarea|title|style)\\b[^>]*>.*?</\\1\\s*>","");
        Matcher form=Pattern.compile("(?is)<form\\s+([^>]*)>(.*?)</form\\s*>").matcher(clean);
        Set<String> hits=new HashSet<>();
        while(form.find()){
            String attrs=form.group(1).trim();
            String method="(?i:method=['\"]post['\"])";
            String action="action=['\"]__LOCAL_WIFI_API__/(?:wps_pbc|start_wps_pbc|wps)['\"]";
            if(!attrs.matches("(?:"+method+"\\s+"+action+"|"+action+"\\s+"+method+")"))continue;
            String path=attrs.split("__LOCAL_WIFI_API__/")[1].split("['\"]")[0];
            String body=form.group(2).trim().replace('\'','"');
            String mode="<input name=\"mode\" type=\"hidden\" value=\"pbc\">";
            boolean pbc=body.startsWith(mode);
            if(pbc)body=body.substring(mode.length()).trim();
            if(path.equals("wps")&&!pbc)continue;
            if(body.matches("(?is)<button(?:\\s+type=\"submit\")?>[^<>]*</button>|<input\\s+type=\"submit\"\\s*/?>"))
                hits.add(path+(pbc?":pbc":""));
        }
        return hits.size()==1?hits.iterator().next():null;
    }
    private void pair(String option){
        paneClear();
        if(option==null){note("No compatible WPS button advertised. Use Wi-Fi QR pairing instead.");return;}
        a.button(pane,"Start WPS pairing",false,()->a.confirm("Start WPS?",
            "Nearby devices may join during pairing. Have your device ready.",()->
                a.run("Starting WPS…",()->{
                    if(!option.equals(wps(r.wifiPage())))return "Pairing options changed. Check WPS again.";
                    r.post(NET+option.split(":")[0],option.endsWith(":pbc")?Collections.singletonMap("mode","pbc"):Collections.emptyMap());
                    return "Request accepted. Press WPS on your device now, then check Devices.";
                },msg->{paneClear();note(msg);})));
    }
}
