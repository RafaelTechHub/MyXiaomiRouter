package com.rafaeltechhub.myxiaomirouter;

import org.json.JSONObject;
import java.io.*;
import java.net.*;
import java.util.concurrent.atomic.AtomicBoolean;
import static java.nio.charset.StandardCharsets.UTF_8;

public class ClientTest {
    static boolean supported=true;
    static int writes;
    static String reply(String path,String body) {
        if(path.endsWith("/web"))return "var deviceId = '11:22:33:44:55:66'; newEncryptMode = parseInt('1'); var Encrypt = { key: 'aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa'";
        if(path.endsWith("/api/xqsystem/login")){
            assert body.startsWith("username=admin&logtype=2&nonce=");
            assert !body.contains("fixture");
            return "{\"code\":0,\"token\":\"demo\"}";
        }
        assert path.contains("/;stok=demo/api/");
        if(path.contains("/set_router_name?")){
            assert path.contains("locale=zh")&&path.contains("name=My+home");
            writes++;
        }
        if(path.endsWith("/router_name"))return "{\"code\":0,\"name\":\""+(writes>0?"My home":"Old")+"\",\"locale\":\"zh\"}";
        if(path.endsWith("/status"))return "{\"code\":0,\"hardware\":{\"platform\":\"RN02\",\"version\":\""+(supported?"1.0.64":"other")+"\"},\"wan\":{\"downspeed\":125000,\"upspeed\":10}}";
        if(path.endsWith("/devicelist"))return "{\"code\":0,\"list\":[{\"name\":\"Tablet\",\"type\":2,\"online\":\"1\",\"ip\":[{\"ip\":\"192.168.31.6\"}]},{\"name\":\"Offline\",\"online\":0}]}";
        if(path.contains("/get_ps_service"))return "{\"code\":0,\"multiwan\":{\"enable\":1,\"policy\":{\"mode\":1,\"currwan\":\"wan_2\"}}}";
        if(path.endsWith("/get_wan_status"))return "{\"code\":0,\"ipv4\":{\"code\":0,\"proto\":\"dhcp\",\"ip\":{\"ip\":\"192.168.15.3\"}}}";
        if(path.contains("/wan_info"))return "{\"code\":0,\"info\":{\"link\":1,\"proto\":\"pppoe\",\"dns\":[\"8.8.8.8\",\"8.8.4.4\"]}}";
        if(path.endsWith("/wifi_detail_all"))return "{\"code\":0,\"info\":[{\"ssid\":\"Test network\",\"password\":\"NEVER_SAVE\",\"channelInfo\":{\"channel\":11},\"encryption\":\"psk2+ccmp\"}]}";
        return "{\"code\":0}";
    }
    static class MockConnection extends HttpURLConnection {
        ByteArrayOutputStream posted=new ByteArrayOutputStream();
        MockConnection(URL url){super(url);}
        public void connect(){}
        public void disconnect(){}
        public boolean usingProxy(){return false;}
        public OutputStream getOutputStream(){return posted;}
        public int getResponseCode(){assert !getInstanceFollowRedirects();return 200;}
        public InputStream getInputStream(){
            return new ByteArrayInputStream(reply(url.getFile(),new String(posted.toByteArray(),UTF_8)).getBytes(UTF_8));
        }
    }
    public static void main(String[] args)throws Exception{
        for(String invalid:new String[]{"0.0.0.0","127.0.0.1","192.168.1.256","172.32.0.1","8.8.8.8","10.1.1.1/","010.1.1.1"}){
            try{RouterClient.validateHost(invalid);throw new AssertionError();}catch(IllegalArgumentException expected){}
        }
        String response=RouterClient.challenge(reply("/web",""),"fixture",1700000000,5);
        assert response.endsWith("c7326f4af7f341064cec6040875abed71a012b2ae188fed321507803c30b8930");
        String legacy="let deviceId=\"11:22:33:44:55:66\";const Encrypt={\"key\":\"aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa\"};";
        String old=RouterClient.challenge(legacy+"newEncryptMode=0;","fixture",1700000000,5,"router user","");
        assert old.startsWith("username=router+user&");
        assert old.substring(old.indexOf("&password=")+10).length()==40;
        assert RouterClient.challenge(legacy+"newEncryptMode=parseInt(\"1\",10);","fixture",1700000000,5).equals(response);
        assert RouterClient.challenge(legacy,"fixture",1700000000,5,"admin","1").equals(response);
        for(String bad:new String[]{"","newEncryptMode=2;","newEncryptMode=1;newEncryptMode=0;"}){
            try{RouterClient.challenge(legacy+bad,"fixture",1700000000,5);throw new AssertionError();}
            catch(RouterClient.UnsupportedLogin ok){}
        }
        System.out.println("MiWiFi login format checks passed");
        URL.setURLStreamHandlerFactory(protocol->"http".equals(protocol)?new URLStreamHandler(){
            protected URLConnection openConnection(URL u){return new MockConnection(u);}
            protected URLConnection openConnection(URL u,Proxy p){return openConnection(u);}
        }:null);
        RouterClient r=new RouterClient("192.168.31.1",false,null);
        r.login("fixture");
        Snapshot x=Snapshot.read(r);
        assert x.devices.size()==1&&x.devices.get(0).link.equals("2.4 GHz");
        assert x.devices.get(0).ip.equals("192.168.31.6");
        assert x.down==125000&&x.editable&&x.wan1.get("Type").equals("DHCP");
        assert x.wan2.get("DNS").equals("8.8.8.8, 8.8.4.4");
        assert x.wireless.containsValue("11")&&!x.wireless.containsValue("NEVER_SAVE");
        assert x.health.stream().anyMatch(item->item.contains("Backup"));
        assert x.health.stream().anyMatch(item->item.contains("WAN2 has no reported IPv4"));
        assert writes==0;
        r.rename("My home");assert writes==1;
        supported=false;
        try{r.rename("Other");throw new AssertionError();}catch(RouterClient.Rejected expected){}
        assert writes==1;
        assert PhoneTest.measure(new AtomicBoolean(true)).contains("stopped");
        System.out.println("Android client fixture checks passed");
    }
}
