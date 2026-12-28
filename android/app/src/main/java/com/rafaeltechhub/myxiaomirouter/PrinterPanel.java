package com.rafaeltechhub.myxiaomirouter;

import android.app.AlertDialog;
import android.content.*;
import android.content.res.ColorStateList;
import android.widget.*;
import java.util.*;
import org.json.*;

final class PrinterPanel {
    static void record(Context context,String router,PrinterStatus snapshot,PrinterStatus previous){
        SharedPreferences store=context.getSharedPreferences("printer-history",Context.MODE_PRIVATE);
        String now=java.time.format.DateTimeFormatter.ofPattern("uuuu-MM-dd HH:mm 'UTC'",Locale.US)
            .withZone(java.time.ZoneOffset.UTC).format(java.time.Instant.now());
        SharedPreferences.Editor edit=store.edit();
        for(String ip:snapshot.printerHealth.keySet()){
            String key=router+"/"+ip+"/"+snapshot.knownPrinters.get(ip);
            JSONArray old;
            try{old=new JSONArray(store.getString(key,"[]"));}catch(JSONException e){old=new JSONArray();}
            JSONArray history=new JSONArray();
            PrinterSnmp supply=snapshot.supplies.get(ip);
            if(supply!=null||previous==null||previous.supplies.containsKey(ip)){
                String details=supply==null?"":supply.summary();
                String line=now+"  "+snapshot.printerHealth.get(ip)+(details.isEmpty()?"":" · "+details);
                history.put(line.substring(0,Math.min(line.length(),350)));
            }
            for(int i=0;i<old.length()&&history.length()<30;i++)history.put(old.optString(i));
            edit.putString(key,history.toString());
            StringBuilder lines=new StringBuilder();
            for(int i=0;i<history.length();i++)lines.append(history.optString(i)).append("\n\n");
            snapshot.printerHistory.put(ip,lines.toString());
        }
        edit.apply();
    }

    static void dashboard(MainActivity a){
        LinearLayout card=a.card("Printers");
        a.text(card,a.printStatus==null?"Check printers on this Wi-Fi network. Checks run only when requested.":
            "Last check · "+a.printStatus.updated,13,a.muted,false);
        a.button(card,"Refresh printers",true,()->{
            String host=a.router.host;
            PrinterStatus previous=a.printStatus;
            a.run("Checking printers…",()->{
                PrinterStatus result=new PrinterStatus();
                result.refreshPrinters(host,previous);
                record(a,host,result,previous);
                return result;
            },result->{a.printStatus=result;a.draw();});
        });
        a.button(card,"Enter printer IP",false,()->PrinterDialog.open(a,""));
        if(a.printStatus==null)return;
        if(a.printStatus.printerHealth.isEmpty())a.text(card,"No printers found. Check Wi-Fi or enter an address.",14,a.muted,false);
        for(String ip:a.printStatus.printerHealth.keySet()){
            show(a,card,ip);
            a.button(card,"Printer controls · "+ip,false,()->PrinterDialog.find(a,ip));
        }
    }

    static void show(MainActivity a,LinearLayout card,String ip){
        PrinterStatus snapshot=a.printStatus;
        String name=snapshot.knownPrinters.get(ip);
        a.text(card,name+" · "+ip+"\n"+snapshot.printerHealth.get(ip),14,a.accent,true);
        PrinterSnmp supply=snapshot.supplies.get(ip);
        if(supply!=null){
            for(String alert:supply.alerts)a.text(card,"Alert · "+alert,14,0xffd97706,true);
            if(!supply.supply.isEmpty())a.text(card,supply.supply+" · "+
                    (supply.percent<0?"Level unavailable":supply.percent+"% remaining"),14,a.ink,false);
            if(supply.percent>=0){
                ProgressBar gauge=new ProgressBar(a,null,android.R.attr.progressBarStyleHorizontal);
                gauge.setMax(100);
                gauge.setProgress(supply.percent);
                gauge.setProgressTintList(ColorStateList.valueOf(supply.percent<=20?0xffd97706:a.accent));
                gauge.setContentDescription("Supply remaining "+supply.percent+"%");
                card.addView(gauge,new LinearLayout.LayoutParams(-1,a.dp(20)));
            }
            if(!supply.paper.isEmpty())a.text(card,supply.paper,13,a.muted,false);
            if(!supply.available())a.text(card,"SNMP supply data unavailable",13,a.muted,false);
        }
        a.button(card,"Status history",false,()->new AlertDialog.Builder(a).setTitle(name)
            .setMessage(snapshot.printerHistory.get(ip)).setPositiveButton("Close",null).show());
    }
}
