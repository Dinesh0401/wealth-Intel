"use strict";
const VERSION="wealthintel-shell-v10";
const ROOT=new URL("./",self.registration.scope);
const SHELL=["./index.html","./research-core.js","./manifest.webmanifest","./app-icon.svg","./app-shell.js"];
function isShell(url){return url.origin===ROOT.origin&&SHELL.some(p=>new URL(p,ROOT).pathname===url.pathname)&&!url.search;}
self.addEventListener("install",event=>{event.waitUntil(caches.open(VERSION).then(c=>c.addAll(SHELL.map(p=>new Request(new URL(p,ROOT),{cache:"reload"})))));});
self.addEventListener("activate",event=>{event.waitUntil(caches.keys().then(keys=>Promise.all(keys.filter(k=>k.startsWith("wealthintel-shell-")&&k!==VERSION).map(k=>caches.delete(k)))).then(()=>self.clients.claim()));});
self.addEventListener("message",event=>{if(event.data==="ACTIVATE_UPDATE")self.skipWaiting();});
self.addEventListener("fetch",event=>{
 const request=event.request,url=new URL(request.url);
 if(request.method!=="GET"||url.origin!==ROOT.origin)return;
 const home=request.mode==="navigate"&&(url.pathname===ROOT.pathname||url.pathname===new URL("index.html",ROOT).pathname);
 if(!home&&!isShell(url))return;
 event.respondWith((async()=>{
  try{const fresh=await fetch(request,{cache:"reload"});if(fresh.ok)return fresh;if(!home)return fresh;throw Error("Unavailable");}
  catch(error){const c=await caches.open(VERSION),cached=await c.match(home?new URL("index.html",ROOT).href:request);return cached||new Response("Offline — open WealthIntel once online.",{status:503,headers:{"Content-Type":"text/plain"}});}
 })());
});
