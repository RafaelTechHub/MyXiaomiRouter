package com.rafaeltechhub.myxiaomirouter;

public class NameSyncTest {
    public static void main(String[] args){
        String secret=new String(new char[64]).replace('\0','a');
        String code="MX1|192.168.31.10|192.168.31.1|"+secret+"|"+secret;
        assert NameSync.parse(code,"192.168.31.1")[1].equals("192.168.31.10");
        try{NameSync.parse(code,"192.168.1.1");throw new AssertionError();}
        catch(IllegalArgumentException ok){}
        assert NameSync.valid("02:00:AA:33:44:55","Desk");
        assert NameSync.valid("WAN2","");
        assert !NameSync.valid("vault.192.168.31.1","Test");
        assert !NameSync.valid("WAN1",secret);
        System.out.println("Label sync tests passed");
    }
}
