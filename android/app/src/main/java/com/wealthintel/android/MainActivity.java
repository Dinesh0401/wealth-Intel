package com.wealthintel.android;
import android.app.Activity;
import android.app.AlertDialog;
import android.text.InputType;
import android.util.Base64;
import java.net.URL;
import javax.net.ssl.HttpsURLConnection;
import java.io.InputStream;
import java.io.ByteArrayOutputStream;
import java.nio.charset.StandardCharsets;
import org.json.JSONObject;
import org.json.JSONArray;
import android.content.Intent;
import android.graphics.Color;
import android.graphics.drawable.GradientDrawable;
import android.net.Uri;
import android.os.Build;
import android.os.Bundle;
import android.view.Gravity;
import android.view.View;
import android.view.WindowInsets;
import android.webkit.*;
import android.widget.*;

public final class MainActivity extends Activity {
    private WebView web;
    private ProgressBar progress;
    private LinearLayout error;
    private boolean failed;
    @Override public void onCreate(Bundle state) {
        super.onCreate(state);
        FrameLayout root=new FrameLayout(this);
        root.setBackgroundColor(Color.rgb(9,15,25));
        if(Build.VERSION.SDK_INT>=30) {
            getWindow().setDecorFitsSystemWindows(false);
            root.setOnApplyWindowInsetsListener((view,insets)-> {
                android.graphics.Insets bars=insets.getInsets(WindowInsets.Type.systemBars()|WindowInsets.Type.ime()|WindowInsets.Type.displayCutout());
                view.setPadding(bars.left,bars.top,bars.right,bars.bottom);
                return insets;
            });
        }
        web=new WebView(this);
        web.setBackgroundColor(Color.rgb(9,15,25));
        int toolbarHeight=(int)(48*getResources().getDisplayMetrics().density);
        FrameLayout.LayoutParams webParams=new FrameLayout.LayoutParams(-1,-1);
        webParams.topMargin=toolbarHeight;
        root.addView(web,webParams);
        Button synthetic=new Button(this);
        synthetic.setText("wI · Cloud status");
        synthetic.setAllCaps(false);
        synthetic.setTextSize(14);
        synthetic.setTextColor(Color.rgb(162,245,209));
        synthetic.setContentDescription("Check cloud hosting over HTTPS without credentials");
        GradientDrawable toolbar=new GradientDrawable(GradientDrawable.Orientation.LEFT_RIGHT,new int[]{Color.rgb(24,51,51),Color.rgb(20,34,51)});
        toolbar.setStroke((int)Math.max(1,getResources().getDisplayMetrics().density),Color.rgb(62,91,101));
        synthetic.setBackground(toolbar);
        LinearLayout actions=new LinearLayout(this);
        actions.setOrientation(LinearLayout.HORIZONTAL);
        actions.addView(synthetic,new LinearLayout.LayoutParams(0,-1,1));
        Button live=new Button(this);
        live.setText("Cloud market lab");
        live.setAllCaps(false);
        live.setContentDescription("Open paired synthetic cloud dashboard; real market pending");
        actions.addView(live,new LinearLayout.LayoutParams(0,-1,1));
        root.addView(actions,new FrameLayout.LayoutParams(-1,toolbarHeight,Gravity.TOP));
        synthetic.setOnClickListener(v->showCloud());
        live.setOnClickListener(v->showPairedLab());
        WebSettings s=web.getSettings();
        s.setJavaScriptEnabled(true);
        s.setDomStorageEnabled(true);
        s.setAllowFileAccess(false);
        s.setAllowContentAccess(false);
        s.setAllowFileAccessFromFileURLs(false);
        s.setAllowUniversalAccessFromFileURLs(false);
        s.setMixedContentMode(WebSettings.MIXED_CONTENT_NEVER_ALLOW);
        s.setJavaScriptCanOpenWindowsAutomatically(false);
        s.setSupportMultipleWindows(false);
        s.setSafeBrowsingEnabled(true);
        CookieManager.getInstance().setAcceptThirdPartyCookies(web,false);
        WebView.setWebContentsDebuggingEnabled(false);
        progress=new ProgressBar(this,null,android.R.attr.progressBarStyleHorizontal);
        root.addView(progress,new FrameLayout.LayoutParams(-1,6,Gravity.TOP));
        error=new LinearLayout(this);
        error.setOrientation(LinearLayout.VERTICAL);
        error.setGravity(Gravity.CENTER);
        error.setPadding(32,32,32,32);
        error.setBackgroundColor(Color.rgb(9,15,25));
        TextView message=new TextView(this);
        message.setText("WealthIntel is unavailable. Check your connection and try again.");
        message.setTextColor(Color.WHITE);message.setTextSize(18);
        error.addView(message);
        Button retry=new Button(this);
        retry.setText("Try again");retry.setOnClickListener(v->loadHome());error.addView(retry);
        FrameLayout.LayoutParams errorParams=new FrameLayout.LayoutParams(-1,-1);
        errorParams.topMargin=toolbarHeight;
        root.addView(error,errorParams);
        error.setVisibility(View.GONE);
        setContentView(root);
        web.setWebChromeClient(new WebChromeClient(){
            @Override public void onProgressChanged(WebView view,int value){
                progress.setProgress(value);progress.setVisibility(value==100||failed?View.GONE:View.VISIBLE);
            }
        });
        web.setWebViewClient(new WebViewClient(){
            @Override public boolean shouldOverrideUrlLoading(WebView view,WebResourceRequest request){
                if(!request.isForMainFrame())return false;
                String url=request.getUrl().toString();
                if(NavigationPolicy.internal(url))return false;
                if(request.hasGesture()&&NavigationPolicy.externalHttps(url)){
                    try{startActivity(new Intent(Intent.ACTION_VIEW,Uri.parse(url)));}
                    catch(RuntimeException ex){Toast.makeText(MainActivity.this,"No browser available",Toast.LENGTH_SHORT).show();}
                }
                return true;
            }
            @Override public void onPageStarted(WebView view,String url,android.graphics.Bitmap icon){
                if(!NavigationPolicy.internal(url)){view.stopLoading();showError();}
            }
            @Override public void onReceivedError(WebView view,WebResourceRequest req,WebResourceError err){if(req.isForMainFrame())showError();}
            @Override public void onReceivedHttpError(WebView view,WebResourceRequest req,WebResourceResponse response){if(req.isForMainFrame())showError();}
            @Override public void onReceivedSslError(WebView view,SslErrorHandler handler,android.net.http.SslError err){handler.cancel();showError();}
        });
        loadHome();
    }
    private void showCloud(){
        LinearLayout form=new LinearLayout(this);
        form.setOrientation(LinearLayout.VERTICAL);
        int pad=(int)(20*getResources().getDisplayMetrics().density);
        form.setPadding(pad,pad,pad,pad);
        TextView notice=new TextView(this);
        notice.setText("Check the assigned cloud host. DNS/TCP diagnostics send no credentials. HTTPS readiness is checked separately and certificate verification remains enabled. Simulation only.");
        form.addView(notice);
        EditText endpoint=new EditText(this);
        endpoint.setHint(NavigationPolicy.CLOUD_HEALTH);
        endpoint.setText(NavigationPolicy.CLOUD_HEALTH);
        endpoint.setSingleLine(true);
        endpoint.setInputType(InputType.TYPE_CLASS_TEXT|InputType.TYPE_TEXT_VARIATION_URI);
        form.addView(endpoint);
        new AlertDialog.Builder(this).setTitle("wI · Cloud status")
            .setView(form).setNegativeButton("Cancel",null)
            .setNeutralButton("Private simulation",(dialog,which)->showSynthetic())
            .setPositiveButton("Check HTTPS",(dialog,which)->{
                final String address=endpoint.getText().toString().trim();
                new Thread(()->{
                    String result;
                    try{result=fetchCloudHealth(address);}
                    catch(Exception ex){result=cloudFailure(ex)+"\n\n"+probeAllocatedPort();}
                    final String message=result;
                    runOnUiThread(()->{
                        if(!isFinishing()&&!isDestroyed())new AlertDialog.Builder(this)
                            .setTitle("Cloud hosting — simulation only").setMessage(message).setPositiveButton("Close",null).show();
                    });
                }).start();
            }).show();
    }
    private static String cloudFailure(Exception ex){
        if(ex instanceof IllegalArgumentException)return "Invalid HTTPS health address. Use the assigned Wispbyte hostname and /health.";
        if(ex instanceof java.net.UnknownHostException)return "HTTPS: DNS lookup failed.";
        if(ex instanceof javax.net.ssl.SSLException)return "HTTPS: TLS handshake or certificate verification failed. Do not bypass verification.";
        if(ex instanceof java.net.SocketTimeoutException)return "HTTPS: connection or response timed out.";
        if(ex instanceof java.net.ConnectException)return "HTTPS: connection refused or unreachable.";
        return "HTTPS: no valid synthetic health response.";
    }
    private static String probeAllocatedPort(){
        // No HTTP requests, authentication or broker information on the raw allocation.
        try(java.net.Socket socket=new java.net.Socket()){
            socket.connect(new java.net.InetSocketAddress(NavigationPolicy.CLOUD_HOST,NavigationPolicy.CLOUD_PORT),4000);
            return "Allocated TCP port 15397 reachable. This does not verify HTTP readiness or TLS.";
        }catch(java.net.UnknownHostException ex){return "Allocated port: DNS lookup failed.";}
        catch(java.net.SocketTimeoutException ex){return "Allocated port: connection timed out.";}
        catch(java.io.IOException ex){return "Allocated port: connection unavailable.";}
    }
    private static String fetchCloudHealth(String address)throws Exception{
        if(!NavigationPolicy.cloudHealthEndpoint(address))throw new IllegalArgumentException();
        HttpsURLConnection conn=(HttpsURLConnection)new URL(address).openConnection();
        conn.setInstanceFollowRedirects(false);
        conn.setConnectTimeout(5000);
        conn.setReadTimeout(5000);
        conn.setRequestProperty("Accept","application/json");
        conn.setUseCaches(false);
        try{
            if(conn.getResponseCode()!=200)throw new IllegalStateException();
            ByteArrayOutputStream bytes=new ByteArrayOutputStream();
            try(InputStream in=conn.getInputStream()){
                byte[] buffer=new byte[1024];int n;
                while((n=in.read(buffer))!=-1){if(bytes.size()+n>4096)throw new IllegalStateException();bytes.write(buffer,0,n);}
            }
            JSONObject data=new JSONObject(new String(bytes.toByteArray(),StandardCharsets.UTF_8));
            if(!"SYNTHETIC_ONLY".equals(data.getString("source"))||data.getBoolean("is_live")
                ||!"ready".equals(data.getString("status"))
                ||!"not_configured".equals(data.getString("private_access")))throw new IllegalStateException();
            return "HTTPS response received: synthetic service ready. Private access is not configured. No real market data. This is a single health observation, not an uptime guarantee.";
        }finally{conn.disconnect();}
    }
    private void showPairedLab(){
        EditText input=new EditText(this);
        input.setSingleLine(true);
        input.setHint("64-character rehearsal pairing key");
        input.setInputType(InputType.TYPE_CLASS_TEXT|InputType.TYPE_TEXT_VARIATION_PASSWORD);
        new AlertDialog.Builder(this).setTitle("Cloud market lab — simulated")
            .setMessage("Read-only fictional NSE/BSE values and public research. Real FYERS streaming remains disabled. Enter only your separately generated rehearsal key, never your broker credentials. Key is not saved.")
            .setView(input).setNegativeButton("Cancel",null)
            .setPositiveButton("Connect",(d,w)->{
                String text=input.getText().toString().trim();
                input.setText("");
                if(!text.matches("[0-9a-f]{64}")){
                    Toast.makeText(this,"Invalid rehearsal key",Toast.LENGTH_SHORT).show();return;
                }
                byte[] key=new byte[32];
                for(int i=0;i<32;i++)key[i]=(byte)Integer.parseInt(text.substring(2*i,2*i+2),16);
                TextView output=new TextView(this);
                output.setPadding(24,24,24,24);
                output.setText("Connecting securely…");
                java.util.concurrent.atomic.AtomicBoolean active=new java.util.concurrent.atomic.AtomicBoolean(true);
                AlertDialog dialog=new AlertDialog.Builder(this).setTitle("wI · SIMULATED DATA — NOT LIVE")
                    .setView(output).setPositiveButton("Close",null).create();
                dialog.setOnDismissListener(v->active.set(false));
                dialog.show();
                new Thread(()->{
                    try{
                        for(int i=0;i<6&&active.get();i++){
                            String result;
                            try{result=PairedCloud.fetch(key);}
                            catch(Exception ex){result="Unavailable: verify rehearsal pairing, HTTPS and server status. No live data."; }
                            final String value=result;
                            runOnUiThread(()->{if(active.get()&&!isDestroyed())output.setText(value);});
                            if(i<5&&active.get())Thread.sleep(10000);
                        }
                        runOnUiThread(()->{if(active.get()&&!isDestroyed())output.append("\n\nRefresh window ended. Reopen to check again.");});
                    }catch(InterruptedException ex){Thread.currentThread().interrupt();}
                    finally{java.util.Arrays.fill(key,(byte)0);}
                }).start();
            }).show();
    }
    private void showSynthetic(){
        LinearLayout form=new LinearLayout(this);
        form.setOrientation(LinearLayout.VERTICAL);
        int pad=(int)(20*getResources().getDisplayMetrics().density);
        form.setPadding(pad,pad,pad,pad);
        TextView notice=new TextView(this);
        notice.setText("Simulated values only. Enter your own trusted private HTTPS service, not an Upstox token.");
        form.addView(notice);
        EditText endpoint=new EditText(this);
        endpoint.setHint("https://your-private-host/api/synthetic/latest");
        endpoint.setSingleLine(true);
        endpoint.setInputType(InputType.TYPE_CLASS_TEXT|InputType.TYPE_TEXT_VARIATION_URI);
        form.addView(endpoint);
        EditText password=new EditText(this);
        password.setHint("Synthetic API session password");
        password.setSingleLine(true);
        password.setInputType(InputType.TYPE_CLASS_TEXT|InputType.TYPE_TEXT_VARIATION_PASSWORD);
        form.addView(password);
        new AlertDialog.Builder(this).setTitle("Private synthetic market")
            .setView(form).setNegativeButton("Cancel",null)
            .setPositiveButton("Fetch snapshot",(dialog,which)->{
                final String address=endpoint.getText().toString().trim();
                final String secret=password.getText().toString();
                password.setText("");
                new Thread(()->{
                    String result;
                    try{result=fetchSynthetic(address,secret);}
                    catch(Exception ex){result="Snapshot unavailable. Check the private HTTPS address, session password and service status.";}
                    final String message=result;
                    runOnUiThread(()->{
                        if(!isFinishing()&&!isDestroyed())new AlertDialog.Builder(this)
                            .setTitle("SIMULATED DATA — NOT LIVE").setMessage(message).setPositiveButton("Close",null).show();
                    });
                }).start();
            }).show();
    }
    private static String fetchSynthetic(String address,String password)throws Exception{
        if(!NavigationPolicy.syntheticEndpoint(address)||password.length()<32||password.length()>128)
            throw new IllegalArgumentException();
        HttpsURLConnection conn=(HttpsURLConnection)new URL(address).openConnection();
        conn.setInstanceFollowRedirects(false);
        conn.setConnectTimeout(5000);
        conn.setReadTimeout(5000);
        conn.setRequestProperty("Accept","application/json");
        conn.setRequestProperty("Authorization","Basic "+Base64.encodeToString(("owner:"+password).getBytes(StandardCharsets.UTF_8),Base64.NO_WRAP));
        conn.setUseCaches(false);
        try{
            if(conn.getResponseCode()!=200)throw new IllegalStateException();
            ByteArrayOutputStream bytes=new ByteArrayOutputStream();
            try(InputStream in=conn.getInputStream()){
                byte[] buffer=new byte[1024];int n;
                while((n=in.read(buffer))!=-1){if(bytes.size()+n>16384)throw new IllegalStateException();bytes.write(buffer,0,n);}
            }
            JSONObject data=new JSONObject(new String(bytes.toByteArray(),StandardCharsets.UTF_8));
            if(!"SYNTHETIC_ONLY".equals(data.getString("source"))||data.getBoolean("is_live"))throw new IllegalStateException();
            JSONArray quotes=data.getJSONArray("quotes");
            if(quotes.length()!=2)throw new IllegalStateException();
            StringBuilder out=new StringBuilder("Fixture prices for testing only.\n\n");
            java.util.HashSet<String> seen=new java.util.HashSet<>();
            long stamp=-1;
            for(int i=0;i<quotes.length();i++){
                JSONObject quote=quotes.getJSONObject(i);String key=quote.getString("instrument");
                double price=quote.getDouble("price");
                long current=quote.getLong("simulated_ms");
                if(current<=0||(stamp!=-1&&current!=stamp))throw new IllegalStateException();
                stamp=current;
                if(!("NSE_EQ|SYNTHETIC".equals(key)||"BSE_EQ|SYNTHETIC".equals(key))||!seen.add(key)||!Double.isFinite(price)||price<=0)throw new IllegalStateException();
                out.append(key.substring(0,3)).append(" simulated: ").append(String.format(java.util.Locale.ROOT,"%.2f",price)).append("\n");
            }
            return out.toString();
        }finally{conn.disconnect();}
    }
    private void loadHome(){failed=false;error.setVisibility(View.GONE);progress.setVisibility(View.VISIBLE);web.loadUrl(NavigationPolicy.HOME);}
    private void showError(){failed=true;progress.setVisibility(View.GONE);error.setVisibility(View.VISIBLE);}
    @Override public void onBackPressed(){if(failed){loadHome();return;}if(web.canGoBack())web.goBack();else super.onBackPressed();}
    @Override protected void onDestroy(){if(web!=null){web.stopLoading();web.destroy();}super.onDestroy();}
}
