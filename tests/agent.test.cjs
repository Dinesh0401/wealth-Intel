"use strict";
const test=require("node:test"),assert=require("node:assert/strict");
const {agentLoop,validateAction}=require("../scripts/research-agent.cjs");
const sample={title:"Example expansion",url:"https://example.com/a",labels:["Potential business development"]};
test("agent chooses a tool, then cites observed evidence",async()=>{const a=await agentLoop({company:"Example",initial:[sample],choose:async s=>s.used.length?{action:"finish",evidenceIds:[1,2]}:{action:"search_risk"},search:async()=>[{...sample,url:"https://example.com/b"}]});assert.equal(a.status,"COMPLETED_RESEARCH");assert.equal(a.trace.length,2);assert.equal(a.evidence.length,2);assert.equal(a.decision,"ABSTAIN");});
test("invalid tool and unknown references fail closed",()=>{assert.throws(()=>validateAction({action:"shell"},[],[1]));assert.throws(()=>validateAction({action:"finish",evidenceIds:[2]},[],[1]));});
test("repeated calls stop and duplicate evidence is ignored",async()=>{const a=await agentLoop({company:"Example",initial:[sample],choose:async()=>({action:"search_growth"}),search:async()=>[sample]});assert.equal(a.status,"MODEL_OR_ACTION_FAILURE");assert.equal(a.evidence.length,1);assert.equal(a.trace.length,2);});
test("provider failure is explicit",async()=>{const a=await agentLoop({company:"Example",initial:[sample],choose:async()=>({action:"search_risk"}),search:async()=>{throw Error("offline")}});assert.equal(a.status,"PARTIAL_SOURCE_FAILURE");});
test("bounded execution",async()=>{let n=0;const a=await agentLoop({company:"Example",initial:[sample],maxSteps:1,choose:async()=>({action:"search_growth"}),search:async()=>{n++;return []}});assert.equal(n,1);assert.equal(a.status,"BUDGET_EXHAUSTED");});

test("agent stops immediately after provider throttles and records cooldown",async()=>{
 const retryAfter="2026-12-07T10:00:00.000Z";let calls=0;
 const r=await agentLoop({company:"Example",initial:[sample],choose:async()=>({action:"search_risk"}),search:async()=>{calls++;throw Object.assign(Error("429"),{rateLimited:true,retryAfter})}});
 assert.equal(calls,1);assert.equal(r.providerCooldown,retryAfter);assert.equal(r.status,"PARTIAL_SOURCE_FAILURE");assert.equal(r.trace[0].status,"PROVIDER_COOLDOWN");
});
test("agent cannot finish with empty citations",()=>assert.throws(()=>validateAction({action:"finish",evidenceIds:[]},[],[1])));

test("free company planner investigates both sides and cites only observed IDs",async()=>{const {chooseDeterministic}=require("../scripts/research-agent.cjs");const calls=[];const r=await agentLoop({company:"Example",initial:[sample],choose:chooseDeterministic,search:async(c,action)=>{calls.push(action);return []}});assert.deepEqual(calls,["search_growth","search_risk"]);assert.equal(r.status,"COMPLETED_RESEARCH");assert.deepEqual(r.selectedEvidenceIds,[1]);assert.equal(r.decision,"ABSTAIN");});
