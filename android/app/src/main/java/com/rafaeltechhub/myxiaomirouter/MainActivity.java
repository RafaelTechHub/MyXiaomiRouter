package com.rafaeltechhub.myxiaomirouter;

import android.app.*;
import android.content.*;
import android.graphics.*;
import android.graphics.drawable.GradientDrawable;
import android.os.*;
import android.text.InputType;
import android.view.*;
import android.widget.*;
import java.util.*;
import java.util.concurrent.*;
import java.util.concurrent.atomic.AtomicBoolean;
import org.json.JSONObject;

public final class MainActivity extends Activity {
    final ExecutorService io=Executors.newSingleThreadExecutor();
    final Handler main=new Handler(Looper.getMainLooper());
    final List<double[]> history=new ArrayList<>();
    SharedPreferences prefs;
    final NameSync nameSync=new NameSync(this);
    RouterClient router;
    Snapshot data;
    PrinterStatus printStatus;
    boolean showPrinters;
    LinearLayout root,body;
    TextView notice,download,upload;
    Graph graph;
    boolean dark,busy,polling;
    volatile boolean visible;
    int bg,panel,ink,muted,accent,soft,tab;
    int generation;
    static final int BLUE=0xff185dcc;
    long paused;
    final AtomicBoolean cancel=new AtomicBoolean();
    final String[] tabs={"Home","Devices","Internet","Router"};
    int dp(int n){return Math.round(n*getResources().getDisplayMetrics().density);}
    static String rate(double bytes){
        if(bytes<0||!Double.isFinite(bytes))return "—";
        return String.format(Locale.US,bytes>=125000?"%.2f Mbps":"%.1f kbps",bytes*8/(bytes>=125000?1e6:1e3));
    }
    static String duration(long s){return s<0?"—":String.format(Locale.US,"%dd %dh %dm",s/86400,s/3600%24,s/60%60);}
    @Override public void onCreate(Bundle b){
        super.onCreate(b);

        prefs=getSharedPreferences("routers",MODE_PRIVATE);
        dark=prefs.getBoolean("dark",(getResources().getConfiguration().uiMode&48)==32);
        draw();
    }
    @Override protected void onResume(){
        super.onResume();visible=true;nameSync.start(null);
        if(router!=null&&paused>0&&SystemClock.elapsedRealtime()-paused>300000)logout();
        schedule();
    }
    @Override protected void onPause(){
        visible=false;nameSync.pause();paused=SystemClock.elapsedRealtime();main.removeCallbacks(tick);super.onPause();
    }
    @Override protected void onDestroy(){
        afterUnlock=null;if(authSignal!=null)authSignal.cancel();
        generation++;cancel.set(true);io.shutdown();main.removeCallbacksAndMessages(null);super.onDestroy();
    }
    @Override public void onBackPressed(){
        if(busy){cancel.set(true);return;}
        if(data==null){finish();return;}
        if(tab!=0){tab=0;draw();}else confirm("Disconnect?","Close this router session?",this::logout);
    }
    void logout(){
        printStatus=null;showPrinters=false;
        generation++;picker=null;router=null;data=null;history.clear();tab=0;polling=false;busy=false;cancel.set(true);draw();
    }
    GradientDrawable tile(int color,int radius){
        GradientDrawable d=new GradientDrawable();d.setColor(color);d.setCornerRadius(dp(radius));return d;
    }
    LinearLayout box(LinearLayout parent,boolean horizontal){
        LinearLayout v=new LinearLayout(this);v.setOrientation(horizontal?0:1);
        v.setGravity(Gravity.CENTER_VERTICAL);
        if(parent!=null)parent.addView(v,new LinearLayout.LayoutParams(-1,-2));
        return v;
    }
    void weight(View v){v.setLayoutParams(new LinearLayout.LayoutParams(0,-2,1));}
    TextView text(LinearLayout p,String value,int size,int color,boolean bold){
        TextView t=new TextView(this);
        // Keep getText() canonical for controls whose selections are saved.
        t.setTransformationMethod(new android.text.method.TransformationMethod(){
            public CharSequence getTransformation(CharSequence source,View view){
                return source==null?null:wanText(source.toString());
            }
            public void onFocusChanged(View view,CharSequence text,boolean focused,
                                       int direction,android.graphics.Rect previous){}
        });
        t.setText(value);t.setTextColor(color);t.setTextSize(size);t.setPadding(0,dp(4),0,dp(4));
        t.setTypeface(Typeface.create(bold&&size<17?"sans-serif-medium":"sans-serif",
            bold&&size>=17?Typeface.BOLD:Typeface.NORMAL));
        t.setIncludeFontPadding(false);
        t.setLineSpacing(dp(2),1f);
        t.setGravity(Gravity.CENTER_VERTICAL|Gravity.START);
        p.addView(t);return t;
    }
    void icon(TextView v,String symbol,boolean above,int size){
        int id=getResources().getIdentifier("nav_"+symbol,"drawable",getPackageName());
        if(id==0)return;
        android.graphics.drawable.Drawable mark=getDrawable(id).mutate();
        mark.setTint(v.getCurrentTextColor());
        mark.setBounds(0,0,dp(size),dp(size));
        v.setCompoundDrawablePadding(dp(above?3:9));
        v.setCompoundDrawablesRelative(above?null:mark,above?mark:null,null,null);
    }
    void actionIcon(LinearLayout bar,String name,String description,Runnable action){
        ImageButton control=new ImageButton(this);
        control.setContentDescription(description);
        control.setTooltipText(description);
        control.setImageResource(getResources().getIdentifier("nav_"+name,"drawable",getPackageName()));
        control.setColorFilter(accent);
        control.setScaleType(ImageView.ScaleType.FIT_CENTER);
        control.setPadding(dp(13),dp(13),dp(13),dp(13));
        control.setBackground(new android.graphics.drawable.RippleDrawable(
            android.content.res.ColorStateList.valueOf(0x332d81ed),tile(soft,24),null));
        LinearLayout.LayoutParams dims=new LinearLayout.LayoutParams(dp(48),dp(48));
        dims.setMarginStart(dp(6));
        bar.addView(control,dims);
        control.setOnClickListener(v->{if(!busy)action.run();});
    }
    static String symbol(String title){
        switch(title){
            case "Home":case "All router settings":return "home";
            case "DHCP server":case "Reservations":case "Devices":return "devices";
            case "WAN setup":case "Primary WAN":case "Dynamic DNS":case "Internet":return "globe";
            case "Network map":case "Port forwarding":case "Dual WAN policy":return "tree";
            case "Wireless networks":case "Wi-Fi filter":case "Wi-Fi QR":case "Radio settings":return "wifi";
            case "Phone speed test":case "QoS":case "DNS benchmark":return "speed";
            case "Device access":case "Network health":case "Admin access":case "VPN client":case "Access":case "DMZ":return "shield";
            case "Xiaomi firmware":case "Backup & firmware":case "Check for firmware updates":return "down";
            case "Live traffic":case "Failover test":return "activity";
            case "System tools":case "Advanced networking":case "Advanced settings":case "Detected settings":return "settings";
            case "Router details":case "Saved routers":case "Router login":return "router";
            case "Connect":return "next";
            case "Find routers on Wi-Fi":return "search";
            case "Switch router":return "switcher";
            default:return null;
        }
    }
    android.content.res.ColorStateList toggleTint(){
        return new android.content.res.ColorStateList(
            new int[][]{{android.R.attr.state_checked},{}},new int[]{accent,muted});
    }
    void styleToggle(CompoundButton control){
        control.setMinHeight(dp(48));
        control.setTextColor(ink);
        if(control instanceof Switch){
            Switch sw=(Switch)control;
            sw.setThumbTintList(toggleTint());
            sw.setTrackTintList(toggleTint().withAlpha(100));
            sw.setSwitchPadding(dp(12));
        }else control.setButtonTintList(toggleTint());
    }
    void destination(LinearLayout parent,String title,Runnable open){
        TextView row=button(parent,title,false,open);
        row.setGravity(Gravity.CENTER_VERTICAL|Gravity.START);
        row.setTextColor(ink);
        row.setTextSize(16);
        row.setMinHeight(dp(56));
        row.setPadding(dp(8),dp(8),dp(8),dp(8));
        String key=symbol(title);
        icon(row,key==null?"settings":key,false,24);
        android.graphics.drawable.Drawable next=getDrawable(getResources().getIdentifier("nav_next","drawable",getPackageName())).mutate();
        next.setTint(muted);next.setBounds(0,0,dp(20),dp(20));
        row.setCompoundDrawablesRelative(row.getCompoundDrawablesRelative()[0],null,next,null);
        row.setBackground(new android.graphics.drawable.RippleDrawable(
            android.content.res.ColorStateList.valueOf(0x332d81ed),tile(panel,12),null));
    }
    TextView button(LinearLayout p,String label,boolean primary,Runnable action){
        TextView b=text(p,label,14,primary?Color.WHITE:accent,true);
        b.setGravity(Gravity.CENTER);b.setMinHeight(dp(48));b.setPadding(dp(8),dp(10),dp(8),dp(10));
        b.setIncludeFontPadding(false);
        b.setFocusable(true);
        b.setBackground(new android.graphics.drawable.RippleDrawable(
            android.content.res.ColorStateList.valueOf(primary?0x44ffffff:0x332d81ed),
            tile(primary?BLUE:soft,24),null));
        LinearLayout.LayoutParams lp=new LinearLayout.LayoutParams(p.getOrientation()==0?0:-1,-2,p.getOrientation()==0?1:0);
        int gap=p.getOrientation()==LinearLayout.HORIZONTAL?dp(3):0;
        lp.setMargins(gap,dp(4),gap,dp(4));b.setLayoutParams(lp);
        String symbol=symbol(label);
        if(symbol!=null){
            boolean row=p.getOrientation()==LinearLayout.HORIZONTAL;
            icon(b,symbol,row,20);
            if(!row){
                b.setGravity(Gravity.CENTER_VERTICAL|Gravity.START);
                b.setPadding(dp(16),dp(10),dp(16),dp(10));
            }
        }
        b.setOnClickListener(v->{if(!busy)action.run();});return b;
    }
    LinearLayout card(String title){
        LinearLayout c=box(body,false);c.setBackground(tile(panel,18));c.setPadding(dp(16),dp(12),dp(16),dp(12));
        ((LinearLayout.LayoutParams)c.getLayoutParams()).bottomMargin=dp(12);
        TextView heading=text(c,title,18,ink,true);
        heading.setPadding(0,dp(4),0,dp(10));
        if(android.os.Build.VERSION.SDK_INT>=28)heading.setAccessibilityHeading(true);
        String symbol=symbol(title);
        if(symbol!=null)icon(heading,symbol,false,21);
        return c;
    }
    void field(LinearLayout p,String label,String value){
        LinearLayout row=box(p,true);
        weight(text(row,label,13,muted,false));
        TextView v=text(row,value,14,ink,true);v.setGravity(Gravity.CENTER_VERTICAL|Gravity.END);weight(v);
    }
    EditText input(LinearLayout p,String hint,String value,boolean secret){
        EditText e=new EditText(this);e.setIncludeFontPadding(false);e.setMinHeight(dp(48));e.setSingleLine();e.setTextSize(16);e.setTextColor(ink);e.setHintTextColor(muted);
        e.setHint(wanText(hint));e.setInputType(InputType.TYPE_CLASS_TEXT|(secret?InputType.TYPE_TEXT_VARIATION_PASSWORD:InputType.TYPE_TEXT_FLAG_NO_SUGGESTIONS));
        e.setSaveEnabled(false);e.setText(value);
        GradientDrawable focused=tile(panel,8),rest=tile(panel,8);
        focused.setStroke(dp(2),accent);rest.setStroke(dp(1),muted);
        android.graphics.drawable.StateListDrawable outline=new android.graphics.drawable.StateListDrawable();
        outline.addState(new int[]{android.R.attr.state_focused},focused);
        outline.addState(new int[]{},rest);
        e.setBackground(outline);e.setMinHeight(dp(56));e.setPadding(dp(12),dp(14),dp(12),dp(14));
        if(!secret)p.addView(e,new LinearLayout.LayoutParams(-1,-2));
        else{
            LinearLayout row=box(p,true);row.addView(e);weight(e);
            ImageButton eye=new ImageButton(this);
            eye.setBackground(tile(soft,10));
            LinearLayout.LayoutParams eyeSize=new LinearLayout.LayoutParams(dp(56),dp(56));
            eyeSize.setMarginStart(dp(8));
            row.addView(eye,eyeSize);
            visibilityIcon(eye,false);
            eye.setOnClickListener(v->{
                boolean show=e.getTransformationMethod()!=null;
                e.setTransformationMethod(show?null:android.text.method.PasswordTransformationMethod.getInstance());
                e.setSelection(e.length());
                visibilityIcon(eye,show);
            });
        }
        View line=secret?(View)e.getParent():e;
        if(p.getOrientation()==LinearLayout.VERTICAL){
            LinearLayout.LayoutParams lp=(LinearLayout.LayoutParams)line.getLayoutParams();
            lp.bottomMargin=dp(8);
            int idx=p.indexOfChild(line);
            if(idx>0 && p.getChildAt(idx-1) instanceof TextView){
                TextView caption=(TextView)p.getChildAt(idx-1);
                if(hint.equals(caption.getText().toString())){
                    e.setId(View.generateViewId());
                    caption.setLabelFor(e.getId());
                    e.setHint(null);
                }
            }
        }
        return e;
    }
    void visibilityIcon(ImageButton eye,boolean shown){
        String action=shown?"Hide password":"Show password";
        eye.setContentDescription(action);eye.setTooltipText(action);
        Bitmap icon=Bitmap.createBitmap(dp(28),dp(28),Bitmap.Config.ARGB_8888);
        Canvas c=new Canvas(icon);c.scale(icon.getWidth()/28f,icon.getHeight()/28f);
        Paint pen=new Paint(Paint.ANTI_ALIAS_FLAG);
        pen.setColor(accent);pen.setStyle(Paint.Style.STROKE);pen.setStrokeWidth(2);
        Path outline=new Path();outline.moveTo(2,14);outline.quadTo(14,-2,26,14);outline.quadTo(14,30,2,14);
        c.drawPath(outline,pen);c.drawCircle(14,14,4,pen);
        if(shown)c.drawLine(4,3,24,25,pen);
        eye.setImageBitmap(icon);
    }
    void confirm(String title,String detail,Runnable ok){
        new AlertDialog.Builder(this).setTitle(wanText(title)).setMessage(wanText(detail)).setNegativeButton("Cancel",null)
            .setPositiveButton("Continue",(dialog,id)->{if(!busy)ok.run();}).show();
    }
    private Runnable afterUnlock;
    private CancellationSignal authSignal;
    Maintenance picker;
    private Bitmap pendingImage;
    void screenTools(){
        new AlertDialog.Builder(this).setTitle("Screen controls")
            .setItems(new String[]{"Save screenshot","Save and share screenshot","Scroll to top"},(dialog,i)->{
                if(i==2){((ScrollView)body.getParent()).smoothScrollTo(0,0);return;}
                confirm("Capture visible screen?","Network details may be visible. Password fields will be hidden.",()->{
                    pendingImage=ScreenCapture.capture(root);
                    try{
                        startActivityForResult(new Intent(Intent.ACTION_CREATE_DOCUMENT).addCategory(Intent.CATEGORY_OPENABLE)
                            .setType("image/png").putExtra(Intent.EXTRA_TITLE,"Router-"+System.currentTimeMillis()+".png"),701+i);
                    }catch(ActivityNotFoundException e){pendingImage.recycle();pendingImage=null;notice.setText("No file picker available.");}
                });
            }).show();
    }
    @Override protected void onActivityResult(int code,int status,Intent result){
        super.onActivityResult(code,status,result);
        if(code==SyncScanner.REQUEST){
            if(status==RESULT_OK&&result!=null&&router!=null)nameSync.scanned(result.getStringExtra("sync"));
            return;
        }
        if(code==703){finishUnlock(status==RESULT_OK);return;}
        if(code>=710&&code<=712){
            Maintenance current=picker;picker=null;
            if(current!=null&&status==RESULT_OK&&result!=null)current.selected(code,result.getData());
            return;
        }
        if(code!=701&&code!=702)return;
        Bitmap image=pendingImage;pendingImage=null;
        if(image==null)return;
        if(status!=RESULT_OK||result==null||result.getData()==null){image.recycle();return;}
        android.net.Uri uri=result.getData();
        io.execute(()->{
            try(java.io.OutputStream out=getContentResolver().openOutputStream(uri,"w")){
                if(out==null||!image.compress(Bitmap.CompressFormat.PNG,100,out))throw new java.io.IOException();
            }catch(Exception e){main.post(()->notice.setText("Screenshot could not be saved."));return;}
            finally{image.recycle();}
            main.post(()->{
                if(isDestroyed()||isFinishing())return;
                notice.setText("Screenshot saved.");
                if(code==702)try{
                    Intent share=new Intent(Intent.ACTION_SEND).setType("image/png").putExtra(Intent.EXTRA_STREAM,uri)
                        .addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION);
                    share.setClipData(ClipData.newRawUri("Screenshot",uri));
                    startActivity(Intent.createChooser(share,"Share screenshot"));
                }catch(RuntimeException e){notice.setText("Saved. Share from the Files app.");}
            });
        });
    }
    void draw(){
        main.removeCallbacks(tick);
        bg=dark?0xff0b1628:0xffeef4fc;panel=dark?0xff14243b:Color.WHITE;ink=dark?0xffedf5ff:0xff112e54;
        muted=dark?0xffaec5e3:0xff486489;accent=dark?0xff94c6ff:0xff1556b7;soft=dark?0xff213858:0xffe3edfc;
        root=box(null,false);root.setBackgroundColor(bg);
        root.setOnApplyWindowInsetsListener((view,insets)->{
            view.setPadding(insets.getSystemWindowInsetLeft(),insets.getSystemWindowInsetTop(),insets.getSystemWindowInsetRight(),insets.getSystemWindowInsetBottom());
            return insets;
        });
        setContentView(root);
        getWindow().getDecorView().setSystemUiVisibility(dark?0:View.SYSTEM_UI_FLAG_LIGHT_STATUS_BAR|View.SYSTEM_UI_FLAG_LIGHT_NAVIGATION_BAR);
        LinearLayout top=box(root,true);top.setPadding(dp(16),dp(8),dp(16),0);
        weight(text(top,data==null?"MyXiaomiRouter":tabs[tab],21,ink,true));
        actionIcon(top,dark?"sun":"moon",dark?"Light theme":"Dark theme",()->{
            dark=!dark;prefs.edit().putBoolean("dark",dark).apply();draw();
        });
        if(data!=null){
            actionIcon(top,"refresh","Refresh",()->load(router,null,null));
            actionIcon(top,"more","Screen controls",this::screenTools);
        }
        notice=text(root,data==null?"DIRECT LAN ACCESS":router.host+"   /   "+(router.secure?"HTTPS":"HTTP")+"   /   "+data.model,12,muted,true);
        notice.setPadding(dp(16),dp(6),dp(16),dp(12));
        ScrollView scroll=new ScrollView(this);
        root.addView(scroll,new LinearLayout.LayoutParams(-1,0,1));
        body=box(null,false);body.setPadding(dp(16),dp(4),dp(16),dp(12));scroll.addView(body);
        if(data==null){login();return;}
        if(tab==0)overview();else if(tab==1)devices();else if(tab==2)internet();else settings();
        LinearLayout nav=box(root,true);
        nav.setBackgroundColor(panel);
        nav.setPadding(dp(4),dp(8),dp(4),dp(8));
        String[] icons={"home","devices","globe","router"};
        for(int i=0;i<tabs.length;i++){
            final int n=i;
            boolean current=tab==i;
            LinearLayout item=box(nav,false);
            weight(item);
            item.setGravity(Gravity.CENTER);
            item.setSelected(current);
            item.setContentDescription(tabs[i]);
            item.setFocusable(true);
            item.setOnClickListener(v->{tab=n;draw();});
            item.setBackground(new android.graphics.drawable.RippleDrawable(
                android.content.res.ColorStateList.valueOf(0x332d81ed),null,tile(Color.WHITE,24)));
            ImageView mark=new ImageView(this);
            mark.setImageResource(getResources().getIdentifier("nav_"+icons[i],"drawable",getPackageName()));
            mark.setColorFilter(current?accent:muted);
            mark.setPadding(0,dp(4),0,dp(4));
            mark.setScaleType(ImageView.ScaleType.FIT_CENTER);
            if(current)mark.setBackground(tile(soft,16));
            item.addView(mark,new LinearLayout.LayoutParams(dp(56),dp(32)));
            TextView caption=text(item,tabs[i],12,current?ink:muted,current);
            caption.setImportantForAccessibility(View.IMPORTANT_FOR_ACCESSIBILITY_NO);
            caption.setGravity(Gravity.CENTER);
        }
        schedule();
    }
    void login(){
        LinearLayout c=card("Router login");
        text(c,"Saved logins use your screen lock.",14,muted,false);
        String last=prefs.getString("last","192.168.31.1");
        text(c,"Router address",13,ink,true);
        EditText host=input(c,"Private IPv4 address",last,false);
        text(c,"Router username",13,ink,true);
        EditText account=input(c,"admin",prefs.getString("account."+last,"admin"),false);
        text(c,"Administrator password",13,ink,true);
        EditText pass=input(c,"Password","",true);
        CheckBox https=new CheckBox(this);https.setText("Use HTTPS");styleToggle(https);
        https.setChecked(prefs.getBoolean("secure."+last,true));c.addView(https);
        Switch remember=new Switch(this);styleToggle(remember);
        remember.setText("Remember password");remember.setTextColor(ink);remember.setMinHeight(dp(44));c.addView(remember);
        Runnable update=()->{
            String ip=host.getText().toString().trim();
            boolean known=prefs.contains("vault."+ip)&&https.isChecked()==prefs.getBoolean("secure."+ip,true);
            remember.setChecked(known);pass.setHint(known?"Use saved password":"Password");
        };
        host.addTextChangedListener(new android.text.TextWatcher(){
            public void beforeTextChanged(CharSequence s,int i,int n,int m){}
            public void onTextChanged(CharSequence s,int i,int n,int m){pass.setText("");account.setText(prefs.getString("account."+s.toString().trim(),"admin"));update.run();}
            public void afterTextChanged(android.text.Editable s){}
        });
        https.setOnCheckedChangeListener((v,on)->update.run());
        remember.setOnCheckedChangeListener((v,on)->{if(!on)pass.setHint("Password");});
        update.run();
        text(c,"HTTPS verifies the router. HTTP is unencrypted.",12,muted,false);
        Discovery.render(this,c,host,pass,https);
        button(c,"Connect",true,()->{
            String ip;
            try{ip=RouterClient.validateHost(host.getText().toString());}catch(Exception e){notice.setText("Enter a private IPv4 address.");return;}
            String pw=pass.getText().toString();
            String username=account.getText().toString().trim().isEmpty()?"admin":account.getText().toString().trim();
            if(pw.isEmpty()&&!username.equals(prefs.getString("account."+ip,"admin"))){
                pass.setError("Enter the password for this account.");return;
            }
            boolean keep=remember.isChecked();
            if(pw.isEmpty()&&(!keep||!prefs.contains("vault."+ip))){pass.setError("Enter your router password.");return;}
            boolean secure=https.isChecked();
            String saved=prefs.getString("pin."+ip,null);
            if(!secure&&saved!=null){notice.setText("This router has a trusted HTTPS certificate. Use HTTPS.");return;}
            pass.setText("");
            if(secure && saved==null){
                run("Checking certificate…",()->RouterClient.fingerprint(ip),digest->{
                    notice.setText("Verify the router certificate");
                    confirm("Trust "+ip+"?","Compare this SHA-256 fingerprint with a trusted copy before saving it.\n\n"+digest,
                        ()->connect(ip,username,pw,true,digest,keep));
                });
            }else if(secure)connect(ip,username,pw,true,saved,keep);
            else confirm("Use HTTP?","The connection to "+ip+" is unencrypted. Use only on a trusted LAN.",()->connect(ip,username,pw,false,null,keep));
        });
        Set<String> saved=prefs.getStringSet("profiles",Collections.emptySet());
        if(!saved.isEmpty()){
            LinearLayout profiles=card("Saved routers");
            for(String ip:new TreeSet<>(saved)){
                button(profiles,prefs.getString("name."+ip,ip)+"   ·   "+ip,false,()->{
                    host.setText(ip);pass.setText("");https.setChecked(prefs.getBoolean("secure."+ip,true));
                });
                if(prefs.contains("vault."+ip))button(profiles,"Forget password · "+ip,false,()->confirm("Forget password?","Keep this router profile and remove its saved login.",()->{
                    prefs.edit().remove("vault."+ip).apply();draw();
                }));
                button(profiles,"Forget "+ip,false,()->confirm("Forget router?","Remove this address and its trusted certificate from the phone?",()->{
                    Set<String> copy=new HashSet<>(saved);copy.remove(ip);
                    prefs.edit().putStringSet("profiles",copy).remove("name."+ip).remove("account."+ip).remove("secure."+ip).remove("vault."+ip).remove("pin."+ip).remove("last").apply();draw();
                }));
            }
        }
    }
    void connect(String ip,String username,String pw,boolean secure,String pin,boolean keep){
        if(afterUnlock!=null||busy)return;
        Runnable login=()->{
            try{RouterClient client=new RouterClient(ip,secure,pin);client.username=username;load(client,pw,pin,keep);}
            catch(Exception ex){notice.setText("Unable to set up router connection.");}
        };
        if(!keep&&!pw.isEmpty()){login.run();return;}
        KeyguardManager manager=getSystemService(KeyguardManager.class);
        if(manager==null||!manager.isDeviceSecure()){
            notice.setText("Set a screen lock in Android Settings or turn off Remember password and sign in manually.");
            return;
        }
        afterUnlock=login;
        notice.setText("Unlock to continue…");
        try{
            if(Build.VERSION.SDK_INT>=30)promptUnlock(ip);
            else{
                Intent prompt=manager.createConfirmDeviceCredentialIntent("Unlock MyXiaomiRouter","Router "+ip);
                if(prompt==null){finishUnlock(false);return;}
                startActivityForResult(prompt,703);
            }
        }catch(RuntimeException unavailable){finishUnlock(false);}
    }
    @android.annotation.TargetApi(30)
    private void promptUnlock(String ip){
        authSignal=new CancellationSignal();
        new android.hardware.biometrics.BiometricPrompt.Builder(this)
            .setTitle("Unlock MyXiaomiRouter").setSubtitle("Router "+ip)
            .setAllowedAuthenticators(android.hardware.biometrics.BiometricManager.Authenticators.DEVICE_CREDENTIAL)
            .build().authenticate(authSignal,getMainExecutor(),new android.hardware.biometrics.BiometricPrompt.AuthenticationCallback(){
                @Override public void onAuthenticationSucceeded(android.hardware.biometrics.BiometricPrompt.AuthenticationResult result){
                    finishUnlock(result.getAuthenticationType()==android.hardware.biometrics.BiometricPrompt.AUTHENTICATION_RESULT_TYPE_DEVICE_CREDENTIAL);
                }
                @Override public void onAuthenticationError(int code,CharSequence message){finishUnlock(false);}
            });
    }
    private void finishUnlock(boolean success){
        Runnable approved=afterUnlock;afterUnlock=null;authSignal=null;
        if(approved==null||isDestroyed()||isFinishing())return;
        if(success&&router==null&&!busy)approved.run();
        else notice.setText("Unlock cancelled. No sign-in request sent.");
    }
    void load(RouterClient client,String password,String pin){load(client,password,pin,false);}
    void load(RouterClient client,String password,String pin,boolean keep){
        String[] sealed={null};
        run(password==null?"Updating router data…":"Signing in…",()->{
            if(password!=null){
                String plain=password;
                if(plain.isEmpty())try{plain=Vault.open(client.host,pin,prefs.getString("vault."+client.host,""));}
                catch(Exception ex){throw new WanSettings.Problem("Saved login unavailable. Enter your password again.");}
                if(keep){
                    String saved=prefs.getString("vault."+client.host,"");
                    if(password.isEmpty()&&saved.startsWith("v2:"))sealed[0]=saved;
                    else try{sealed[0]=Vault.seal(client.host,pin,plain);}
                    catch(Exception ex){throw new WanSettings.Problem("Could not protect this login. Check your screen lock or sign in without saving.");}
                }
                client.login(plain);
            }
            return Snapshot.read(client);
        },fresh->{
            if(password!=null){printStatus=null;showPrinters=false;}
            router=client;data=fresh;nameSync.start(null);
            Set<String> saved=new HashSet<>(prefs.getStringSet("profiles",Collections.emptySet()));saved.add(client.host);
            SharedPreferences.Editor editor=prefs.edit().putStringSet("profiles",saved).putString("last",client.host)
                .putString("name."+client.host,data.name).putBoolean("secure."+client.host,client.secure);
            if(!client.username.equals(prefs.getString("account."+client.host,"admin")))editor.remove("vault."+client.host);
            editor.putString("account."+client.host,client.username);
            if(pin!=null)editor.putString("pin."+client.host,pin);
            if(password!=null&&keep)editor.putString("vault."+client.host,sealed[0]);
            editor.apply();sample();draw();

            if(password!=null)Compatibility.prompt(this);
        });
    }
    interface Done<T>{void accept(T t);}
    <T> void run(String message,Callable<T> work,Done<T> done){
        if(busy)return;
        busy=true;notice.setText(message);final int id=generation;
        io.execute(()->{
            try{
                T result=work.call();
                main.post(()->{if(id==generation){busy=false;notice.setText("Ready");done.accept(result);}});
            }catch(Exception ex){
                main.post(()->{if(id==generation){
                    busy=false;
                    notice.setText(ex instanceof RouterClient.UnsupportedLogin?"Unsupported MiWiFi login format. Check the local router address and initial setup. No password sent.":ex instanceof WanSettings.Problem?ex.getMessage():ex instanceof IllegalArgumentException?"Check the entered value.":ex instanceof RouterClient.Rejected?
                        "Router declined the request. Check credentials or reconnect.":"Request unconfirmed. Check the LAN, address and certificate, then refresh.");
                }});
            }
        });
    }

    void sample(){
        if(data.down<0||data.up<0||!Double.isFinite(data.down)||!Double.isFinite(data.up))return;
        long now=SystemClock.elapsedRealtime();
        if(!history.isEmpty()&&now-history.get(history.size()-1)[0]>20000)history.clear();
        history.add(new double[]{now,data.down,data.up});
        if(history.size()>60)history.remove(0);
    }
    void schedule(){
        main.removeCallbacks(tick);
        if(visible&&tab==0&&data!=null){
            PowerManager power=getSystemService(PowerManager.class);
            main.postDelayed(tick,power!=null&&power.isPowerSaveMode()?20000:5000);
        }
    }
    final Runnable tick=new Runnable(){
        public void run(){
            if(!visible||tab!=0||router==null)return;
            if(busy||polling){schedule();return;}
            final int id=generation;
            final RouterClient client=router;
            polling=true;
            io.execute(()->{
                JSONObject status=client.optional(RouterClient.STATUS);
                main.post(()->{
                    if(id!=generation)return;
                    polling=false;
                    if(tab==0&&!busy){
                        if(status.has("wan")){
                            data.status(status);sample();
                            download.setText(rate(data.down));upload.setText(rate(data.up));
                            graph.invalidate();notice.setText(client.host+"   /   Live · 5 s samples");
                        }else notice.setText("Last reading shown. Check your connection.");
                    }
                    schedule();
                });
            });
        }
    };
    void overview(){
        LinearLayout hero=card(data.name);
        hero.setBackground(tile(BLUE,20));((TextView)hero.getChildAt(0)).setTextColor(Color.WHITE);
        icon((TextView)hero.getChildAt(0),"router",false,27);
        text(hero,data.policy,15,Color.WHITE,false);
        for(String port:new String[]{"WAN1","WAN2"}){
            if(port.equals("WAN2")&&data.wan2.isEmpty())continue;
            if(!wanTitle(port).equals(port))text(hero,port,14,Color.WHITE,false);
        }
        text(hero,(data.hasClients?data.devices.size()+" online":"Clients unknown")+"    ·    Uptime "+duration(data.uptime),13,0xffe2efff,false);
        LinearLayout c=card("Live traffic");
        LinearLayout rates=box(c,true);
        LinearLayout left=box(rates,false),right=box(rates,false);weight(left);weight(right);
        icon(text(left,"Download",13,accent,true),"down",false,17);
        icon(text(right,"Upload",13,dark?0xff5bdfc0:0xff017260,true),"up",false,17);
        download=text(left,rate(data.down),16,ink,true);upload=text(right,rate(data.up),16,ink,true);
        download.setFontFeatureSettings("tnum");upload.setFontFeatureSettings("tnum");
        graph=new Graph(this,dark,history,null);c.addView(graph,new LinearLayout.LayoutParams(-1,dp(142)));
        LinearLayout map=card("Network map");
        Graph tree=new Graph(this,dark,null,data);
        map.addView(tree,new LinearLayout.LayoutParams(-1,dp(204)));
        tree.setOnClickListener(v->{if(!busy){tab=1;draw();}});
        button(map,"Devices",false,()->{tab=1;draw();});
        LinearLayout check=card("Network health");
        if(data.health.isEmpty())text(check,"No issues detected in the reported link settings. Internet access has not been tested.",14,muted,false);
        for(String warning:data.health)text(check,warning,14,ink,false);
    }
    void devices(){
        button(body,showPrinters?"Hide printers":"Printers",false,()->{showPrinters=!showPrinters;draw();});
        if(showPrinters)PrinterPanel.dashboard(this);
        LinearLayout map=box(body,false);
        LinearLayout c=card(data.devices.size()+" network nodes");
        text(c,"Sorted by combined traffic at last refresh",13,muted,false);
        EditText search=input(c,"Search name, IP or MAC","",false);
        LinearLayout list=box(body,false);
        showClients(map,list,"");
        search.addTextChangedListener(new android.text.TextWatcher(){
            public void beforeTextChanged(CharSequence s,int start,int count,int after){}
            public void onTextChanged(CharSequence s,int start,int before,int count){showClients(map,list,s.toString().toLowerCase(Locale.ROOT));}
            public void afterTextChanged(android.text.Editable value){}
        });
    }
    void showClients(LinearLayout map,LinearLayout list,String query){
        list.removeAllViews();
        List<Snapshot.Device> matches=new ArrayList<>();
        for(Snapshot.Device d:data.devices){
            if(!(display(d)+" "+d.link+" "+d.name+" "+d.ip+" "+d.mac).toLowerCase(Locale.ROOT).contains(query))continue;
            matches.add(d);
        }
        map.removeAllViews();
        if(!matches.isEmpty())DeviceMap.render(this,map,matches);
        for(Snapshot.Device d:matches){
            LinearLayout row=box(list,false);row.setBackground(tile(panel,16));row.setPadding(dp(14),dp(9),dp(14),dp(10));
            ((LinearLayout.LayoutParams)row.getLayoutParams()).bottomMargin=dp(9);
            text(row,display(d),16,ink,true);text(row,d.link+"   ·   "+d.ip,13,muted,false);
            text(row,"↓ "+rate(d.down)+"     ↑ "+rate(d.up),14,accent,true);
            row.setOnClickListener(v->inspect(d));
        }
        if(list.getChildCount()==0)text(list,"No matching devices.",14,muted,false);
    }
    String key(Snapshot.Device d){
        return "device."+router.host+"."+d.mac.toUpperCase(Locale.ROOT).replace('-',':');
    }
    String display(Snapshot.Device d){return prefs.getString(key(d),d.name);}
    void inspect(Snapshot.Device d){
        String id=key(d);
        AlertDialog.Builder b=new AlertDialog.Builder(this).setTitle(display(d)).setMessage(
            "Reported name   "+d.name+"\n"+d.link+"\nIP   "+d.ip+"\nMAC   "+d.mac+"\nInternet   "+d.access+
            "\nOnline   "+duration(d.seconds)+"\nDownload   "+rate(d.down)+"\nUpload   "+rate(d.up));
        if(!d.mac.matches("(?i)([0-9a-f]{2}[:-]){5}[0-9a-f]{2}")||d.mac.matches("(?i)(00[:-]){5}00|(ff[:-]){5}ff")){
            b.setPositiveButton("Close",null).show();return;
        }
        EditText input=new EditText(this);
        input.setHint("Nickname on this phone");input.setSingleLine(true);
        input.setText(prefs.getString(id,""));
        LinearLayout options=box(null,false);
        options.setPadding(dp(18),0,dp(18),0);
        options.addView(input);
        AlertDialog dialog=b.setView(options).setNegativeButton("Cancel",null).setPositiveButton("Save name",null)
            .setNeutralButton("Reset",(v,i)->{nameSync.save(id,"");draw();}).show();
        if(data.editable&&d.manageable&&!d.mac.equalsIgnoreCase(router.clientMac)){
            button(options,"Device access",false,()->{
                dialog.dismiss();
                DeviceAccess.open(this,d);
            });
        }
        dialog.getButton(-1).setOnClickListener(v->{
            String name=input.getText().toString().trim();
            if(name.isEmpty()||name.length()>48||name.matches(".*\\p{Cc}.*")){
                input.setError("Use 1–48 characters or tap Reset");return;
            }
            nameSync.save(id,name);dialog.dismiss();draw();
        });
    }
    void facts(String title,Map<String,String> rows){
        if(rows.isEmpty())return;
        LinearLayout c=card(title);
        for(Map.Entry<String,String> row:rows.entrySet())field(c,row.getKey(),row.getValue());
    }
    String wanText(String value){
        if(router==null||value==null||!value.contains("WAN"))return value;
        return WanLabels.display(value,wanTitle("WAN1"),wanTitle("WAN2"));
    }
    String wanTitle(String port){
        String name=prefs.getString("uplink."+router.host+"."+port,"");
        return name.isEmpty()?port:port+" · "+name;
    }
    void editWanName(String port){
        String key="uplink."+router.host+"."+port;
        EditText name=new EditText(this);
        name.setSingleLine();name.setHint("Local display name");
        name.setFilters(new android.text.InputFilter[]{new android.text.InputFilter.LengthFilter(24)});
        name.setText(prefs.getString(key,""));name.setSelectAllOnFocus(true);
        new AlertDialog.Builder(this).setTitle("Name "+port)
            .setMessage("Leave blank to reset. Paired devices sync automatically.")
            .setView(name).setNegativeButton("Cancel",null)
            .setPositiveButton("Save",(dialog,which)->{
                String value=name.getText().toString().trim();
                nameSync.save(key,value);
                draw();
                notice.setText("Display name saved");
            }).show();
    }
    void internet(){
        LinearLayout names=card("Connection names");
        for(String port:new String[]{"WAN1","WAN2"}){
            if(port.equals("WAN2")&&data.wan2.isEmpty())continue;
            TextView control=button(names,port,false,()->{});
            control.setOnClickListener(v->editWanName(port));
            control.setTooltipText("Name "+port);
        }
        Performance.render(this);
        WanSettings.render(this);
        if(data.editable&&!data.wan2.isEmpty()){Adaptive.dns(this);Adaptive.render(this);}
        LinearLayout c=card("Phone speed test");
        text(c,data.policy+" · "+(data.wan2.isEmpty()?"WAN1":"WAN1 / WAN2"),14,accent,true);
        text(c,"Uses this phone’s current network. Turn off mobile data and VPN to test your home Wi-Fi alone.",14,muted,false);
        TextView result=text(c,"",15,ink,true);
        TextView start=button(c,"Run speed test",true,()->confirm("Run speed test?","Transfer up to 100 MB of synthetic test data using four HTTPS connections to Cloudflare? Your data plan may be charged.",()->{
            cancel.set(false);result.setText("Measuring download and upload…");
            run("Testing from your phone…",()->PhoneTest.measure(cancel),summary->{
                result.setText(summary);notice.setText("Phone to Cloudflare");
            });
        }));
        TextView stop=button(c,"Stop test",false,()->{});
        stop.setOnClickListener(v->{if(busy){cancel.set(true);notice.setText("Stopping…");}});
        text(c,data.policy,14,accent,true);
        facts("WAN1",data.wan1);facts("WAN2",data.wan2);
        facts("Wireless networks",data.wireless);
    }
    void tool(Runnable show){
        body.removeAllViews();
        button(body,"All router settings",false,this::draw);
        show.run();
        ((ScrollView)body.getParent()).scrollTo(0,0);
    }
    void settings(){
        nameSync.settings();
        if(data.editable)new Services(this);
        LinearLayout c=card("Router details");
        field(c,"Model",data.model);field(c,"Firmware",data.firmware);field(c,"Uptime",duration(data.uptime));
        field(c,"Transport",router.secure?"Pinned HTTPS":"HTTP");
        if(data.editable){
            LinearLayout form=card("Router name");
            EditText name=input(form,"Name",data.name,false);
            button(form,"Review name",true,()->{
                String next=name.getText().toString();
                if(next.equals(data.name))return;
                RouterClient current=router;
                confirm("Rename router?","Set "+current.host+" to “"+next+"”? This changes the router name only.",()->
                    run("Saving and verifying…",()->{current.rename(next);return next;},saved->{
                        data.name=saved;prefs.edit().putString("name."+current.host,saved).apply();draw();notice.setText("Name verified on router");
                    }));
            });
        }else if(data.detected.isEmpty())text(c,data.forms.isEmpty()?"Read-only compatibility mode":"See Advanced settings",13,accent,true);
        else {
            LinearLayout controls=card("Detected settings");
            Snapshot before=data;
            RouterClient current=router;
            before.detected.forEach((control,values)->{
                String value=values.get(0);
                boolean rename=control==ModelControl.NAME;
                EditText entry=rename?input(controls,control.title,value,false):null;
                String toggle=value.equals("1")?"Disable ":"Enable ";
                button(controls,rename?"Review name":toggle+control.title,false,()->{
                    String next=rename?entry.getText().toString():value.equals("1")?"0":"1";
                    if(!control.valid(next)){notice.setText("Use 1–31 bytes without surrounding spaces or < > &.");return;}
                    confirm(rename?"Rename to "+next+"?":toggle+control.title+"?",
                        current.host+" · "+(control==ModelControl.UPNP?"UPnP can open incoming ports.":"Wireless changes may disconnect clients."),
                        ()->run("Saving and verifying…",()->{current.saveDetected(before,control,next);return next;},
                            saved->load(current,null,null)));
                });
            });
        }
        Compatibility.render(this);
        Advanced.render(this);
        button(body,"Switch router",true,this::logout);
        text(body,"MyXiaomiRouter for Android   ·   0.25.0",12,muted,false);
    }
}
