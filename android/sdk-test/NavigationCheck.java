package com.wealthintel.android;
public final class NavigationCheck {
    public static void main(String[] args) {
        for (String url : new String[]{NavigationPolicy.HOME,NavigationPolicy.HOME+"index.html#plan",NavigationPolicy.HOME+"?release=atlas-9"})
            if (!NavigationPolicy.internal(url)) throw new AssertionError(url);
        for (String url : new String[]{"http://dinesh0401.github.io/wealth-Intel/","https://dinesh0401.github.io.evil.example/wealth-Intel/","https://user@dinesh0401.github.io/wealth-Intel/","https://dinesh0401.github.io:444/wealth-Intel/","https://dinesh0401.github.io/other/","https://dinesh0401.github.io/wealth-Intel/../other/","https://dinesh0401.github.io/wealth-Intel/%2e%2e/other/","https://dinesh0401.github.io/wealth-Intel/%252e%252e/other/","file:///data/local/tmp/file","javascript:alert(1)","intent://evil",null})
            if (NavigationPolicy.internal(url)) throw new AssertionError(url);
        if (!NavigationPolicy.externalHttps("https://example.org") || NavigationPolicy.externalHttps("https://user@example.org") || NavigationPolicy.externalHttps("intent://evil")) throw new AssertionError("External URL");
        if (!NavigationPolicy.syntheticEndpoint("https://owner.example/api/synthetic/latest") || !NavigationPolicy.syntheticEndpoint("https://owner.example:443/api/synthetic/latest")) throw new AssertionError("Valid private endpoint");
        for (String url : new String[]{"http://owner.example/api/synthetic/latest","https://user@owner.example/api/synthetic/latest","https://owner.example:444/api/synthetic/latest","https://owner.example/api/synthetic/latest?token=x","https://owner.example/api/synthetic/latest#x","https://owner.example/api/synthetic/%6catest","https://owner.example/api/live",null})
            if (NavigationPolicy.syntheticEndpoint(url)) throw new AssertionError("Invalid private endpoint: "+url);
        if (!"http://127.0.0.1:8765/".equals(NavigationPolicy.LOCAL_LIVE) || NavigationPolicy.internal(NavigationPolicy.LOCAL_LIVE) || NavigationPolicy.externalHttps(NavigationPolicy.LOCAL_LIVE) || NavigationPolicy.syntheticEndpoint(NavigationPolicy.LOCAL_LIVE)) throw new AssertionError("Local launcher must remain separate from WebView and synthetic API");
        if (!NavigationPolicy.cloudHealthEndpoint("https://wealthintel-ai.wispbyte.app/health")) throw new AssertionError("Valid cloud health");
        for (String url : new String[]{"http://wealthintel-ai.wispbyte.app/health","https://wealthintel-ai.wispbyte.app.evil.example/health","https://user@wealthintel-ai.wispbyte.app/health","https://wealthintel-ai.wispbyte.app:15397/health","https://wealthintel-ai.wispbyte.app/health?token=x","https://wealthintel-ai.wispbyte.app/health#x","https://wealthintel-ai.wispbyte.app/api/synthetic/latest","https://a.b.wispbyte.app/health",null})
            if (NavigationPolicy.cloudHealthEndpoint(url)) throw new AssertionError("Invalid cloud health: "+url);
        if (!NavigationPolicy.cloudHealthEndpoint(NavigationPolicy.CLOUD_HEALTH)
            || !"wealthintel.wispbyte.app".equals(NavigationPolicy.CLOUD_HOST)
            || NavigationPolicy.CLOUD_PORT!=15397) throw new AssertionError("Owner cloud allocation");
        System.out.println("NAVIGATION_POLICY PASS");
    }
}
 