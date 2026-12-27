package com.rafaeltechhub.myxiaomirouter;

import java.net.InetAddress;

public final class DiscoveryTest {
    public static void main(String[] args)throws Exception{
        InetAddress own=InetAddress.getByName("192.168.31.44");
        assert Discovery.local(own,24,InetAddress.getByName("192.168.31.1"));
        assert Discovery.local(own,23,InetAddress.getByName("192.168.30.1"));
        for(String ip:new String[]{"192.168.31.0","192.168.31.44","192.168.31.255",
            "192.168.30.1","10.0.0.1","1.1.1.1","::1"})
            assert !Discovery.local(own,24,InetAddress.getByName(ip));
        String reply="HTTP/1.1 200 OK\r\nst: "+Discovery.IGD+"1\r\n";
        assert Discovery.identify(reply)==1;
        assert Discovery.identify(reply+"SERVER: MiWiFi UPnP/1.1\r\n")==2;
        assert Discovery.identify(reply+"LOCATION: http://xiaomi.example.org/\r\n")==1;
        assert Discovery.identify(reply+"ST: unrelated\r\n")==0;
        assert Discovery.identify(reply.replace("200","403"))==0;
        assert Discovery.identify(reply.replace("Gateway","Other"))==0;
        assert Discovery.identify("HTTP/1.1 200 OK\r\n\r\nST: "+Discovery.IGD+"1")==0;
        assert Discovery.identify(Discovery.QUERY)==0;
    }
}
