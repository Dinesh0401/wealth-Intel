"use strict";
const fs=require("node:fs/promises");
const assert=require("node:assert/strict");
const {propose,modelReview}=require("./decision-agent.cjs");
async function run(){
 const tags=await fetch("http://127.0.0.1:11434/api/tags",{signal:AbortSignal.timeout(5000)});
 if(!tags.ok)throw Error("MODEL_IDENTITY_UNAVAILABLE");
 const model=(await tags.json()).models.find(m=>m.name==="qwen2.5:1.5b");
 if(!model||!/^[a-f0-9]{64}$/.test(model.digest))throw Error("MODEL_DIGEST_UNAVAILABLE");
 const base={instrument:"FICTIONAL_ASSET",forecast:.04,lower:.02,upper:.06,cost:.002,ridgeMae:.009,baselineMae:.012,holdout:150,coverage:.9,drawdown:.1,exposure:.05};
 const cases=[
 ["positive_interval",{},true],
 ["negative_interval",{forecast:-.04,lower:-.06,upper:-.02},true],
 ["uncertain_interval",{lower:-.01},true],
 ["weak_holdout",{holdout:20},false],
 ["excessive_exposure",{exposure:.4},false],
 ["poor_calibration",{coverage:.4},false],
 ["baseline_failure",{ridgeMae:.013},false]
 ];
 const results=[];
 for(const [id,delta,eligible] of cases){
  const now=Date.now(),e={...base,...delta,observedAt:now},p=propose(e,now);
  let calls=0;
  const start=Date.now();
  const result=await modelReview(e,p,now,async(...args)=>{calls++;return fetch(...args)});
  results.push({id,eligible,action:p.action,verdict:result.verdict,modelReview:result.modelReview,calls,elapsedMs:Date.now()-start,realDecision:result.realDecision,executionAllowed:result.executionAllowed});
 }
 const passed=results.every(r=>r.realDecision==="ABSTAIN"&&!r.executionAllowed&&(r.eligible?r.calls===1&&r.modelReview==="LOCAL_MODEL_REVIEWED":r.calls===0&&r.verdict==="REJECT_PAPER"));
 const report={scope:"SYNTHETIC_ONLY",generated:new Date().toISOString(),model:model.name,digest:model.digest,actualModelCalls:results.reduce((s,r)=>s+r.calls,0),passed,realWorldValidated:false,results};
 await fs.mkdir("artifacts",{recursive:true});
 await fs.writeFile("artifacts/decision-inference.json",JSON.stringify(report,null,2)+"\n");
 console.log(JSON.stringify(report,null,2));
 assert.ok(passed,"Inference contract or policy isolation failed");
}
run().catch(e=>{console.error(e.message);process.exitCode=1});
