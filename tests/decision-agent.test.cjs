"use strict";
const {test}=require("node:test"),assert=require("node:assert/strict");
const {propose,review,modelReview,publicDecision}=require("../scripts/decision-agent.cjs");
const now=Date.parse("2026-12-07T07:00:00Z");
const base={instrument:"FICTIONAL_ASSET",observedAt:now,forecast:.04,lower:.02,upper:.06,cost:.002,ridgeMae:.009,baselineMae:.012,holdout:150,coverage:.9,drawdown:.1,exposure:.05};
test("fictional buy sell hold are proposal-only",()=>{
 for(const [e,action] of [[base,"PAPER_BUY"],[{...base,forecast:-.04,lower:-.06,upper:-.02},"PAPER_SELL"],[{...base,lower:-.01},"PAPER_HOLD"]]){
  const p=propose(e,now),r=review(e,p,now);
  assert.equal(p.action,action);assert.equal(r.verdict,"APPROVE_PAPER_RESEARCH");assert.equal(r.realDecision,"ABSTAIN");assert.equal(r.executionAllowed,false);
 }
});
test("independent reviewer vetoes weak model and excessive risk",()=>{
 for(const bad of [{holdout:20},{coverage:.4},{ridgeMae:.012},{drawdown:.2},{exposure:.3}]){
  const e={...base,...bad};assert.equal(review(e,propose(e,now),now).verdict,"REJECT_PAPER");
 }
});
test("tampered action evidence and expired proposals rejected",()=>{
 const p=propose(base,now);
 assert.equal(review(base,{...p,action:"PAPER_SELL"},now).verdict,"REJECT_PAPER");
 assert.equal(review({...base,cost:.003},p,now).verdict,"REJECT_PAPER");
 assert.equal(review(base,p,now+60000).verdict,"REJECT_PAPER");
 assert.equal(review(base,{...p,expiresAt:now+900000},now).verdict,"REJECT_PAPER");
});
test("real instruments and malformed fixture values rejected",()=>{
 for(const bad of [{instrument:"NSE:SBIN"},{lower:NaN},{holdout:1.5},{coverage:2},{lower:.5}]){
  assert.throws(()=>propose({...base,...bad},now));
 }
});
test("complete public research cannot bypass real data gates",()=>{
 const r=publicDecision({generated:new Date(now).toISOString(),status:"RESEARCH_COMPLETED",modelApproval:true,decision:"BUY"},now);
 assert.equal(r.decision,"ABSTAIN");assert.equal(r.review,"BLOCKED");assert.equal(r.executionAllowed,false);assert.equal(r.modelApproval,false);
 assert.equal(publicDecision(null,now).researchStatus,"UNAVAILABLE_OR_STALE");
});
test("model cannot override deterministic veto and fails closed",async()=>{
 const bad={...base,holdout:1};let called=false;
 const veto=await modelReview(bad,propose(bad,now),now,async()=>{called=true;throw Error()});
 assert.equal(called,false);assert.equal(veto.verdict,"REJECT_PAPER");
 const p=propose(base,now);
 const fake=async verdict=>({ok:true,json:async()=>({message:{content:JSON.stringify(verdict)}})});
 assert.equal((await modelReview(base,p,now,()=>fake({verdict:"APPROVE_PAPER_RESEARCH"}))).verdict,"APPROVE_PAPER_RESEARCH");
 assert.equal((await modelReview(base,p,now,()=>fake({verdict:"REJECT_PAPER"}))).verdict,"REJECT_PAPER");
 assert.equal((await modelReview(base,p,now,()=>fake({verdict:"BUY"}))).verdict,"REJECT_PAPER");
 assert.equal((await modelReview(base,p,now,async()=>{throw Error()})).verdict,"REJECT_PAPER");
});

test("public audit is redacted, bound to decision and detects alteration",()=>{
 const {auditedDecision,verifyDecisionAudit}=require("../scripts/decision-agent.cjs");
 const a=auditedDecision({generated:new Date(now).toISOString(),status:"RESEARCH_COMPLETED",privateToken:"DO_NOT_LOG"},now);
 assert.equal(verifyDecisionAudit(a),true);
 assert.equal(JSON.stringify(a).includes("DO_NOT_LOG"),false);
 assert.equal(verifyDecisionAudit({...a,decision:"BUY"}),false);
 assert.equal(verifyDecisionAudit({...a,reasons:[]}),false);
 assert.equal(verifyDecisionAudit({...a,audit:{...a.audit,evidence:{...a.audit.evidence,status:"PARTIAL_RESEARCH"}}}),false);
});
