"""Read published RSS metadata only. Never fetch arbitrary links."""
import email.utils
import json
import urllib.request
import xml.etree.ElementTree as ET
from urllib.parse import urljoin, urlsplit

FEEDS = ["https://www.infosys.com/investors.xml?soc=rssinv",
         "https://www.infosys.com/media.xml?soc=rssmed"]

class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self,*args,**kwargs):
        return None

def parse_feed(raw,source):
    if len(raw)>2000000 or b"<!DOCTYPE" in raw.upper() or b"<!ENTITY" in raw.upper():
        raise ValueError("Unsafe XML")
    root=ET.fromstring(raw)
    if root.tag!="rss":
        raise ValueError("Unsupported feed")
    rows=[]
    for item in root.findall("./channel/item")[:100]:
        title=(item.findtext("title") or "").strip()
        link=urljoin(source,(item.findtext("link") or "").strip())
        u=urlsplit(link)
        if not title or u.scheme!="https" or u.hostname!="www.infosys.com" or u.username or u.password:
            continue
        try:
            dt=email.utils.parsedate_to_datetime(item.findtext("pubDate") or "")
            if dt.tzinfo is None:continue
            published=dt.isoformat()
        except (ValueError,TypeError,OverflowError):
            continue
        rows.append({"title":title[:300],"url":link,"published":published,"feed":source})
    return rows

def main():
    items=[];errors=[]
    opener=urllib.request.build_opener(NoRedirect())
    for url in FEEDS:
        try:
            req=urllib.request.Request(url,headers={"Accept":"application/rss+xml, application/xml, text/xml","User-Agent":"WealthIntel public RSS reader"})
            with opener.open(req,timeout=15) as res:
                items.extend(parse_feed(res.read(2000001),url))
        except Exception:
            errors.append("Feed request or parse failed")
    print(json.dumps({"items":items,"errors":errors}))
if __name__=="__main__":main()
