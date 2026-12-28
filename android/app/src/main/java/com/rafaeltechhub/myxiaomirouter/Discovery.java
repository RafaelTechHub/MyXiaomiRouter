package com.rafaeltechhub.myxiaomirouter;

import android.app.AlertDialog;
import android.net.ConnectivityManager;
import android.net.LinkAddress;
import android.net.LinkProperties;
import android.net.Network;
import android.net.NetworkCapabilities;
import android.widget.CheckBox;
import android.widget.EditText;
import android.widget.LinearLayout;
import java.io.IOException;
import java.net.*;
import java.nio.charset.StandardCharsets;
import java.util.*;

/** One Wi-Fi IGD multicast query. Never follow advertised URLs or send credentials. */
final class Discovery {
    static final String IGD="urn:schemas-upnp-org:device:InternetGatewayDevice:";
    static final String QUERY="M-SEARCH * HTTP/1.1\r\nHOST: 239.255.255.250:1900\r\n"
        +"MAN: \"ssdp:discover\"\r\nMX: 2\r\nST: "+IGD+"1\r\n\r\n";

    static boolean local(InetAddress own,int bits,InetAddress peer){
        if(!(own instanceof Inet4Address)||!(peer instanceof Inet4Address)
            ||bits<1||bits>31||own.equals(peer)||!peer.isSiteLocalAddress())return false;
        byte[] a=own.getAddress(),b=peer.getAddress();
        int difference=0,ip=0;
        for(int i=0;i<4;i++){
            difference=(difference<<8)|((a[i]^b[i])&255);
            ip=(ip<<8)|(b[i]&255);
        }
        int mask=-1<<(32-bits);
        return (difference&mask)==0&&(bits==31||((ip&~mask)!=0&&(ip&~mask)!=~mask));
    }

    // 0 = ignore, 1 = unverified gateway, 2 = Xiaomi hint. Never display header values.
    static int identify(String message){
        if(message.length()>4096||message.indexOf(0)>=0)return 0;
        String[] lines=message.split("\\r?\\n");
        if(lines.length==0||!lines[0].matches("HTTP/1\\.[01] 200( .*|$)"))return 0;
        boolean gateway=false,hint=false;
        for(int i=1;i<lines.length&&!lines[i].isEmpty();i++){
            int colon=lines[i].indexOf(':');
            if(colon<1)continue;
            String key=lines[i].substring(0,colon).trim();
            String value=lines[i].substring(colon+1).trim();
            if(key.equalsIgnoreCase("ST")){
                if(gateway||!(value.equalsIgnoreCase(IGD+"1")||value.equalsIgnoreCase(IGD+"2")))return 0;
                gateway=true;
            }else if(key.equalsIgnoreCase("SERVER")||key.equalsIgnoreCase("USN")){
                value=value.toLowerCase(Locale.ROOT);
                hint|=value.contains("xiaomi")||value.contains("redmi")||value.contains("miwifi")||value.contains("mirouter");
            }
        }
        return gateway?(hint?2:1):0;
    }

    static Map<String,Integer> find(MainActivity a)throws IOException{
        ConnectivityManager cm=a.getSystemService(ConnectivityManager.class);
        Network wifi=cm.getActiveNetwork();
        NetworkCapabilities cap=wifi==null?null:cm.getNetworkCapabilities(wifi);
        if(cap==null||!cap.hasTransport(NetworkCapabilities.TRANSPORT_WIFI)
            ||!cap.hasCapability(NetworkCapabilities.NET_CAPABILITY_NOT_VPN))
            throw new WanSettings.Problem("Discovery needs a direct Wi-Fi connection. You can enter the address manually.");
        LinkProperties links=cm.getLinkProperties(wifi);
        LinkAddress address=null;
        if(links!=null)for(LinkAddress candidate:links.getLinkAddresses())
            if(candidate.getAddress() instanceof Inet4Address&&candidate.getAddress().isSiteLocalAddress()){
                address=candidate;break;
            }
        if(address==null)throw new WanSettings.Problem("No private Wi-Fi IPv4 address. Enter the router address manually.");
        Map<String,Integer> results=new TreeMap<>();
        byte[] data=QUERY.getBytes(StandardCharsets.US_ASCII);
        try(MulticastSocket socket=new MulticastSocket(null)){
            wifi.bindSocket(socket);
            socket.bind(new InetSocketAddress(address.getAddress(),0));
            socket.setNetworkInterface(NetworkInterface.getByInetAddress(address.getAddress()));
            socket.setTimeToLive(1);
            socket.send(new DatagramPacket(data,data.length,InetAddress.getByName("239.255.255.250"),1900));
            long end=System.nanoTime()+2500000000L;
            byte[] buf=new byte[4097];
            for(int n=0;n<128&&results.size()<24&&a.visible;n++){
                long remaining=end-System.nanoTime();
                if(remaining<=0)break;
                socket.setSoTimeout((int)(remaining/1000000L)+1);
                DatagramPacket packet=new DatagramPacket(buf,buf.length);
                try{socket.receive(packet);}catch(SocketTimeoutException done){break;}
                if(!local(address.getAddress(),address.getPrefixLength(),packet.getAddress()))continue;
                int kind=identify(new String(buf,0,packet.getLength(),StandardCharsets.US_ASCII));
                if(kind>0)results.merge(RouterClient.validateHost(packet.getAddress().getHostAddress()),kind,Math::max);
            }
        }catch(IOException|SecurityException e){
            throw new WanSettings.Problem("Wi-Fi discovery unavailable. Enter the router address manually.");
        }
        return results;
    }

    static void render(MainActivity a,LinearLayout card,EditText host,EditText pass,CheckBox https){
        a.button(card,"Find routers on Wi-Fi",false,()->a.run("Looking for nearby gateways…",()->find(a),found->{
            if(!a.visible||a.isFinishing())return;
            if(found.isEmpty()){
                a.notice.setText("No gateways replied. Enter the address manually. Discovery needs UPnP.");return;
            }
            List<String> addresses=new ArrayList<>(found.keySet());
            addresses.sort((x,y)->found.get(y)-found.get(x));
            String[] labels=new String[addresses.size()];
            for(int i=0;i<labels.length;i++){
                String ip=addresses.get(i);
                labels[i]=(found.get(ip)==2?"Possible Xiaomi":"Gateway")+" · "+ip;
            }
            new AlertDialog.Builder(a).setTitle("Verify the address before signing in")
                .setItems(labels,(dialog,index)->{
                    String ip=addresses.get(index);
                    pass.setText("");host.setText(ip);
                    https.setChecked(a.prefs.getBoolean("secure."+ip,true));
                    a.notice.setText("Address selected. Verify this is your router.");
                }).setNegativeButton("Cancel",null).show();
        }));
    }
}
