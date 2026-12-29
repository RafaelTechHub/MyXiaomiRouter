package com.rafaeltechhub.myxiaomirouter;

import android.app.AlertDialog;
import android.widget.*;
import java.io.*;
import java.nio.charset.StandardCharsets;
import java.time.*;
import java.util.*;
import java.util.regex.*;
import java.util.zip.GZIPInputStream;
import org.json.*;
import static com.rafaeltechhub.myxiaomirouter.WanSettings.check;

/** Read only on demand. Router logs are filtered in memory and never extracted to storage. */
final class Administration {
    static final String SMART="xqsmarthome/request_smartcontroller", ONCE="执行一次";
    static final String[] DAYS={"Sun","Mon","Tue","Wed","Thu","Fri","Sat"};
    static final String[] PLACES={
        "",
        "UTC-12 International Date Line West",
        "UTC-11 Midway, Pago Pago",
        "UTC-11 Niue",
        "UTC-10 Adak",
        "UTC-10 Hawaii\u2013Aleutian Standard Time",
        "UTC-10 Honolulu",
        "UTC-10 Rarotonga, Tahiti",
        "UTC-9:30 Marquesas Islands",
        "UTC-9 Anchorage, Juneau, Sitka",
        "UTC-9 Alaska",
        "UTC-9 Gambier Islands",
        "UTC-8 Los Angeles, Vancouver, Tijuana",
        "UTC-8 Pacific Time (US & Canada)",
        "UTC-8 Pitcairn Islands",
        "UTC-7 Denver, Boise, Edmonton",
        "UTC-7 Mountain Time (US & Canada)",
        "UTC-7 Chihuahua, Mazatl\u00e1n",
        "UTC-7 Phoenix, Hermosillo",
        "UTC-6 Mexico City, Monterrey",
        "UTC-6 Belize, Costa Rica, Guatemala",
        "UTC-6 Chicago, Winnipeg",
        "UTC-6 Central Time (US & Canada)",
        "UTC-6 Easter Island",
        "UTC-6 Gal\u00e1pagos",
        "UTC-5 Canc\u00fan, Jamaica, Panama",
        "UTC-5 Bogot\u00e1, Lima, Rio Branco",
        "UTC-5 New York, Toronto, Detroit",
        "UTC-5 Eastern Time (US & Canada)",
        "UTC-5 Havana",
        "UTC-4 Puerto Rico, Santo Domingo",
        "UTC-4 Asunci\u00f3n",
        "UTC-4 Campo Grande, Caracas, La Paz",
        "UTC-4 Halifax, Bermuda",
        "UTC-4 Atlantic Time (Canada)",
        "UTC-4 Santiago",
        "UTC-4 Cuiab\u00e1",
        "UTC-3:30 St. John\u2019s",
        "UTC-3:30 Newfoundland",
        "UTC-3 Buenos Aires, Macei\u00f3, Montevideo",
        "UTC-3 Greenland",
        "UTC-3 Nuuk",
        "UTC-3 Miquelon",
        "UTC-3 Bras\u00edlia, S\u00e3o Paulo",
        "UTC-2 Fernando de Noronha, South Georgia",
        "UTC-1 Cape Verde",
        "UTC-1 Azores, Scoresbysund",
        "UTC+0 Dakar, Monrovia, Reykjav\u00edk",
        "UTC+0 Coordinated Universal Time",
        "UTC+0 Lisbon, Canary Islands",
        "UTC+0 London, Jersey, Isle of Man",
        "UTC+1 Abuja, Algiers, Tunis",
        "UTC+1 Lagos, Kinshasa",
        "UTC+1 Casablanca, Laayoune",
        "UTC+1 Berlin, Madrid, Paris, Rome",
        "UTC+1 Dublin",
        "UTC+2 Amman",
        "UTC+2 Beirut",
        "UTC+2 Harare, Gaborone",
        "UTC+2 Cairo, Tripoli, Kaliningrad",
        "UTC+2 Chi\u0219in\u0103u",
        "UTC+2 Damascus",
        "UTC+2 Athens, Bucharest, Helsinki, Kyiv",
        "UTC+2 Gaza, Hebron",
        "UTC+2 Jerusalem",
        "UTC+2 Johannesburg, Maseru",
        "UTC+2 Troll Station",
        "UTC+3 Addis Ababa, Nairobi",
        "UTC+3 Moscow, Simferopol",
        "UTC+3 Baghdad, Riyadh, Istanbul",
        "UTC+3:30 Tehran",
        "UTC+4 Dubai, Mauritius",
        "UTC+4 Tbilisi",
        "UTC+4:30 Kabul",
        "UTC+5 Karachi",
        "UTC+5 Tashkent, Yekaterinburg",
        "UTC+5:30 Colombo",
        "UTC+5:30 Mumbai, New Delhi, Kolkata",
        "UTC+5:45 Kathmandu",
        "UTC+6 Dhaka, Almaty, Omsk",
        "UTC+6:30 Yangon, Cocos Islands",
        "UTC+7 Bangkok, Hanoi, Ho Chi Minh City",
        "UTC+7 Jakarta, Pontianak",
        "UTC+8 Singapore, Kuala Lumpur",
        "UTC+8 Beijing, Hong Kong, Chongqing",
        "UTC+8 Shanghai, Taipei, Macau",
        "UTC+8 Makassar",
        "UTC+8 Manila",
        "UTC+8 Perth",
        "UTC+8:45 Eucla",
        "UTC+9 Dili, Yakutsk, Palau",
        "UTC+9 Jayapura",
        "UTC+9 Seoul, Pyongyang",
        "UTC+9 Tokyo, Osaka, Sapporo",
        "UTC+9:30 Adelaide, Broken Hill",
        "UTC+9:30 Darwin",
        "UTC+10 Brisbane, Lindeman",
        "UTC+10 Sydney, Melbourne, Hobart",
        "UTC+10 Vladivostok, Port Moresby",
        "UTC+10 Guam, Saipan",
        "UTC+10:30 Australian Far Eastern Time",
        "UTC+11 Lord Howe Island",
        "UTC+11 Magadan, Sakhalin",
        "UTC+11 Solomon Islands, New Caledonia",
        "UTC+11:30 Norfolk Island",
        "UTC+12 Funafuti, Nauru, Majuro",
        "UTC+12 Fiji",
        "UTC+12 Auckland, Wellington",
        "UTC+12:45 Chatham Islands",
        "UTC+13 Samoa",
        "UTC+13 Tongatapu, Fakaofo",
        "UTC+14 Kiritimati"
    };
    static final Pattern ZONE=Pattern.compile(
        "\"index\"\\s*:\\s*\"([\\d.]+)\"\\s*,\\s*\"name\"\\s*:\\s*\"\\((UTC[0-9:+-]+)\\)[^\"]*\"\\s*,\\s*\"timezone\"\\s*:\\s*\"([^\"\\p{Cntrl}]{1,160})\"");
    static List<String[]> zones(String html){
        List<String[]> choices=new ArrayList<>();
        Matcher match=ZONE.matcher(html.substring(Math.max(0,html.lastIndexOf("TIMEZONEMAP = ["))));
        while(match.find()&&choices.size()<200){
            String id=match.group(1), offset=match.group(2), city="Router option "+id;
            if(id.matches("2\\.[1-9][0-9]{0,2}")){
                int i=Integer.parseInt(id.substring(2));
                if(i<PLACES.length&&PLACES[i].startsWith(offset+" ")) city=PLACES[i].substring(offset.length()+1);
            }
            choices.add(new String[]{id,match.group(3),city+" ("+offset+")"});
        }
        return choices;
    }
    static JSONObject clock(RouterClient r)throws Exception{return r.get("misystem/sys_time").getJSONObject("time");}
    static LocalDateTime local(JSONObject t)throws Exception{
        return LocalDateTime.of(t.getInt("year"),t.getInt("month"),t.getInt("day"),t.getInt("hour"),t.getInt("min"),t.getInt("sec"));
    }
    static void chooseZone(MainActivity a,RouterClient r,JSONObject now,List<String[]> zones){
        String[] labels=new String[zones.size()];
        int selected=-1;
        String previous=now.optString("index");
        for(int i=0;i<labels.length;i++){
            labels[i]=zones.get(i)[2];
            if(zones.get(i)[0].equals(previous))selected=i;
        }
        new AlertDialog.Builder(a).setTitle("Router time · "+String.format(Locale.US,"%02d:%02d",now.optInt("hour"),now.optInt("min"))).setSingleChoiceItems(labels,selected,(dialog,index)->{
            dialog.dismiss();
            String[] zone=zones.get(index);
            if(zone[0].equals(previous))return;
            a.confirm("Change time zone?",zone[2]+"\nSchedules will follow the new local time.",()->
                a.run("Saving time zone…",()->{
                    check(previous.equals(clock(r).optString("index")),"Time zone changed. Reload the list.");
                    Map<String,String> form=new HashMap<>();
                    form.put("timezone",zone[1]);form.put("index",zone[0]);
                    r.post("misystem/set_sys_time",form);
                    for(int i=0;i<3;i++){
                        Thread.sleep(650);
                        if(zone[0].equals(clock(r).optString("index")))return zone[2];
                    }
                    throw new WanSettings.Problem("Time zone unconfirmed. Refresh before retrying.");
                },value->a.notice.setText("Time zone verified · "+value)));
        }).setNegativeButton("Cancel",null).show();
    }
    static long next(String hhmm,LocalDateTime now,long epochMillis){
        LocalDateTime target=now.toLocalDate().atTime(LocalTime.parse(hhmm));
        if(!target.isAfter(now))target=target.plusDays(1);
        return (epochMillis/1000+Duration.between(now,target).getSeconds())*1000;
    }
    static JSONObject payload(int id,String command,String hhmm,String repeat,boolean enabled,long once)throws Exception{
        check(id>=30010&&id<=30019&&Arrays.asList("scene_setting","scene_update","scene_delete").contains(command),"Invalid schedule.");
        check(hhmm.matches("(?:[01]\\d|2[0-3]):[0-5]\\d"),"Enter router time in HH:MM format.");
        LocalTime at=LocalTime.parse(hhmm);
        check(once>0||(once==0&&repeat.matches("[0-6](,[0-6]){0,6}")),"Select a day for the weekly schedule.");
        JSONObject timer=new JSONObject().put("enabled",enabled).put("time",hhmm+":00")
            .put("repeat",once>0?ONCE:repeat).put("utc_time",once);
        JSONObject action=new JSONObject().put("delay",0).put("extra",new JSONObject().put("duration",
            (1440+480-at.toSecondOfDay()/60)%1440*60000)).put("keyName","重启计划").put("name","MiWiFi 2.0")
            .put("payload",new JSONObject()).put("thirdParty","xmrouter").put("type","normal_reboot");
        return new JSONObject().put("command",command).put("id",String.valueOf(id))
            .put("launch",new JSONObject().put("timer",timer)).put("action_list",new JSONArray().put(action)).put("name","重启计划");
    }
    static Map<Integer,JSONObject> schedules(RouterClient r)throws Exception{
        JSONObject request=new JSONObject().put("command","get_multiple_scene_setting").put("start_id",30010).put("end_id",30019);
        JSONArray rows=r.post(SMART,Collections.singletonMap("payload",request.toString())).getJSONArray("scene_list");
        Map<Integer,JSONObject> result=new TreeMap<>();
        for(int i=0;i<rows.length();i++){
            JSONObject scene=rows.getJSONObject(i);
            int id=scene.getInt("id");
            check(id>=30010&&id<=30019&&!result.containsKey(id),"Unexpected schedule slot.");
            result.put(id,scene.getJSONObject("launch").getJSONObject("timer"));
        }
        return result;
    }
    static boolean same(JSONObject old,JSONObject now)throws Exception{
        if(old==null||now==null)return old==now;
        return old.getString("time").equals(now.getString("time"))&&old.getBoolean("enabled")==now.getBoolean("enabled")
            &&old.optLong("utc_time")==now.optLong("utc_time")&&
            (old.optLong("utc_time")>0||old.getString("repeat").equals(now.getString("repeat")));
    }
    static void edit(MainActivity a,RouterClient r,int id,JSONObject old){
        LinearLayout panel=new LinearLayout(a);panel.setOrientation(LinearLayout.VERTICAL);
        panel.setPadding(a.dp(18),0,a.dp(18),0);panel.setBackgroundColor(a.panel);
        String value=old==null?"04:00":old.optString("time");
        EditText time=a.input(panel,"HH:MM · router time",value.substring(0,Math.min(5,value.length())),false);
        CheckBox active=new CheckBox(a),single=new CheckBox(a);
        for(CheckBox box:new CheckBox[]{active,single}){panel.addView(box);a.styleToggle(box);}
        active.setText("Enabled");active.setChecked(old==null||old.optBoolean("enabled"));
        single.setText("Once · next occurrence");
        String frequency=old==null?"0,1,2,3,4,5,6":old.optString("repeat");
        single.setChecked(old!=null&&(old.optLong("utc_time")>0||frequency.equals(ONCE)||frequency.isEmpty()));
        CheckBox[] days=new CheckBox[7];
        LinearLayout first=a.box(panel,true),second=a.box(panel,true);
        for(int i=0;i<7;i++){
            CheckBox day=days[i]=new CheckBox(a);a.styleToggle(day);
            (i<4?first:second).addView(day);day.setTextColor(a.ink);day.setText(DAYS[i]);day.setTextSize(12);
            day.setChecked(frequency.contains(""+i));day.setEnabled(!single.isChecked());
        }
        single.setOnCheckedChangeListener((b,state)->{for(CheckBox day:days)day.setEnabled(!state);});
        MainActivity.Done<Boolean> submit=remove->{
            String hhmm=remove?value.substring(0,5):time.getText().toString().trim();
            boolean once=single.isChecked(),on=active.isChecked();
            List<String> selected=new ArrayList<>();
            for(int i=0;i<7;i++)if(days[i].isChecked())selected.add(""+i);
            String repeat=String.join(",",selected);
            a.confirm(remove?"Delete restart?":"Save restart at "+hhmm+"?",remove?"Remove this restart schedule?":
                "Router local time · "+(on?(once?"once":"weekly"):"disabled")+". A restart disconnects all devices.",()->
                a.run("Verifying restart schedule…",()->{
                    check(same(old,schedules(r).get(id)),"Schedule changed. Reload before editing.");
                    check(hhmm.matches("(?:[01]\\d|2[0-3]):[0-5]\\d"),"Enter router time in HH:MM format.");
                    long ms=remove?old.optLong("utc_time"):once?next(hhmm,local(clock(r)),System.currentTimeMillis()):0;
                    JSONObject request=payload(id,remove?"scene_delete":old==null?"scene_setting":"scene_update",hhmm,
                        remove?(frequency.equals(ONCE)||frequency.isEmpty()?"0":frequency):repeat,remove?old.getBoolean("enabled"):on,ms);
                    r.post(SMART,Collections.singletonMap("payload",request.toString()));
                    for(int i=0;i<3;i++){
                        Thread.sleep(700);
                        Map<Integer,JSONObject> saved=schedules(r);
                        if(same(remove?null:request.getJSONObject("launch").getJSONObject("timer"),saved.get(id)))return saved;
                    }
                    throw new WanSettings.Problem("Schedule unconfirmed. Reload before retrying.");
                },saved->list(a,r,saved)));
        };
        AlertDialog.Builder dialog=new AlertDialog.Builder(a).setTitle("Restart · router time").setView(panel)
            .setPositiveButton("Review",(d,i)->submit.accept(false)).setNegativeButton("Cancel",null);
        if(old!=null)dialog.setNeutralButton("Delete",(d,i)->submit.accept(true));
        dialog.show();
    }
    static void list(MainActivity a,RouterClient r,Map<Integer,JSONObject> rows){
        List<Integer> keys=new ArrayList<>(rows.keySet());
        List<String> labels=new ArrayList<>();
        for(JSONObject t:rows.values()){
            List<String> when=new ArrayList<>();
            for(int i=0;i<7;i++)if(t.optString("repeat").contains(""+i))when.add(DAYS[i]);
            labels.add(t.optString("time")+" · "+(when.isEmpty()?"Once":String.join(" ",when))+(t.optBoolean("enabled")?"":" · Disabled"));
        }
        for(int i=30010;i<=30019;i++)if(!rows.containsKey(i)){keys.add(i);labels.add("+ Add restart");break;}
        new AlertDialog.Builder(a).setTitle("Scheduled restarts").setItems(labels.toArray(new String[0]),(d,i)->{
            int id=keys.get(i);edit(a,r,id,rows.get(id));
        }).setNegativeButton("Close",null).show();
    }

