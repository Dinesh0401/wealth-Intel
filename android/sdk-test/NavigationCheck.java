package com.wealthintel.android;
public final class NavigationCheck {
    public static void main(String[] args) {
        for (String url : new String[]{NavigationPolicy.HOME,NavigationPolicy.HOME+"index.html#plan",NavigationPolicy.HOME+"?release=atlas-9"})
            if (!NavigationPolicy.internal(url)) throw new AssertionError(url);
        for (String url : new String[]{"http://dinesh0401.github.io/wealth-Intel/","https://dinesh0401.github.io.evil.example/wealth-Intel/","https://user@dinesh0401.github.io/wealth-Intel/","https://dinesh0401.github.io:444/wealth-Intel/","https://dinesh0401.github.io/other/","https://dinesh0401.github.io/wealth-Intel/../other/","https://dinesh0401.github.io/wealth-Intel/%2e%2e/other/","https://dinesh0401.github.io/wealth-Intel/%252e%252e/other/","file:///data/local/tmp/file","javascript:alert(1)","intent://evil",null})
            if (NavigationPolicy.internal(url)) throw new AssertionError(url);
        if (!NavigationPolicy.externalHttps("https://example.org") || NavigationPolicy.externalHttps("https://user@example.org") || NavigationPolicy.externalHttps("intent://evil")) throw new AssertionError("External URL");
        System.out.println("NAVIGATION_POLICY PASS");
    }
}
