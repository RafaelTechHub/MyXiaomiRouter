package com.rafaeltechhub.myxiaomirouter;

public class WifiCodeTest {
    public static void main(String[] args)throws Exception{
        String payload=WifiCode.payload("Café;Lab","sample,key","WPA",true);
        assert payload.equals("WIFI:T:WPA;S:Café\\;Lab;P:sample\\,key;H:true;;");
        assert WifiCode.payload("Guest","ignored","nopass",false).equals("WIFI:T:nopass;S:Guest;;");
        assert new com.google.zxing.qrcode.decoder.Decoder().decode(
            new com.google.zxing.qrcode.detector.Detector(WifiCode.matrix(payload,512)).detect().getBits()).getText().equals(payload);
        ServicesTest.reject(()->WifiCode.payload("Home","********","WPA",false));
        System.out.println("QR payload decoded and verified");
    }
}
