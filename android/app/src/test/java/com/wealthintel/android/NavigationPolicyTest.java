package com.wealthintel.android;
import org.junit.Test;
import static org.junit.Assert.*;
public final class NavigationPolicyTest {
    @Test public void ownPages(){
        assertTrue(NavigationPolicy.internal(NavigationPolicy.HOME));
        assertTrue(NavigationPolicy.internal(NavigationPolicy.HOME+"index.html#plan"));
        assertTrue(NavigationPolicy.internal(NavigationPolicy.HOME+"?release=atlas-9"));
    }
    @Test public void rejectsOtherOriginsAndTraversal(){
        for(String bad:new String[]{
            "http://dinesh0401.github.io/wealth-Intel/",
            "https://dinesh0401.github.io.evil.example/wealth-Intel/",
            "https://dinesh0401.github.io@evil.example/wealth-Intel/",
            "https://user@dinesh0401.github.io/wealth-Intel/",
            "https://dinesh0401.github.io:444/wealth-Intel/",
            "https://dinesh0401.github.io/other/",
            "https://dinesh0401.github.io/wealth-Intel/../other/",
            "https://dinesh0401.github.io/wealth-Intel/%2e%2e/other/",
            "https://dinesh0401.github.io/wealth-Intel/%252e%252e/other/",
            "file:///data/local/tmp/file","javascript:alert(1)","intent://evil","null"
        })assertFalse(bad,NavigationPolicy.internal(bad));
    }
    @Test public void externalBrowserHttpsOnly(){
        assertTrue(NavigationPolicy.externalHttps("https://example.org/docs"));
        assertFalse(NavigationPolicy.externalHttps("https://user@example.org"));
        assertFalse(NavigationPolicy.externalHttps("intent://example.org"));
    }
}
