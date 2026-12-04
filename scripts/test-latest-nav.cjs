"use strict";
const assert=require("node:assert/strict"),{parseLatest,searchRows,request,dateISO}=require("../latest-nav.js");
const s={code:"120716",name:"UTI Nifty 50 Index Fund - Direct Plan - Growth"},now=Date.parse("2026-12-04T13:00:00Z");
const make=(date="03-12-2026",nav="123.45600",code=120716,name=s.name)=>({status:"SUCCESS",meta:{scheme_code:code,scheme_name:name},data:[{date,nav}]});
(async()=>{
 assert.equal(parseLatest(make(),s,now).nav,"123.45600");
 assert.equal(parseLatest(make("01-11-2026"),s,now).state,"stale");
 for(const payload of [make("05-12-2026"),make("31-11-2026"),make("03-12-2026","0"),make("03-12-2026","NaN"),make("03-12-2026","123",123),make("03-12-2026","123",120716,"Wrong fund"),{...make(),status:"FAILURE"},{...make(),data:[]}])assert.throws(()=>parseLatest(payload,s,now));
 assert.equal(dateISO(Date.parse("2026-12-03T19:00:00Z")),"2026-12-04");
 assert.equal(searchRows([{schemeCode:120716,schemeName:s.name},{schemeCode:120716,schemeName:s.name}]).length,1);
 assert.throws(()=>searchRows([{schemeCode:120716,schemeName:s.name},{schemeCode:120716,schemeName:"Wrong"}]));
 const fetched=await request("/mf/120716/latest",async(url,options)=>{assert.equal(url,"https://api.mfapi.in/mf/120716/latest");assert.equal(options.credentials,"omit");assert.equal(options.redirect,"error");return new Response(JSON.stringify(make()));});
 assert.equal(parseLatest(fetched,s,now).date,"2026-12-03");
 await assert.rejects(request("/mf/120716/latest",async()=>new Response("",{status:429})),/rate limit/);
 await assert.rejects(request("/mf/120716/latest",async()=>new Response("x".repeat(262145))),/too large/);
 await assert.rejects(request("/mf/../evil"),/Invalid provider path/);
 console.log("LATEST_NAV_CONTRACT PASS");
 if(process.argv.includes("--live")){
  const observed=parseLatest(await request("/mf/120716/latest"),s);
  console.log("LIVE_NAV_HTTP_VALIDATED "+JSON.stringify({scheme:observed.code,date:observed.date,retrieved:observed.retrieved,state:observed.state}));
 }
})().catch(e=>{console.error(e.message);process.exitCode=1;});
