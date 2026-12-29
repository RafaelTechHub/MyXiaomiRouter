package com.rafaeltechhub.myxiaomirouter;

import java.util.regex.Matcher;
import java.util.regex.Pattern;

/** Display only. Never substitute a nickname into a router command. */
final class WanLabels {
    private static final Pattern PORT=Pattern.compile("\\bWAN([12])\\b");
    static String display(String text,String first,String second){
        Matcher m=PORT.matcher(text);
        StringBuffer out=new StringBuffer();
        while(m.find()){
            String label=m.group(1).equals("1")?first:second;
            m.appendReplacement(out,Matcher.quoteReplacement(label));
        }
        return m.appendTail(out).toString();
    }
}
