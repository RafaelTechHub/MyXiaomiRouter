package com.rafaeltechhub.myxiaomirouter;

import java.io.*;
import java.net.*;
import java.security.*;
import java.security.cert.CertificateException;
import java.security.cert.X509Certificate;
import java.util.*;
import java.util.regex.*;
import javax.net.ssl.*;
import org.json.JSONObject;
import static java.nio.charset.StandardCharsets.UTF_8;

final class RouterClient {
    static final String STATUS="misystem/status", NAME="misystem/router_name";
    final String host;
    final boolean secure;
    private final String pin;
    private final SSLSocketFactory tls;
    private String session;
    String clientMac;

    static String validateHost(String host) {
        String[] parts=host.trim().split("\\.",-1);
        if(parts.length!=4) throw new IllegalArgumentException();
        for(String p:parts)
            if(!p.matches("0|[1-9][0-9]{0,2}")||Integer.parseInt(p)>255) throw new IllegalArgumentException();
        int a=Integer.parseInt(parts[0]), b=Integer.parseInt(parts[1]);
        if(!(a==10 || (a==192&&b==168) || (a==172&&b>=16&&b<=31))) throw new IllegalArgumentException();
        return host.trim();
    }

    private static String sha(byte[] input) throws GeneralSecurityException {
        return hashBytes(input,"SHA-256");
    }
    private static String hashBytes(byte[] input,String algorithm)throws GeneralSecurityException{
        StringBuilder out=new StringBuilder();
        for(byte b:MessageDigest.getInstance(algorithm).digest(input))
            out.append(String.format(Locale.ROOT,"%02X",b&255));
        return out.toString();
    }

    // A discovery handshake records the leaf digest and always rejects the connection.
    private static SSLSocketFactory factory(String expected, String[] observed) throws Exception {
        X509TrustManager trust=new X509TrustManager(){
            public X509Certificate[] getAcceptedIssuers(){return new X509Certificate[0];}
            public void checkClientTrusted(X509Certificate[] chain,String auth) throws CertificateException {
                throw new CertificateException();
            }
            public void checkServerTrusted(X509Certificate[] chain,String auth) throws CertificateException {
                if(chain==null || chain.length==0)throw new CertificateException();
                try {
                    String actual=sha(chain[0].getEncoded());
                    if(observed!=null)observed[0]=actual;
                    if(!actual.equals(expected))throw new CertificateException("Fingerprint mismatch");
                } catch(GeneralSecurityException ex){throw new CertificateException(ex);}
            }
        };
        SSLContext ctx=SSLContext.getInstance("TLS");
        ctx.init(null,new TrustManager[]{trust},null);
        return ctx.getSocketFactory();
    }

    static String fingerprint(String host) throws Exception {
        String[] seen={null};
        try(SSLSocket sock=(SSLSocket)factory(null,seen).createSocket()){
            sock.connect(new InetSocketAddress(validateHost(host),443),4500);
            sock.setSoTimeout(5000);
            try{sock.startHandshake();}catch(SSLException ex){if(seen[0]==null)throw ex;}
        }
        if(seen[0]==null)throw new SSLException("Missing certificate");
        return seen[0];
    }

    RouterClient(String host,boolean secure,String pin) throws Exception {
        this.host=validateHost(host);
        this.secure=secure;
        if(secure && (pin==null||!pin.matches("[0-9A-F]{64}")))throw new SSLException("Review certificate");
        this.pin=pin;
        tls=secure?factory(pin,null):null;
    }

