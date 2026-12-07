package com.wealthintel.android;
import java.net.URL;
import javax.net.ssl.HttpsURLConnection;
import javax.crypto.Mac;
import javax.crypto.spec.SecretKeySpec;
import java.nio.charset.StandardCharsets;
import java.security.MessageDigest;
import java.security.SecureRandom;
import java.io.InputStream;
import java.io.ByteArrayOutputStream;
import android.util.Base64;
import org.json.JSONObject;
import org.json.JSONArray;

final class PairedCloud {
    private static final String BASE="https://"+NavigationPolicy.CLOUD_HOST;
    private static final String PATH="/api/rehearsal/dashboard";
    private static String hex(byte[] raw){
        StringBuilder b=new StringBuilder();
        for(byte x:raw)b.append(String.format(java.util.Locale.ROOT,"%02x",x&255));
        return b.toString();
    }
    private static byte[] sign(byte[] key,byte[] raw)throws Exception{
        Mac mac=Mac.getInstance("HmacSHA256");
        mac.init(new SecretKeySpec(key,"HmacSHA256"));
        return mac.doFinal(raw);
    }
    private static JSONObject get(String path,String[] headers)throws Exception{
        HttpsURLConnection conn=(HttpsURLConnection)new URL(BASE+path).openConnection();
        conn.setInstanceFollowRedirects(false);
        conn.setConnectTimeout(5000);
        conn.setReadTimeout(5000);
        conn.setUseCaches(false);
        conn.setRequestProperty("Accept","application/json");
        if(headers!=null)for(int i=0;i<headers.length;i+=2)conn.setRequestProperty(headers[i],headers[i+1]);
        try{
            if(conn.getResponseCode()!=200)throw new IllegalStateException();
            ByteArrayOutputStream out=new ByteArrayOutputStream();
            try(InputStream in=conn.getInputStream()){
                byte[] buf=new byte[1024];int n;
                while((n=in.read(buf))!=-1){if(out.size()+n>16384)throw new IllegalStateException();out.write(buf,0,n);}
            }
            return new JSONObject(new String(out.toByteArray(),StandardCharsets.UTF_8));
        }finally{conn.disconnect();}
    }
    static String fetch(byte[] key)throws Exception{
        JSONObject challenge=get("/api/rehearsal/challenge",null);
        String epoch=challenge.getString("epoch");
        if(!epoch.matches("[0-9a-f]{32}")||!"SYNTHETIC_ONLY".equals(challenge.getString("scope")))throw new IllegalStateException();
        byte[] random=new byte[16];new SecureRandom().nextBytes(random);
        String nonce=hex(random),stamp=Long.toString(System.currentTimeMillis()/1000);
        String request="wi-v1\nGET\n"+PATH+"\n"+epoch+"\n"+stamp+"\n"+nonce;
        JSONObject envelope=get(PATH,new String[]{"X-WI-Epoch",epoch,"X-WI-Time",stamp,"X-WI-Nonce",nonce,"X-WI-Signature",hex(sign(key,request.getBytes(StandardCharsets.UTF_8)))});
        byte[] raw=Base64.decode(envelope.getString("payload"),Base64.DEFAULT);
        if(raw.length>8192)throw new IllegalStateException();
        ByteArrayOutputStream signed=new ByteArrayOutputStream();
        signed.write(("wi-v1-response\n"+epoch+"\n"+nonce+"\n").getBytes(StandardCharsets.UTF_8));
        signed.write(raw);
        if(!MessageDigest.isEqual(hex(sign(key,signed.toByteArray())).getBytes(StandardCharsets.US_ASCII),envelope.getString("signature").getBytes(StandardCharsets.US_ASCII)))throw new IllegalStateException();
        JSONObject data=new JSONObject(new String(raw,StandardCharsets.UTF_8));
        if(!"SYNTHETIC_ONLY".equals(data.getString("source"))||data.getBoolean("is_live"))throw new IllegalStateException();
        JSONArray quotes=data.getJSONArray("quotes");
        if(quotes.length()!=2)throw new IllegalStateException();
        java.util.HashSet<String> seen=new java.util.HashSet<>();
        StringBuilder out=new StringBuilder("Fictional prices — not NSE/BSE live quotes\n\n");
        long stampSeen=-1;
        for(int i=0;i<2;i++){
            JSONObject q=quotes.getJSONObject(i);String name=q.getString("instrument");double price=q.getDouble("price");long t=q.getLong("simulated_ms");
            if(!("NSE_EQ|SYNTHETIC".equals(name)||"BSE_EQ|SYNTHETIC".equals(name))||!seen.add(name)||!Double.isFinite(price)||price<=0||t<=0||(stampSeen!=-1&&stampSeen!=t))throw new IllegalStateException();
            stampSeen=t;
            out.append(name.substring(0,3)).append(" simulated: ").append(String.format(java.util.Locale.ROOT,"%.2f",price)).append("\n");
        }
        JSONObject research=data.getJSONObject("research"),benchmark=data.getJSONObject("benchmark");
        if(benchmark.getBoolean("real_world_validated")||!"ABSTAIN".equals(research.getString("decision")))throw new IllegalStateException();
        out.append("\nPublic research: ").append(research.getString("status")).append("\nReport: ").append(research.optString("generated","unavailable")).append("\nDecision: ABSTAIN");
        JSONObject gate=data.optJSONObject("decision_gate");
        if(gate!=null){
            if(!"ABSTAIN".equals(gate.getString("decision"))||!"BLOCKED".equals(gate.getString("review"))||gate.getBoolean("execution_allowed")||gate.getBoolean("model_approval"))throw new IllegalStateException();
            out.append("\nIndependent decision gate: BLOCKED").append("\nReport: ").append(gate.getString("report_status")).append("\nReal investment approval: not enabled.");
        }
        out.append("\n\nSynthetic ML benchmark runs: ").append(benchmark.getInt("runs")).append("\nActual-data ML: not validated.");
        return out.toString();
    }
}
