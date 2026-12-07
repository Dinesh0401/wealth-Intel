"use strict";
const {test}=require("node:test"),assert=require("node:assert/strict");
const {orchestrate,makeTools,verifyAction,permitted,choose}=require("../scripts/agent-orchestrator.cjs");
const now=Date.parse("2026-12-04T08:00:00Z"),metric={id:"120716",name:"UTI Nifty 50 Index Fund - Direct Plan - Growth",date:"2026-12-03",nav:180,observations:300,return30:.02,return365:.08,drawdown365:-.15};
const chooser=actions=>async()=>actions.shift();
const a=(action,ids=[])=>({action,ids});
test("model chooses dependent tools and cites actual risk evidence",async()=>{const r=await orchestrate({choose:chooser([a("get_nav"),a("review_drawdown"),a("finish",["nav","drawdown"])]),tools:makeTools({now,load:async()=>metric})});assert.equal(r.status,"PARTIAL_RESEARCH");assert.equal(r.evidence[1].values.drawdown365,-.15);assert.equal(r.trace.length,3);assert.equal(r.decision,"ABSTAIN");});
test("unsupported tools, repeated calls and invented citations rejected",()=>{assert.throws(()=>verifyAction(a("place_order"),[],[],5));assert.throws(()=>verifyAction(a("get_nav"),["get_nav"],[],4));assert.throws(()=>verifyAction(a("review_drawdown"),[],[],4));assert.throws(()=>verifyAction(a("finish",["invented"]),["get_nav"],[],1));});
test("source outage produces partial evidence and no false success",async()=>{const r=await orchestrate({choose:chooser([a("get_nav"),a("review_company_sources"),a("finish",["company_sources"])]),tools:makeTools({now,load:async()=>{throw Error("offline")},companyReport:{generated:new Date(now).toISOString(),companies:[]}})});assert.equal(r.trace[0].status,"SOURCE_UNAVAILABLE");assert.equal(r.status,"NO_USABLE_EVIDENCE");});
test("wrong scheme identity fails closed",async()=>{const t=makeTools({now,load:async()=>({...metric,name:"Wrong fund"})});await assert.rejects(t.get_nav());await assert.rejects(t.review_return());});
test("stale company coverage rejected",async()=>{await assert.rejects(makeTools({now,companyReport:{generated:"2026-11-01",companies:[]}}).review_company_sources());});
test("planner cannot finish before attempting acquisition and risk review",()=>{assert.ok(!permitted([],[],5).includes("finish"));assert.ok(!permitted(["get_nav"],[{id:"nav"}],4).includes("finish"));assert.ok(permitted(["get_nav","review_drawdown"],[{id:"nav"},{id:"drawdown"}],1).includes("finish"));});
test("model failure is not recorded as completion",async()=>{const r=await orchestrate({choose:async()=>{throw Error("offline")},tools:{}});assert.equal(r.status,"MODEL_OR_ACTION_FAILED");assert.equal(r.evidence.length,0);});

test("model JSON retry accepts only permitted action",async()=>{let count=0;const result=await choose({allowed:["get_nav"],attempted:[],evidence:[],remaining:5},async()=>({ok:true,json:async()=>({message:{content:++count===1?'{"action":"place_order"}':'{"action":"get_nav"}'}})}));assert.equal(count,2);assert.deepEqual(result,{action:"get_nav",ids:[]});});
test("finish attaches observed evidence deterministically",async()=>{const r=await choose({allowed:["finish"],attempted:["get_nav"],evidence:[{id:"nav"}],remaining:1},async()=>({ok:true,json:async()=>({message:{content:'{"action":"finish","ids":["fake"]}'}})}));assert.deepEqual(r,{action:"finish",ids:["nav"]});});
test("model HTTP errors bounded and diagnostic",async()=>{let count=0;await assert.rejects(choose({allowed:["get_nav"],attempted:[],evidence:[],remaining:5},async()=>{count++;return {ok:false}}),/MODEL_HTTP/);assert.equal(count,2);});
test("NAV review separates valid abstention from failure",async()=>{const {choose:navChoose,selectEvidence}=require("../scripts/nav-agent.cjs");const r=await selectEvidence([metric],m=>navChoose(m,async()=>({ok:true,json:async()=>({message:{content:'{"action":"abstain"}'}})})));assert.equal(r.status,"MODEL_ABSTAINED");});

test("completion requires usable selected NAV, both metrics and all five company leads",async()=>{
 const companies=["Reliance Industries","Tata Consultancy Services","Infosys","State Bank of India","HDFC Bank"].map(company=>({company,status:"UNVERIFIED_LEADS",articles:[{}]}));
 const actions=[a("get_nav"),a("review_return"),a("review_drawdown"),a("review_company_sources"),a("finish",["nav","returns","drawdown","company_sources"])];
 const run=(m,c)=>orchestrate({choose:chooser([...actions]),tools:makeTools({now,load:async()=>m,companyReport:{generated:new Date(now).toISOString(),companies:c}})});
 assert.equal((await run(metric,companies)).status,"RESEARCH_COMPLETED");
 assert.equal((await run({...metric,drawdown365:null},companies)).status,"PARTIAL_RESEARCH");
 assert.equal((await run(metric,companies.map(c=>({...c,status:"SOURCE_UNAVAILABLE",articles:[]})))).status,"PARTIAL_RESEARCH");
 assert.equal((await run(metric,companies.slice(0,4))).status,"PARTIAL_RESEARCH");
});

test("deterministic planner is bounded and abstains without an LLM",async()=>{
 const {chooseDeterministic}=require("../scripts/agent-orchestrator.cjs");
 const companies=["Reliance Industries","Tata Consultancy Services","Infosys","State Bank of India","HDFC Bank"].map(company=>({company,status:"UNVERIFIED_LEADS",articles:[{}]}));
 const report={generated:new Date(now).toISOString(),companies};
 const r=await orchestrate({choose:chooseDeterministic,tools:makeTools({now,load:async()=>metric,companyReport:report})});
 assert.equal(r.status,"RESEARCH_COMPLETED");assert.equal(r.decision,"ABSTAIN");assert.equal(r.trace.length,5);
 const failed=await orchestrate({choose:chooseDeterministic,tools:makeTools({now,load:async()=>{throw Error("offline")}})});
 assert.equal(failed.status,"NO_USABLE_EVIDENCE");assert.equal(failed.decision,"ABSTAIN");
});
