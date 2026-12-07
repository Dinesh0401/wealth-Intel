package com.wealthintel.android;
import java.net.URI;
final class NavigationPolicy {
    static final String HOME = "https://dinesh0401.github.io/wealth-Intel/";
    static final String LOCAL_LIVE = "http://127.0.0.1:8765/";
    static final String CLOUD_HOST = "wealthintel.wispbyte.app";
    static final int CLOUD_PORT = 15397;
    static final String CLOUD_HEALTH = "https://"+CLOUD_HOST+"/health";
    private NavigationPolicy() {}
    static boolean internal(String value) {
        try {
            URI uri=URI.create(value);
            String path=uri.getPath();
            return "https".equalsIgnoreCase(uri.getScheme())
                && "dinesh0401.github.io".equalsIgnoreCase(uri.getHost())
                && uri.getRawUserInfo()==null && (uri.getPort()==-1||uri.getPort()==443)
                && path!=null && path.startsWith("/wealth-Intel/")
                && !path.contains("\\") && !path.contains("%")
                && !path.contains("/../") && !path.endsWith("/..")
                && !path.contains("/./") && !path.endsWith("/.");
        } catch(RuntimeException e) {return false;}
    }
    static boolean cloudHealthEndpoint(String value) {
        try {
            URI uri=URI.create(value);
            String host=uri.getHost();
            return "https".equalsIgnoreCase(uri.getScheme()) && host!=null
                && host.toLowerCase(java.util.Locale.ROOT).matches("[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\\.wispbyte\\.app")
                && uri.getRawUserInfo()==null && (uri.getPort()==-1||uri.getPort()==443)
                && uri.getRawQuery()==null && uri.getRawFragment()==null
                && "/health".equals(uri.getRawPath());
        } catch(RuntimeException e) {return false;}
    }
    static boolean syntheticEndpoint(String value) {
        try {
            URI uri=URI.create(value);
            return "https".equalsIgnoreCase(uri.getScheme()) && uri.getHost()!=null
                && uri.getRawUserInfo()==null && (uri.getPort()==-1||uri.getPort()==443)
                && uri.getRawQuery()==null && uri.getRawFragment()==null
                && "/api/synthetic/latest".equals(uri.getRawPath());
        } catch(RuntimeException e) {return false;}
    }
    static boolean externalHttps(String value) {
        try {
            URI uri=URI.create(value);
            return "https".equalsIgnoreCase(uri.getScheme()) && uri.getHost()!=null && uri.getRawUserInfo()==null;
        } catch(RuntimeException e) {return false;}
    }
}
