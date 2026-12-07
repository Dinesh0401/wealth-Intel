"use strict";
const {test}=require("node:test"),assert=require("node:assert/strict"),fs=require("node:fs"),vm=require("node:vm");
const html=fs.readFileSync(require("node:path").join(__dirname,"..","index.html"),"utf8");
test("home decision audit never exposes a real investment approval",async()=>{
 const start=html.indexOf("let decisionBusy=false;"),end=html.indexOf('by("decisionRefresh").addEventListener',start);
 assert.ok(start>=0&&end>start);
 const current={schemaVersion:1,scope:"PUBLIC_RESEARCH_ONLY",decision:"ABSTAIN",review:"BLOCKED",executionAllowed:false,modelApproval:false,generated:new Date().toISOString()};
 for(const [report,valid] of [[current,true],[{...current,decision:"BUY"},false],[{...current,executionAllowed:true},false],[{...current,generated:"2020-01-01T00:00:00Z"},false]]){
  const values={},button={disabled:false};
  const ctx=vm.createContext({by:()=>button,put:(k,v)=>{values[k]=v},publicReport:async()=>report,Date});
  await vm.runInContext(html.slice(start,end)+"\nupdateDecisionStatus()",ctx);
  assert.equal(values.decisionMeta.startsWith("Report generated"),valid);
  assert.equal(button.disabled,false);
 }
 assert.match(html,/ABSTAIN · real approval blocked/);
});
