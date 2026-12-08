"use strict";
// Fictional proposal experiments and real-world evidence gate. No execution or broker access.
const crypto=require("node:crypto"),fs=require("node:fs/promises"),path=require("node:path");
const VERSION="decision-rehearsal-v1";
const POLICY=Object.freeze({minHoldout:100,minCoverage:.85,maxDrawdown:.15,maxExposure:.10,minImprovement:.05,expiryMs:60000});
const KEYS=["instrument","observedAt","forecast","lower","upper","cost","ridgeMae","baselineMae","holdout","coverage","drawdown","exposure"];
const digest=x=>crypto.createHash("sha256").update(JSON.stringify(x)).digest("hex");
function normalize(x){
 if(!x||typeof x!=="object"||x.instrument!=="FICTIONAL_ASSET"||!KEYS.slice(1).every(k=>typeof x[k]==="number"&&Number.isFinite(x[k])))throw Error("INVALID_FIXTURE");
 const e=Object.fromEntries(KEYS.map(k=>[k,x[k]]));
 if(!Number.isSafeInteger(e.observedAt)||e.observedAt<0||e.lower>e.forecast||e.forecast>e.upper
  ||e.lower< -1||e.upper>1||e.cost<0||e.cost>1||e.ridgeMae<0||e.baselineMae<=0
  ||!Number.isSafeInteger(e.holdout)||e.holdout<0||e.coverage<0||e.coverage>1||e.drawdown<0||e.drawdown>1||e.exposure<0||e.exposure>1)throw Error("INVALID_FIXTURE");
 return e;
}
function propose(input,now){
 const e=normalize(input);
 const action=e.lower>e.cost?"PAPER_BUY":e.upper< -e.cost?"PAPER_SELL":"PAPER_HOLD";
 return {scope:"SYNTHETIC_ONLY",policy:VERSION,evidenceHash:digest(e),createdAt:now,expiresAt:now+POLICY.expiryMs,action};
}
// Separate reviewer re-derives safety checks from canonical evidence, not planner explanations.
function review(input,proposal,now){
 try{
  const e=normalize(input),reasons=[];
  if(!Number.isSafeInteger(now)||!proposal||proposal.scope!=="SYNTHETIC_ONLY"||proposal.policy!==VERSION||proposal.evidenceHash!==digest(e))reasons.push("EVIDENCE_BINDING");
  if(!Number.isSafeInteger(proposal?.createdAt)||!Number.isSafeInteger(proposal?.expiresAt)||proposal.createdAt<e.observedAt||proposal.createdAt>now||proposal.expiresAt!==proposal.createdAt+POLICY.expiryMs||now>=proposal.expiresAt||now-e.observedAt>POLICY.expiryMs||e.observedAt>now)reasons.push("STALE_OR_FUTURE");
  if(e.holdout<POLICY.minHoldout)reasons.push("INSUFFICIENT_HOLDOUT");
  if(e.coverage<POLICY.minCoverage)reasons.push("UNCERTAINTY_COVERAGE");
  if(e.ridgeMae>e.baselineMae*(1-POLICY.minImprovement))reasons.push("BASELINE_NOT_BEATEN");
  if(e.drawdown>POLICY.maxDrawdown||e.exposure>POLICY.maxExposure)reasons.push("RISK_LIMIT");
  const expected=e.lower>e.cost?"PAPER_BUY":e.upper< -e.cost?"PAPER_SELL":"PAPER_HOLD";
  if(proposal?.action!==expected)reasons.push("ACTION_MISMATCH");
  return {verdict:reasons.length?"REJECT_PAPER":"APPROVE_PAPER_RESEARCH",reasons,proposalHash:digest(proposal??null),realDecision:"ABSTAIN",executionAllowed:false};
 }catch{return {verdict:"REJECT_PAPER",reasons:["INVALID_FIXTURE"],proposalHash:null,realDecision:"ABSTAIN",executionAllowed:false}}
}
// Optional local model is a second opinion on fictional inputs. It cannot override policy.
async function modelReview(input,proposal,now,fetcher=fetch){
 const gate=review(input,proposal,now);
 if(gate.verdict!=="APPROVE_PAPER_RESEARCH")return {...gate,modelReview:"NOT_RUN_POLICY_REJECTED"};
 try{
  const r=await fetcher("http://127.0.0.1:11434/api/chat",{method:"POST",headers:{"Content-Type":"application/json"},signal:AbortSignal.timeout(30000),body:JSON.stringify({model:"qwen2.5:1.5b",stream:false,format:"json",options:{temperature:0,num_predict:80},messages:[{role:"system",content:'Review the fictional proposal only. Reply exactly {"verdict":"APPROVE_PAPER_RESEARCH"} or {"verdict":"REJECT_PAPER"}. Reject on uncertainty. No actual investment guidance.'},{role:"user",content:JSON.stringify({evidence:normalize(input),proposal})}]})});
  if(!r.ok)throw Error();
  const v=JSON.parse((await r.json()).message.content);
  if(!v||Object.keys(v).length!==1||!["APPROVE_PAPER_RESEARCH","REJECT_PAPER"].includes(v.verdict))throw Error();
  return {...gate,verdict:v.verdict,modelReview:"LOCAL_MODEL_REVIEWED",reasons:v.verdict==="REJECT_PAPER"?["MODEL_VETO"]:[]};
 }catch{return {...gate,verdict:"REJECT_PAPER",modelReview:"UNAVAILABLE",reasons:["MODEL_UNAVAILABLE_OR_INVALID"]}}
}
function publicDecision(report,now=Date.now()){
 // Current deployed system cannot independently attest real model, rights or portfolio evidence.
 // Public report coverage is NOT an investment-quality approval.
 const generated=typeof report?.generated==="string"?Date.parse(report.generated):NaN;
 const fresh=Number.isFinite(generated)&&generated<=now&&now-generated<=48*3600000;
 const status=fresh&&["RESEARCH_COMPLETED","PARTIAL_RESEARCH","NO_USABLE_EVIDENCE","MODEL_OR_ACTION_FAILED","BUDGET_EXHAUSTED","NO_VALID_ACTION"].includes(report?.status)?report.status:"UNAVAILABLE_OR_STALE";
 const reasons=["REAL_DATA_RIGHTS_UNVERIFIED","REAL_MODEL_NOT_VALIDATED","FUNDAMENTALS_NOT_VALIDATED","PORTFOLIO_RISK_NOT_VALIDATED","PRIVATE_INGRESS_NOT_APPROVED"];
 if(status!=="RESEARCH_COMPLETED")reasons.push("RESEARCH_COVERAGE_INCOMPLETE");
 return {schemaVersion:1,generated:new Date(now).toISOString(),policy:VERSION,scope:"PUBLIC_RESEARCH_ONLY",researchStatus:status,proposal:"ABSTAIN",review:"BLOCKED",decision:"ABSTAIN",reasons,executionAllowed:false,reviewer:"DETERMINISTIC_POLICY",modelApproval:false};
}
async function run(){
 const dir=path.join(__dirname,"..","data");
 let report=null;try{const file=path.join(dir,"orchestrator-latest.json");if((await fs.stat(file)).size<=131072)report=JSON.parse(await fs.readFile(file,"utf8"));}catch{}
 const result=auditedDecision(report);
 await fs.writeFile(path.join(dir,"decision-latest.json.tmp"),JSON.stringify(result,null,2)+"\n");
 await fs.rename(path.join(dir,"decision-latest.json.tmp"),path.join(dir,"decision-latest.json"));
 console.log(result.decision,result.review);
}
// Only canonical public status and timestamp enter the audit; never raw evidence or secrets.
function auditedDecision(report,now=Date.now()){
 const result=publicDecision(report,now);
 const generated=typeof report?.generated==="string"?Date.parse(report.generated):NaN;
 const evidence={generated:Number.isFinite(generated)?new Date(generated).toISOString():null,status:result.researchStatus};
 return {...result,audit:{version:1,evidenceHash:digest(evidence),decisionHash:digest(result),
  evidence,history:"PUBLIC_GIT_HISTORY",executionAllowed:false}};
}
function verifyDecisionAudit(record){
 try{
  const {audit,...result}=record;
  return audit.version===1&&audit.executionAllowed===false&&result.executionAllowed===false&&result.decision==="ABSTAIN"&&
   audit.evidence.status===result.researchStatus&&audit.evidenceHash===digest(audit.evidence)&&audit.decisionHash===digest(result);
 }catch{return false}
}
module.exports={propose,review,modelReview,publicDecision,auditedDecision,verifyDecisionAudit,normalize,POLICY};
if(require.main===module)run().catch(()=>{console.error("Decision audit failed");process.exitCode=1});