    static String read(InputStream stream,int limit) throws IOException {
        return new String(bytes(stream,limit),UTF_8);
    }
    private static byte[] bytes(InputStream stream,int limit) throws IOException {
        try(InputStream in=stream; ByteArrayOutputStream data=new ByteArrayOutputStream()){
            byte[] buf=new byte[8192];
            for(int n;(n=in.read(buf))!=-1;){
                if(data.size()+n>limit)throw new IOException();
                data.write(buf,0,n);
            }
            return data.toByteArray();
        }
    }
    private String request(String path,String form) throws Exception {
        return new String(fetch(path,form,4*1024*1024,6000),UTF_8);
    }
    private String settingsPage(String page)throws Exception{
        if(session==null)throw new IOException();
        return request(session.substring(0,session.length()-5)+"/web/setting/"+page,null);
    }
    String wifiPage()throws Exception{
        return settingsPage("wifi").replace("__LOCAL_WIFI_API__/", "invalid/").replace("/cgi-bin/luci"+session+"xqnetwork/", "__LOCAL_WIFI_API__/");
    }
    String wanPage()throws Exception{return settingsPage("wan");}
    String upgradePage()throws Exception{return settingsPage("upgrade");}
    byte[] logArchive(String name)throws Exception{
        if(session==null||!name.matches("[a-zA-Z0-9_-][a-zA-Z0-9_.-]{0,199}|[0-9-]{12}[0-9:]{8}[.]tar[.]gz"))throw new IOException();
        return fetch(session+"misystem/c_download/"+name,null,16*1024*1024,30000);
    }
    private byte[] fetch(String path,String form,int limit,int timeout)throws Exception{
        return transfer(path,form,limit,timeout,null,false);
    }
    void supported()throws Exception{
        if(!Snapshot.supported(get(STATUS)))throw new Rejected();
    }
    JSONObject upload(File file,boolean rom,String name)throws Exception{
        supported();
        if(!name.matches("[A-Za-z0-9_.-]{1,96}"))throw new IOException();
        String endpoint=rom?"xqsystem/upload_rom":"misystem/c_upload";
        byte[] data=transfer(session+endpoint,name,1024*1024,120000,file,rom);
        JSONObject result=new JSONObject(new String(data,UTF_8));
        if(result.optInt("code",-1)!=0)throw new Rejected();
        return result;
    }
    private byte[] transfer(String path,String form,int limit,int timeout,File upload,boolean rom)throws Exception{
        URL url=new URL((secure?"https":"http")+"://"+host+(rom?"/uploadfile":"")+"/cgi-bin/luci"+path);
        HttpURLConnection c=(HttpURLConnection)url.openConnection(Proxy.NO_PROXY);
        try{
            c.setInstanceFollowRedirects(false);
            c.setUseCaches(false);
            c.setConnectTimeout(4500);
            c.setReadTimeout(timeout);
            if(secure){
                HttpsURLConnection https=(HttpsURLConnection)c;
                https.setSSLSocketFactory(tls);
                https.setHostnameVerifier((name, peer)->{
                    try{return name.equals(host)&&sha(peer.getPeerCertificates()[0].getEncoded()).equals(pin);}
                    catch(Exception e){return false;}
                });
            }
            if(upload!=null){
                String boundary="mxr"+UUID.randomUUID().toString();
                byte[] header=("--"+boundary+"\r\nContent-Disposition: form-data; name=\"image\"; filename=\""+form+
                    "\"\r\nContent-Type: "+(rom?"application/octet-stream":"application/gzip")+"\r\n\r\n").getBytes(UTF_8);
                byte[] end=("\r\n--"+boundary+"--\r\n").getBytes(UTF_8);
                c.setRequestMethod("POST");
                c.setDoOutput(true);
                c.setRequestProperty("Content-Type","multipart/form-data; boundary="+boundary);
                c.setFixedLengthStreamingMode(header.length+upload.length()+end.length);
                try(InputStream in=new FileInputStream(upload);OutputStream out=c.getOutputStream()){
                    out.write(header);
                    byte[] chunk=new byte[65536];
                    for(int n;(n=in.read(chunk))!=-1;)out.write(chunk,0,n);
                    out.write(end);
                }
            }else if(form!=null){
                byte[] body=form.getBytes(UTF_8);
                c.setRequestMethod("POST");
                c.setDoOutput(true);
                c.setFixedLengthStreamingMode(body.length);
                c.setRequestProperty("Content-Type","application/x-www-form-urlencoded");
                try(OutputStream out=c.getOutputStream()){out.write(body);}
            }
            if(c.getResponseCode()!=200)throw new IOException();
            return bytes(c.getInputStream(),limit);
        }finally{c.disconnect();}
    }
    static class Rejected extends IOException {}
    private static String match(String page,String regex) throws IOException {
        Matcher m=Pattern.compile(regex).matcher(page);
        if(!m.find())throw new IOException();
        return m.group(1);
    }
    static final class UnsupportedLogin extends IOException {}
    static final String DEVICE="(?i)\\bdeviceId['\"]?\\s*[:=]\\s*['\"]((?:[0-9a-fA-F]{2}:){5}[0-9a-fA-F]{2})['\"]";
    static final String KEY="\\bEncrypt['\"]?\\s*[:=]\\s*\\{[^{}]{0,1024}?\\bkey['\"]?\\s*:\\s*['\"]([0-9a-fA-F]{32})['\"]";
    static final String MODE="\\bnewEncryptMode['\"]?\\s*(?:=(?!=)|:)\\s*";
    static final String VALUE="(?:parseInt\\s*\\(\\s*)?['\"]?([01])['\"]?(?=\\s*[,;)}\\r\\n]|\\s*$)";
    String username="admin";

