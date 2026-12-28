package com.rafaeltechhub.myxiaomirouter;

import android.app.*;
import android.content.*;
import android.widget.*;
import java.util.*;

final class PrinterDialog {
    static void open(Activity a,String ip){
        EditText field=new EditText(a);
        field.setSingleLine(true);field.setText(ip);field.setHint("Private IPv4 address");
        new AlertDialog.Builder(a).setTitle("Printer or Raspberry Pi").setView(field)
            .setMessage("Check shared queues or a direct IPP printer on port 631. Use a trusted LAN.")
            .setNegativeButton("Cancel",null)
            .setNeutralButton("Print settings",(d,i)->{
                try{a.startActivity(new Intent("android.settings.ACTION_PRINT_SETTINGS"));}
                catch(ActivityNotFoundException ex){message(a,"Open Printing in Android settings.");}
            })
            .setPositiveButton("Find printers",(d,i)->find(a,field.getText().toString().trim())).show();
    }
    static void message(Activity a,String text){
        a.runOnUiThread(()->{
            if(!a.isFinishing()&&!a.isDestroyed())new AlertDialog.Builder(a).setTitle("Printing")
                .setMessage(text).setPositiveButton("Close",null).show();
        });
    }
    static void find(Activity a,String ip){
        Toast.makeText(a,"Checking printer…",Toast.LENGTH_SHORT).show();
        new Thread(()->{
            try{
                Ipp client=new Ipp(ip);
                Map<String,Map<String,String>> rows=client.find();
                String[] paths=rows.keySet().toArray(new String[0]);
                String[] titles=new String[paths.length];
                for(int k=0;k<paths.length;k++){
                    Map<String,String> row=rows.get(paths[k]);
                    titles[k]=row.getOrDefault("printer-name",paths[k])+" · "+Ipp.describe(row)+
                        " · Jobs "+row.getOrDefault("queued-job-count","?");
                }
                a.runOnUiThread(()->{
                    if(a.isFinishing()||a.isDestroyed())return;
                    new AlertDialog.Builder(a).setTitle("Printers · "+ip).setItems(titles,(d,i)->{
                        String path=paths[i];
                        new AlertDialog.Builder(a).setTitle(titles[i])
                            .setMessage("ipp://"+ip+":631"+path+"\n\nFor documents use Android Print. A test sends one page over unencrypted IPP.")
                            .setNeutralButton("Close",null)
                            .setPositiveButton("Queue",(e,j)->action(a,client,path,10))
                             .setNegativeButton("Print test page",(e,j)->new AlertDialog.Builder(a)
                                .setTitle("Send one test page?")
                                .setMessage("Send a page to "+ip+path+" over unencrypted IPP?")
                                .setNegativeButton("Cancel",null)
                                .setPositiveButton("Print one page",(v,k)->action(a,client,path,2)).show()).show();
                    }).setNegativeButton("Close",null).show();
                });
            }catch(Exception e){message(a,"Printer offline or IPP unavailable. Check power, address and sharing.");}
        }).start();
    }
    static void action(Activity a,Ipp client,String path,int op){
        new Thread(()->{
            try{
                StringBuilder text=new StringBuilder();
                String[] states={"","","","Pending","Held","Printing","Stopped","Canceled","Aborted","Completed"};
                for(Map<String,String> row:client.request(op,path)){
                    int state=Integer.parseInt(row.getOrDefault("job-state","0"));
                    text.append("#").append(row.getOrDefault("job-id","?")).append("   ")
                        .append(state>=3&&state<states.length?states[state]:"Unknown").append("\n");
                }
                if(op==2){message(a,"Test page accepted. Check output.");return;}
                String status;
                try{status=client.status(path);}catch(Exception e){status="Status unavailable. Check printer before retrying.";}
                message(a,(text.length()==0?"No active jobs":text.toString())+"\n"+status);
            }catch(Ipp.NotReady e){message(a,e.getMessage());
            }catch(Exception e){message(a,"IPP request failed. Check the queue before retrying.");}
        }).start();
    }
}