    static final Pattern WAN=Pattern.compile("(?:mwan3track\\[\\d+]: Interface |00-netstate: run because of )(wan(?:_?2)?) (?:\\([^)]*\\) )?(?:is )?(online|offline|connected|disconnected)\\b");
    static final Pattern RADIO=Pattern.compile("\\bwl[01]\\b"), CHANNEL=Pattern.compile("driver had channel switch: freq=(\\d{4})");
    static final String MAC="([0-9A-Fa-f]{2}(?::[0-9A-Fa-f]{2}){5})";
    static final Pattern RETRY=Pattern.compile("\\["+MAC+"\\]station kicked out due to excessive retries");
    static final Pattern LEFT=Pattern.compile("(?:SEND|RECV) (?:DEAUTH|DISASSOC)\\].*?sta_mac=\""+MAC+"\"");
    static final Pattern STAMP=Pattern.compile("^\\d{4}-\\d\\d-\\d\\dT\\d\\d:\\d\\d:\\d\\d");
    static String event(String line){
        if(!STAMP.matcher(line).find())return null;
        String stamp=line.substring(0,19).replace('T',' ')+"   ";
        Matcher wan=WAN.matcher(line);
        if(wan.find())return stamp+(wan.group(1).endsWith("2")?"WAN2":"WAN1")+" · "+wan.group(2);
        Matcher radio=RADIO.matcher(line);
        if(!radio.find())return null;
        stamp+=radio.group()+" · ";
        Matcher channel=CHANNEL.matcher(line);
        if(channel.find())return stamp+"Channel switch · "+channel.group(1)+" MHz";
        Matcher retry=RETRY.matcher(line),left=LEFT.matcher(line);
        if(retry.find())return stamp+"Excessive retries · "+retry.group(1).toUpperCase(Locale.US);
        if(left.find())return stamp+"Disconnected · "+left.group(1).toUpperCase(Locale.US);
        return null;
    }
    static byte[] inflate(byte[] gzip,int limit)throws Exception{
        try(GZIPInputStream input=new GZIPInputStream(new ByteArrayInputStream(gzip))){
            ByteArrayOutputStream out=new ByteArrayOutputStream();
            byte[] buf=new byte[8192];
            int n;
            while((n=input.read(buf))!=-1){
                check(out.size()+n<=limit,"Log archive exceeds the phone limit.");
                out.write(buf,0,n);
            }
            return out.toByteArray();
        }
    }
    static List<String> history(byte[] gzip)throws Exception{
        SortedSet<String> result=new TreeSet<>(Collections.reverseOrder());
        int remaining=32*1024*1024;
        byte[] tar=inflate(gzip,remaining);
        int pos=0,count=0;
        while(pos+512<=tar.length&&tar[pos]!=0){
            check(++count<=512,"Too many files in router archive.");
            String name=new String(tar,pos,100,StandardCharsets.US_ASCII).split("\0",2)[0];
            long size=Long.parseLong(new String(tar,pos+124,12,StandardCharsets.US_ASCII).trim(),8);
            int type=tar[pos+156];pos+=512;
            check(size>=0&&size<=tar.length-pos,"Invalid log archive.");
            if((type==0||type=='0')&&!name.startsWith("/")&&!name.contains("..")&&
                name.matches("(?:.*/)?(?:messages|wifi_analysis\\.log)(?:\\.\\d+)?(?:\\.gz)?")){
                int cap=Math.min(remaining,6*1024*1024);
                check(size<=cap,"Router event file too large.");
                byte[] data=Arrays.copyOfRange(tar,pos,pos+(int)size);
                if(name.endsWith(".gz"))data=inflate(data,cap);
                remaining-=data.length;
                for(int start=0,i=0;i<=data.length;i++)if(i==data.length||data[i]=='\n'){
                    if(i-start>=19&&data[start]>='0'&&data[start]<='9'){
                        String row=event(new String(data,start,Math.min(1024,i-start),StandardCharsets.UTF_8));
                        if(row!=null){result.add(row);if(result.size()>500)result.remove(result.last());}
                    }
                    start=i+1;
                }
            }
            pos+=((int)size+511)/512*512;
        }
        return new ArrayList<>(result);
    }
    static void showEvents(MainActivity a,RouterClient r,List<String> rows){
        List<String> display=new ArrayList<>();
        for(String row:rows){
            Matcher mac=Pattern.compile(MAC+"$").matcher(row);
            if(mac.find()){
                String alias=a.prefs.getString("device."+r.host+"."+mac.group(),"");
                if(!alias.isEmpty())row+=" · "+alias;
            }
            display.add(row);
        }
        AlertDialog.Builder dialog=new AlertDialog.Builder(a).setTitle("Recent events · "+rows.size());
        if(rows.isEmpty())dialog.setMessage("No matching events in retained logs.");
        else dialog.setItems(display.toArray(new String[0]),null);
        dialog.setNegativeButton("Close",null).show();
    }
    static int sharingState(RouterClient r,boolean https)throws Exception{
        if(https){
            check(r.secure,"Sign in over verified HTTPS first.");
            int state=r.get("xqsystem/get_access_force_https").getInt("on");
            check(state==0||state==1,"Unknown HTTPS mode.");
            return state;
        }
        String page=r.upgradePage();
        java.util.regex.Matcher state=java.util.regex.Pattern.compile("if\\(\\s*'(true|false)'\\s*==\\s*'true'\\s*\\)\\s*\\{\\s*\\$\\('#nfcSwitch'\\)").matcher(page);
        check(page.matches("(?s).*\"nfc\"\\s*:\\s*\"1\".*")&&page.contains("id=\"nfcSwitch\"")&&state.find(),"NFC sharing unavailable.");
        return state.group(1).equals("true")?1:0;
    }
    static void sharing(MainActivity a,RouterClient r,boolean https){
        String feature=https?"HTTPS only":"NFC tap to join";
        a.run("Reading "+feature+"…",()->sharingState(r,https),before->{
            String action=(before==0?"Enable ":"Disable ")+feature+"?";
            a.confirm(action,https?"This changes how all administrators sign in.":"This changes Wi-Fi access for nearby phones.",()->
                a.run("Checking current state…",()->{
                    check(sharingState(r,https)==before,"Settings changed. Refresh first.");
                    r.post(https?"xqsystem/set_access_force_https":"xqnetwork/set_nfc_status",
                        java.util.Collections.singletonMap(https?"on":"nfc_enable",""+(1-before)));
                    return sharingState(r,https)==1-before;
                },verified->a.notice.setText(verified?feature+" verified":"Save unconfirmed. Refresh first.")));
        });
    }
    static void render(MainActivity a){
        if(!a.data.editable)return;
        RouterClient r=a.router;
        LinearLayout card=a.card("Clock & maintenance");
        a.button(card,"View clock & choose time zone",false,()->a.run("Reading router clock…",()->{
            JSONObject now=clock(r);
            List<String[]> options=zones(r.upgradePage());
            check(!options.isEmpty(),"The router did not return time zones.");
            return (Runnable)()->chooseZone(a,r,now,options);
        },Runnable::run));
        a.button(card,"Scheduled restarts",false,()->a.run("Reading schedules…",()->schedules(r),rows->list(a,r,rows)));
        a.text(card,"Read up to 500 recent WAN, channel and Wi-Fi events locally. Disconnects can also mean roaming or sleep.",13,a.muted,false);
        a.button(card,"NFC sharing",false,()->sharing(a,r,false));
        a.button(card,"HTTPS management",false,()->sharing(a,r,true));
        a.button(card,"Read connection history",false,()->a.run("Reading and filtering local logs…",()->{
            String file=r.get("misystem/sys_log").getString("file");
            check(!file.contains("..")&&file.matches("(?:[\\w.-]+|\\d{4}-\\d\\d-\\d\\d--\\d\\d:\\d\\d:\\d\\d\\.tar)\\.gz"),"Invalid archive name.");
            return history(r.logArchive(file));
        },rows->showEvents(a,r,rows)));
    }
}
