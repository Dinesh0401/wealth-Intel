"use strict";
const fs=require("node:fs/promises"),path=require("node:path");
const watch=[{code:"120716",name:"UTI Nifty 50 Index Fund - Direct Plan - Growth"}];
function validateNAV(payload,code,now){
 if(String(payload?.meta?.scheme_code)!==String(code)||typeof payload.meta.scheme_name!=="string"||!Array.isArray(payload.data))throw Error("Scheme mismatch");
 const seen=new Map();
 for(const row of payload.data){
  const m=/^(\d{2})-(\d{2})-(\d{4})$/.exec(row.date||"");if(!m)continue;
  const date=m[3]+"-"+m[2]+"-"+m[1],t=Date.parse(date),nav=Number(row.nav);
  if(!Number.isFinite(t)||new Date(t).toISOString().slice(0,10)!==date||t>now||!Number.isFinite(nav)||nav<=0)continue;
  if(seen.has(date)&&seen.get(date)!==nav)throw Error("Conflicting NAV");
  seen.set(date,nav);
 }
 const rows=[...seen].sort((a,b)=>a[0].localeCompare(b[0])).map(([date,nav])=>({date,nav}));
 if(rows.length<100)throw Error("Insufficient history");
 return {code:String(code),name:payload.meta.scheme_name,rows};
}
function summarize(series,now){
 const rows=series.rows,last=rows.at(-1);if(now-Date.parse(last.date)>10*86400000)throw Error("Stale NAV");
 const out={id:series.code,name:series.name,date:last.date,nav:last.nav,observations:rows.length};
 for(const days of [30,365]){const t=Date.parse(last.date)-days*86400000,prior=rows.filter(r=>Date.parse(r.date)<=t).at(-1);out["return"+days]=prior&&t-Date.parse(prior.date)<=10*86400000?last.nav/prior.nav-1:null;}
 const cutoff=Date.parse(last.date)-365*86400000;
 const anchor=rows.findLastIndex(r=>Date.parse(r.date)<=cutoff);
 const window=anchor<0?[]:rows.slice(anchor);
 const continuous=window.length>=100&&cutoff-Date.parse(window[0].date)<=10*86400000&&window.every((r,i)=>i===0||Date.parse(r.date)-Date.parse(window[i-1].date)<=10*86400000);
 let peak=0,dd=0;for(const r of window){peak=Math.max(peak,r.nav);dd=Math.min(dd,r.nav/peak-1);}
 out.drawdown365=out.return365===null||!continuous?null:dd;return out;
}
async function loadScheme(code,now,fetcher=fetch){const res=await fetcher("https://api.mfapi.in/mf/"+code,{signal:AbortSignal.timeout(20000)});if(!res.ok)throw Error("NAV HTTP "+res.status);return summarize(validateNAV(await res.json(),code,now),now);}
async function selectEvidence(metrics,chooser){
 if(!metrics.length)return {status:"NO_USABLE_NAV",selected:[],trace:[]};
 try{const raw=await chooser(metrics);if(raw?.abstained===true&&Array.isArray(raw.selected)&&raw.selected.length===0)return {status:"MODEL_ABSTAINED",selected:[],trace:[{action:"review_nav_evidence",status:"ABSTAIN"}]};if(!Array.isArray(raw?.selected)||!raw.selected.length||raw.selected.length>metrics.length||raw.selected.some(x=>!metrics.some(m=>m.id===x)))throw Error("Invalid evidence IDs");
 return {status:"MODEL_REVIEW_COMPLETED",selected:[...new Set(raw.selected)],trace:[{action:"review_nav_evidence",status:"OK"}]};}
 catch(e){return {status:"MODEL_REVIEW_FAILED",selected:[],trace:[{action:"review_nav_evidence",status:"FAILED",reason:["MODEL_HTTP","MODEL_NETWORK","MODEL_JSON","MODEL_INVALID_CHOICE"].includes(e.message)?e.message:"INVALID_REVIEW"}]};}
}
async function choose(metrics,fetcher=fetch){
 if(metrics.length!==1)throw Error("Expected one verified watchlist scheme");
 let reason="MODEL_INVALID_CHOICE";
 for(let attempt=0;attempt<2;attempt++){
  try{
   const r=await fetcher("http://127.0.0.1:11434/api/chat",{method:"POST",headers:{"Content-Type":"application/json"},signal:AbortSignal.timeout(90000),body:JSON.stringify({model:"qwen2.5:1.5b",stream:false,format:"json",options:{temperature:0,num_predict:80},messages:[{role:"system",content:'Review historical NAV risk. Return exactly {"action":"review"} for available evidence or {"action":"abstain"} when it cannot be assessed. Never recommend an investment.'},{role:"user",content:JSON.stringify({metric:metrics[0],retry:attempt})}]})});
   if(!r.ok){reason="MODEL_HTTP";continue;}
   let raw;try{raw=JSON.parse((await r.json()).message.content)}catch{reason="MODEL_JSON";continue;}
   if(raw.action==="review")return {selected:[metrics[0].id]};
   if(raw.action==="abstain")return {selected:[],abstained:true};
   reason="MODEL_INVALID_CHOICE";
  }catch{reason="MODEL_NETWORK";}
 }
 throw Error(reason);
}
async function chooseDeterministic(metrics){
 const usable=metrics.filter(m=>Number.isFinite(m.nav)&&m.nav>0&&Number.isFinite(m.return365)&&Number.isFinite(m.drawdown365));
 return usable.length?{selected:usable.map(m=>m.id)}:{selected:[],abstained:true};
}
async function run(){const deterministic=process.argv.includes("--deterministic");const generated=new Date().toISOString(),now=Date.parse(generated),metrics=[],errors=[];for(const w of watch){try{const m=await loadScheme(w.code,now);if(m.name.trim().toLowerCase()!==w.name.toLowerCase())throw Error("Unexpected scheme identity");metrics.push(m);}catch{errors.push({code:w.code,status:"NAV_UNAVAILABLE"});}}
 const review=await selectEvidence(metrics,deterministic?chooseDeterministic:choose);
 if(deterministic&&review.status.startsWith("MODEL_"))review.status=review.status.replace("MODEL_","DETERMINISTIC_");
 const report={schemaVersion:1,generated,source:"MFapi.in historical NAV (not intraday prices)",model:deterministic?"deterministic-rules":"qwen2.5:1.5b",metrics,errors,...review,decision:"ABSTAIN — historical NAV does not predict returns"};
 const dir=path.join(__dirname,"..","data");await fs.mkdir(dir,{recursive:true});await fs.writeFile(path.join(dir,"nav-agent-latest.json.tmp"),JSON.stringify(report,null,2)+"\n");await fs.rename(path.join(dir,"nav-agent-latest.json.tmp"),path.join(dir,"nav-agent-latest.json"));console.log(report.status);}
module.exports={validateNAV,summarize,loadScheme,selectEvidence,choose,chooseDeterministic};if(require.main===module)run().catch(()=>{console.error("NAV research failed");process.exitCode=1;});
