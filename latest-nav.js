/* Latest published NAVs: on-device, on-demand, no backend or secrets. */
(function(root){
"use strict";
const BASE="https://api.mfapi.in";
const codeOK=c=>typeof c==="string"&&/^\d{1,12}$/.test(c);
const nameKey=s=>typeof s==="string"?s.trim().replace(/\s+/g," ").toLowerCase():"";
const dayIST=ms=>new Intl.DateTimeFormat("en-CA",{timeZone:"Asia/Kolkata",year:"numeric",month:"2-digit",day:"2-digit"}).formatToParts(new Date(ms)).filter(p=>p.type!=="literal").reduce((a,p)=>(a[p.type]=p.value,a),{});
function dateISO(ms){const p=dayIST(ms);return p.year+"-"+p.month+"-"+p.day;}
function parseLatest(raw,selection,now=Date.now()){
 if(!selection||!codeOK(selection.code)||!nameKey(selection.name)||!raw||raw.status!=="SUCCESS"||String(raw.meta?.scheme_code)!==selection.code||nameKey(raw.meta?.scheme_name)!==nameKey(selection.name)||!Array.isArray(raw.data)||raw.data.length!==1)throw Error("Scheme or response mismatch");
 const row=raw.data[0],m=/^(\d{2})-(\d{2})-(\d{4})$/.exec(row?.date||"");
 if(!m||typeof row.nav!=="string"||!/^\d{1,13}(?:\.\d{1,8})?$/.test(row.nav))throw Error("Invalid NAV");
 const date=m[3]+"-"+m[2]+"-"+m[1],day=Date.parse(date+"T00:00:00Z"),today=dateISO(now);
 if(!Number.isFinite(day)||new Date(day).toISOString().slice(0,10)!==date||date>today||Number(row.nav)<=0||Number(row.nav)>1e12)throw Error("Invalid or future NAV");
 const age=(Date.parse(today)-day)/86400000;
 return {code:selection.code,name:raw.meta.scheme_name,nav:row.nav,date,retrieved:new Date(now).toISOString(),age,state:age>7?"stale":"published"};
}
function searchRows(raw){
 if(!Array.isArray(raw))throw Error("Invalid search response");
 const map=new Map();
 for(const r of raw){const code=String(r?.schemeCode),name=r?.schemeName;if(!codeOK(code)||typeof name!=="string"||!nameKey(name)||name.length>200)continue;if(map.has(code)&&nameKey(map.get(code).name)!==nameKey(name))throw Error("Conflicting scheme identities");map.set(code,{code,name});}
 return [...map.values()].slice(0,60);
}
async function request(path,fetcher=fetch){
 if(!/^\/mf\/(?:search\?q=[^&#]+|\d{1,12}\/latest)$/.test(path))throw Error("Invalid provider path");
 const ac=new AbortController(),timer=setTimeout(()=>ac.abort(),12000);
 try{
  const r=await fetcher(BASE+path,{signal:ac.signal,credentials:"omit",cache:"no-store",redirect:"error",referrerPolicy:"no-referrer"});
  if(!r.ok)throw Error(r.status===429?"Provider rate limit — try later":"Provider HTTP "+r.status);
  const reader=r.body?.getReader();if(!reader)throw Error("Response unavailable");
  const chunks=[];let bytes=0;
  try{while(true){const part=await reader.read();if(part.done)break;bytes+=part.value.byteLength;if(bytes>262144){await reader.cancel();throw Error("Response too large");}chunks.push(part.value);}}finally{reader.releaseLock();}
  const all=new Uint8Array(bytes);let offset=0;for(const c of chunks){all.set(c,offset);offset+=c.byteLength;}
  return JSON.parse(new TextDecoder("utf-8",{fatal:true}).decode(all));
 }finally{clearTimeout(timer);}
}
const api={parseLatest,searchRows,request,dateISO};
if(typeof module==="object"&&module.exports)module.exports=api;else root.WealthLatest=api;
})(globalThis);
