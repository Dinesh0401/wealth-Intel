"use strict";
const test=require("node:test"),assert=require("node:assert/strict");
const {extractFacts,evidenceSummary,paperEval}=require("../research-core.js");
const {assessCompany,buildReport,normalizeNews,queryCompany}=require("../scripts/daily-research.cjs");
const n=(nodeName,attrs={},txt="",kids=[])=>({nodeName,localName:nodeName.split(":").at(-1),textContent:txt,getAttribute:k=>attrs[k]??null,getAttributeNS:()=>null,getElementsByTagName:()=>kids});
function fixture(){const c=n("xbrli:context",{id:"c"},"",[n("identifier",{},"ACME"),n("startDate",{},"2025-04-01"),n("endDate",{},"2026-03-31"),n("explicitMember",{dimension:"scope"},"Consolidated")]),u=n("xbrli:unit",{id:"u"},"",[n("measure",{},"iso4217:INR")]),f=n("indas:Revenue",{contextRef:"c",unitRef:"u",decimals:"0"},"100000");return {getElementsByTagName:k=>k==="*"?[c,u,f,n("indas:Revenue",{contextRef:"c",unitRef:"u"},"abc")]:[]};}
test("XBRL provenance and selection",()=>{const f=extractFacts(fixture());assert.equal(f.length,1);assert.equal(f[0].value,100000);assert.equal(f[0].unit,"iso4217:INR");assert.equal(f[0].dimensions[0].value,"Consolidated");assert.equal(evidenceSummary(f,[0,0]).facts.length,1);assert.equal(evidenceSummary(f,[0]).status,"EXTRACTED_NOT_VERIFIED");assert.throws(()=>evidenceSummary(f,[9]));});
test("empty and malformed filing fail closed",()=>{assert.throws(()=>extractFacts({getElementsByTagName:()=>[]}));assert.throws(()=>extractFacts({getElementsByTagName:k=>k==="parsererror"?[{}]:[]}));});
const spec={initial:10000,cost:.001,strategy:"fixed",locked:"2026-11-01T00:00:00Z"},rows=[{date:"2026-11-01",nav:1000},{date:"2026-11-02",nav:100},{date:"2026-11-03",nav:110},{date:"2026-12-04",nav:200}];
test("paper dates and round-trip costs",()=>{const p=paperEval(spec,rows,"2026-12-03T00:00:00Z");assert.equal(p.start,"2026-11-02");assert.equal(p.end,"2026-11-03");assert.ok(Math.abs(p.value-10000*.999*1.1*.999)<1e-8);assert.equal(paperEval({...spec,strategy:"cash"},rows,"2026-12-03T00:00:00Z").value,10000);});
test("paper experiment abstains without observations",()=>{assert.equal(paperEval(spec,rows.slice(0,2),"2026-12-03T00:00:00Z").status,"WAITING");assert.throws(()=>paperEval(spec,[...rows,rows[1]],"2026-12-03T00:00:00Z"));assert.throws(()=>paperEval({...spec,cost:1},rows,"2026-12-03T00:00:00Z"));});
test("daily pipeline distinguishes empty, unavailable and unverified data",()=>{const a=assessCompany("Example",[{title:"A",url:"https://example.com/a",labels:["Potential risk","Potential business development"]}],[]),b=assessCompany("Other",[],["HTTP 429"]),c=assessCompany("Empty",[],[]);assert.equal(a.status,"UNVERIFIED_LEADS");assert.equal(a.agents.risk.riskLinks.length,1);assert.equal(a.agents.evidence.decision,"ABSTAIN");assert.equal(b.status,"SOURCE_UNAVAILABLE");assert.equal(c.status,"NO_MATCHING_HEADLINES");assert.equal(buildReport([a,b,c],"2026-12-03T10:00:00Z").dataStatus,"PARTIAL_OR_UNAVAILABLE");});
test("news normalization rejects future, duplicates, unsafe URLs and malformed dates",()=>{const r={title:"Expansion contract",url:"https://example.com/a",seendate:"20261203T090000Z"};const data=normalizeNews({articles:[r,{...r,url:r.url+"#a"},{...r,url:"https://example.com/b",seendate:"20261204T090000Z"},{...r,url:"javascript:alert(1)"},{...r,url:"https://example.com/c",seendate:"20261131T090000Z"},{...r,url:"https://a:b@example.com/"}]},Date.parse("2026-12-03T10:00:00Z"));assert.equal(data.length,1);assert.ok(data[0].labels.includes("Potential business development"));});
test("provider HTTP failure is explicit",async()=>{await assert.rejects(queryCompany("Example",Date.now(),async()=>({ok:false,status:429})),e=>e.rateLimited===true);});

test("paper registration excludes same Indian market day across UTC midnight",()=>{const s={...spec,cost:0,locked:"2026-11-01T20:00:00Z"},data=[{date:"2026-11-02",nav:1},{date:"2026-11-03",nav:100},{date:"2026-11-04",nav:110},{date:"2026-11-31",nav:999}];const p=paperEval(s,data,"2026-11-03T20:00:00Z");assert.equal(p.start,"2026-11-03");assert.equal(p.end,"2026-11-04");assert.ok(Math.abs(p.netReturn-.1)<1e-10);assert.equal(paperEval(s,data,"2026-11-03T10:00:00Z").status,"WAITING");});

test("provider cooldown survives a scheduled restart, preserves dated leads separately and rotates after expiry",async()=>{
 const {collect,parseRetryAfter}=require("../scripts/daily-research.cjs");
 const now=Date.parse("2026-12-06T10:00:00Z"),calls=[];
 const old={schemaVersion:1,generated:"2026-12-05T10:00:00Z",companies:[{company:"Reliance Industries",articles:[{title:"Prior lead",url:"https://example.com/a",seen:"2026-12-05T09:00:00Z",labels:["Needs review"]}]}]};
 const first=await collect({now,previous:old,query:async name=>{calls.push(name);throw Object.assign(Error("429"),{rateLimited:true,retryAfter:parseRetryAfter("7200",now)});},issuer:async()=>({articles:[],errors:[]}),sleep:async()=>{}});
 assert.equal(calls.length,1);assert.equal(first.providerHealth.status,"COOLDOWN");assert.equal(first.providerHealth.retryAfter,"2026-12-06T12:00:00.000Z");
 assert.equal(first.companies[0].status,"SOURCE_UNAVAILABLE");assert.equal(first.companies[0].articles.length,0);assert.equal(first.companies[0].previousLeads[0].seen,"2026-12-05T09:00:00Z");
 const during=await collect({now:now+3600000,previous:first,query:async()=>{throw Error("should not query")},issuer:async()=>({articles:[],errors:[]}),sleep:async()=>{}});
 assert.equal(during.providerHealth.attempts,0);assert.equal(during.companies[0].previousLeads.length,1);
 const after=await collect({now:now+3*3600000,previous:during,query:async name=>{calls.push(name);return []},issuer:async()=>({articles:[],errors:[]}),sleep:async()=>{}});
 assert.equal(calls[1],"Tata Consultancy Services");assert.equal(after.providerHealth.attempts,5);assert.equal(after.providerHealth.retryAfter,null);
});
test("Retry-After capped and missing header yields bounded cooldown",()=>{
 const {parseRetryAfter}=require("../scripts/daily-research.cjs");const now=Date.parse("2026-12-06T10:00:00Z");
 assert.equal(Date.parse(parseRetryAfter(null,now))-now,6*3600000);
 assert.equal(Date.parse(parseRetryAfter("999999999",now))-now,7*86400000);
});
