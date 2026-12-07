"use strict";
const test=require("node:test"),assert=require("node:assert/strict");
const {validateNAV,summarize,selectEvidence}=require("../scripts/nav-agent.cjs");
const {officialNews,feeds}=require("../scripts/official-news.cjs");
const now=Date.parse("2026-12-04T10:00:00Z");
function fixture(){const data=Array.from({length:400},(_,i)=>{const d=new Date(Date.UTC(2025,10,1+i));return {date:d.toISOString().slice(0,10).split("-").reverse().join("-"),nav:String(100+i/10)};});return {meta:{scheme_code:123,scheme_name:"Synthetic"},data};}
test("NAV scheme identity and conflict protection",()=>{const f=fixture();assert.throws(()=>validateNAV(f,124,now));f.data.push({...f.data[0],nav:"999"});assert.throws(()=>validateNAV(f,123,now));});
test("NAV rejects impossible and future dates",()=>{const f=fixture();f.data.push({date:"31-02-2026",nav:"999"},{date:"05-12-2026",nav:"999"});const s=validateNAV(f,123,now);assert.ok(s.rows.every(r=>r.date<="2026-12-04"&&r.date!=="2026-03-03"||r.nav!==999));assert.ok(s.rows.every(r=>r.nav!==999));});
test("NAV metrics and stale data guard",()=>{const s=validateNAV(fixture(),123,now),m=summarize(s,now);assert.ok(m.return365>0);assert.equal(m.drawdown365,0);assert.throws(()=>summarize(s,now+20*86400000));});
test("model review rejects hallucinated identifiers",async()=>{const m=[{id:"123"}];assert.equal((await selectEvidence(m,async()=>({selected:["999"]}))).status,"MODEL_REVIEW_FAILED");assert.equal((await selectEvidence(m,async()=>({selected:["123"]}))).status,"MODEL_REVIEW_COMPLETED");assert.equal((await selectEvidence([],async()=>{throw Error("not called")})).status,"NO_USABLE_NAV");});
test("issuer feed preserves source and rejects foreign or future metadata",async()=>{const item={title:"Issuer announcement",url:"https://www.infosys.com/newsroom/a.html",published:"2026-12-03T12:00:00Z",feed:feeds[0]};const out=await officialNews("Infosys",now,async()=>({stdout:JSON.stringify({items:[item,item,{...item,url:"https://evil.example/a"},{...item,url:"https://www.infosys.com/future",published:"2026-12-05T00:00:00Z"}],errors:[]})}));assert.equal(out.articles.length,1);assert.equal(out.articles[0].source,"Infosys official RSS");assert.equal(await officialNews("Other",now),null);});

test("sparse NAV history cannot publish annual drawdown",()=>{
 const s=validateNAV(fixture(),123,now);
 const gapped={...s,rows:s.rows.filter((_,i)=>i<100||i>130)};
 assert.ok(summarize(gapped,now).return365>0);
 assert.equal(summarize(gapped,now).drawdown365,null);
});

test("free NAV planner abstains on incomplete history and selects only usable evidence",async()=>{const {chooseDeterministic}=require("../scripts/nav-agent.cjs");assert.deepEqual(await chooseDeterministic([{id:"1",nav:100,return365:null,drawdown365:0}]),{selected:[],abstained:true});assert.deepEqual(await chooseDeterministic([{id:"1",nav:100,return365:.1,drawdown365:-.2}]),{selected:["1"]});});
