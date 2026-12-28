package com.rafaeltechhub.myxiaomirouter;
import org.json.JSONObject;
public class NetworkFormTest {
    public static void main(String[] args)throws Exception{
        Snapshot d=new Snapshot();
        d.model="AX3000";d.firmware="1.0.9";d.checkAdvertised=true;
        Compatibility.verify(d,new JSONObject("{hardware:{model:'AX3000',version:'1.0.9'}}"));
        assert NetworkForm.advertised("'/api/xqnetwork/set_wan'",NetworkForm.WAN.write);
        assert !NetworkForm.advertised("'/api/xqnetwork/set_wan6'",NetworkForm.WAN.write);
        assert NetworkForm.WAN.supports(new JSONObject("{info:{details:{wanType:'dhcp',peerdns:0,dns:['8.8.8.8']}}}"));
        assert !NetworkForm.WAN.supports(new JSONObject("{info:{details:{wanType:'pppoe',peerdns:1}}}"));
        assert NetworkForm.DHCP.supports(new JSONObject("{info:{lanIp:[{ip:'192.168.31.1',mask:'255.255.255.0'}],ignore:0,start:20,limit:10,leasetimeNum:2,leasetimeUnit:'h'}}"));
        String radio="{ssid:'Test',hidden:0,status:1,ssid_len_limit:32,channel:0,bandwidth:0,txpwr:'max',encryption:'psk2'}";
        assert NetworkForm.WIFI.supports(new JSONObject("{bsd:1,info:["+radio+","+radio+"]}"));
        assert !NetworkForm.WIFI.supports(new JSONObject("{bsd:1,info:["+radio+"]}"));
    }
}