    static String loginMode(String page,String fallback)throws UnsupportedLogin {
        Matcher m=Pattern.compile(MODE).matcher(page);
        String mode=null;
        while(m.find()){
            Matcher value=Pattern.compile(VALUE).matcher(page).region(m.end(),page.length());
            if(!value.lookingAt()||(mode!=null&&!mode.equals(value.group(1))))throw new UnsupportedLogin();
            mode=value.group(1);
        }
        if(mode!=null)return mode;
        if(fallback.equals("0")||fallback.equals("1"))return fallback;
        if(fallback.isEmpty()&&Pattern.compile("\\b(?:CryptoJS\\.SHA1|Sha1\\.hash)\\s*\\(").matcher(page).find()
                &&!page.toLowerCase(Locale.ROOT).contains("sha256"))return "0";
        throw new UnsupportedLogin();
    }

    static String challenge(String page,String pw,long seconds,int salt)throws Exception{
        return challenge(page,pw,seconds,salt,"admin","");
    }
    static String challenge(String page,String pw,long seconds,int salt,String user,String fallback)throws Exception{
        String mac=match(page,DEVICE);
        String key=match(page,KEY);
        String hash=loginMode(page,fallback).equals("1")?"SHA-256":"SHA-1";
        String nonce="0_"+mac+"_"+seconds+"_"+salt;
        String first=hashBytes((pw+key).getBytes(UTF_8),hash).toLowerCase(Locale.ROOT);
        String name=user.trim().isEmpty()?"admin":user.trim();
        if(name.length()>64||name.matches(".*\\p{Cc}.*"))throw new IllegalArgumentException();
        return "username="+URLEncoder.encode(name,"UTF-8")+"&logtype=2&nonce="+URLEncoder.encode(nonce,"UTF-8")+"&password="+
            hashBytes((nonce+first).getBytes(UTF_8),hash).toLowerCase(Locale.ROOT);
    }
    void login(String pw) throws Exception {
        String page=request("/web",null);
        String fallback="";
        if(!Pattern.compile(DEVICE).matcher(page).find()||!Pattern.compile(KEY).matcher(page).find())
            throw new UnsupportedLogin();
        if(!Pattern.compile(MODE).matcher(page).find()){
            try{
                JSONObject init=new JSONObject(request("/api/xqsystem/init_info",null));
                if(init.optInt("code",-1)==0)fallback=init.optString("newEncryptMode","");
            }catch(IOException|org.json.JSONException ignored){}
        }
        clientMac=match(page,DEVICE).toUpperCase(Locale.ROOT);
        String form=challenge(page,pw,System.currentTimeMillis()/1000,new SecureRandom().nextInt(10000),username,fallback);

        JSONObject reply=new JSONObject(request("/api/xqsystem/login",form));
        String token=reply.optString("token","");
        if(reply.optInt("code",-1)!=0||!token.matches("[a-zA-Z0-9]+"))throw new Rejected();
        session="/;stok="+token+"/api/";
    }
    JSONObject get(String path) throws Exception {
        if(session==null||Thread.currentThread().isInterrupted())throw new IOException();
        JSONObject reply=new JSONObject(request(session+path,null));
        if(path.equals("xqnetwork/get_ipv6_firewall")&&reply.optInt("code",-1)==1)return reply;
        if(reply.optInt("code",-1)!=0)throw new Rejected();
        return reply;
    }
    JSONObject optional(String path){
        try{return get(path);}catch(Exception e){return new JSONObject();}
    }
    JSONObject post(String path,Map<String,String> fields) throws Exception {
        return change(path,fields,false);
    }
    JSONObject change(String path,Map<String,String> fields,boolean query)throws Exception{
        if(!Snapshot.supported(get(STATUS)))throw new Rejected();
        return sendChange(path,fields,query);
    }
    String controlPage(ModelControl control)throws Exception{
        return request(session.substring(0,session.length()-5)+"/web/"+control.page,null);
    }
    private JSONObject sendChange(String path,Map<String,String> fields,boolean query)throws Exception{
        StringBuilder form=new StringBuilder();
        for(Map.Entry<String,String> e:fields.entrySet()){
            if(form.length()>0)form.append('&');
            form.append(URLEncoder.encode(e.getKey(),"UTF-8")).append('=')
                .append(URLEncoder.encode(e.getValue(),"UTF-8"));
        }
        if(query)return get(path+(path.contains("?")?"&":"?")+form);
        JSONObject reply=new JSONObject(request(session+path,form.toString()));
        if(reply.optInt("code",-1)!=0)throw new Rejected();
        return reply;
    }
    String formPage(NetworkForm form)throws Exception{
        return request(session.substring(0,session.length()-5)+"/web/setting/"+form.page,null);
    }
    void saveForm(Snapshot d,String path,Map<String,String> fields,boolean query)throws Exception{
        for(NetworkForm form:d.forms){
            if(!form.write.equals(path))continue;
            if(query!=(form==NetworkForm.DHCP)||!ModelControl.matches(d,get(STATUS))
                ||!NetworkForm.advertised(formPage(form),path))throw new Rejected();
            JSONObject live=get(form.read);
            if(!form.supports(live))throw new Rejected();
            if(form==NetworkForm.DHCP&&!"0".equals(fields.get("ignore")))throw new Rejected();
            if(form==NetworkForm.WAN){
                String kind=live.getJSONObject("info").getJSONObject("details").getString("wanType");
                String target=fields.get("wanType");
                if(!d.wanTypes.contains(target)||fields.containsKey("wan_name")||
                    !CompatibleWan.types(formPage(form),kind).contains(target))throw new Rejected();
            }
            if(form==NetworkForm.WIFI&&!live.optString("bsd").equals(fields.get("bsd")))throw new Rejected();
            sendChange(path,fields,query);
            return;
        }
        throw new Rejected();
    }
    void compatiblePolicy(Snapshot d,Map<String,String> fields)throws Exception{
        if(!d.dualEnabled||!ModelControl.matches(d,get(STATUS))||
            !CompatibleWan.advertised(formPage(NetworkForm.WAN)))throw new Rejected();
        sendChange("misystem/set_ps_service",fields,false);
    }
    void approveStaged(Snapshot d)throws Exception{
        if(!d.approvalDetected||d.stagedVersion==null||!ModelControl.matches(d,get(STATUS))||
           !NetworkForm.advertised(controlPage(ModelControl.LED),"xqsystem/flash_permission")||
           !d.stagedVersion.equals(CompatibleWan.staged(d,get("xqsystem/upgrade_status"))))throw new Rejected();
        get("xqsystem/flash_permission");
    }
    void saveDetected(Snapshot data,ModelControl control,String next)throws Exception{
        List<String> previous=data.detected.get(control);
        if(previous==null||!control.valid(next)||!ModelControl.matches(data,get(STATUS))
                ||!previous.equals(control.read(this,controlPage(control))))throw new Rejected();
        if(previous.get(0).equals(next))return;
        Map<String,String> fields=new LinkedHashMap<>();
        fields.put(control.param,next);
        if(control==ModelControl.NAME)fields.put("locale",previous.get(1));
        sendChange(control.write,fields,control==ModelControl.NAME||control==ModelControl.UPNP);
        for(int i=1;i<=3;i++){
            Thread.sleep(500L*i);
            if(Arrays.asList(next,previous.get(1)).equals(control.read(this,controlPage(control))))return;
        }
        throw new IOException();
    }
    void rename(String name) throws Exception {
        if(!name.equals(name.trim())||name.isEmpty()||name.getBytes(UTF_8).length>31||
           name.matches("(?s).*[\\p{Cntrl}<>&].*"))throw new IllegalArgumentException();
        if(!Snapshot.supported(get(STATUS)))throw new Rejected();
        String locale=get(NAME).getString("locale");
        get("misystem/set_router_name?name="+URLEncoder.encode(name,"UTF-8")+"&locale="+URLEncoder.encode(locale,"UTF-8"));
        for(int i=1;i<=3;i++){
            Thread.sleep(500L*i);
            if(name.equals(get(NAME).optString("name")))return;
        }
        throw new IOException();
    }
}
