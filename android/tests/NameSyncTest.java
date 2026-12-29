package com.rafaeltechhub.myxiaomirouter;

public class NameSyncTest {
    public static void main(String[] args) throws Exception{
        String secret=new String(new char[64]).replace('\0','a');
        String code="MX1|192.168.31.10|192.168.31.1|"+secret+"|"+secret;
        com.google.zxing.common.BitMatrix qr=new com.google.zxing.qrcode.QRCodeWriter().encode(
                code,com.google.zxing.BarcodeFormat.QR_CODE,480,480);
        byte[] frame=new byte[480*480];
        assert SyncScanner.decode(frame,480,480)==null;
        for(int y=0;y<480;y++)for(int x=0;x<480;x++)
            frame[x*480+y]=(byte)(qr.get(479-x,y)?0:255);
        assert code.equals(SyncScanner.decode(frame,480,480));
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
