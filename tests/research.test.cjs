// Run: node --test tests/research.test.cjs
const test = require("node:test");
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const vm = require("node:vm");
const html = fs.readFileSync(path.join(__dirname,"..","index.html"),"utf8");
const start = html.indexOf("function fundamentalScreen(v)");
const end = html.indexOf("const researchState=",start);
assert.ok(start >= 0 && end > start);
const script = html.match(/<script>([\s\S]*?)<\/script>/)[1];
new vm.Script(script);
const api = vm.runInNewContext(html.slice(start,end)+"\n({fundamentalScreen,triage,validLink,newsRecords,portfolioLab})");
const v={revenue:120,priorRevenue:100,profit:12,priorProfit:10,debt:10,equity:50,ocf:20,capex:5,price:100,eps:5};
const close=(x,y)=>assert.ok(Math.abs(x-y)<1e-8);
test("fundamental ratios",()=>{const a=api.fundamentalScreen(v);close(a.growth,.2);close(a.margin,.1);assert.equal(a.pe,20);assert.equal(a.fcf,15);assert.equal(a.flags.length,0)});
test("losses, debt and negative cash flow trigger flags",()=>{assert.ok(api.fundamentalScreen({...v,profit:-1,ocf:1,debt:100,eps:-1}).flags.length>=4)});
test("missing or invalid figures fail closed",()=>{assert.throws(()=>api.fundamentalScreen({...v,priorRevenue:0}));assert.throws(()=>api.fundamentalScreen({...v,eps:NaN}))});
test("headline triage is not a price signal",()=>{assert.ok(api.triage("Fraud probe").includes("Potential risk"));assert.ok(api.triage("Expansion announced").includes("Potential business development"))});
test("reject invalid, duplicated and future news",()=>{const row={title:"Company awarded contract",url:"https://example.com/a",seendate:"20261203T090000Z"};const result=api.newsRecords({articles:[row,row,{...row,url:"https://example.com/b",seendate:"20261204T090000Z"},{...row,url:"javascript:alert(1)"}]},Date.parse("2026-12-03T10:00:00Z"));assert.equal(result.length,1);assert.ok(result[0].labels.includes("Potential business development"));assert.throws(()=>api.newsRecords({},0));assert.equal(api.validLink("https://example.com@bad.com"),false);assert.equal(api.validLink("https://a.com\\@b.com"),false)});
function series(){const s=[[],[]];for(let i=0;i<37;i++){const date=new Date(Date.UTC(2023,i+1,0)).toISOString().slice(0,10);s[0].push({date,nav:100*1.005**i});s[1].push({date,nav:100*1.008**i*(i%2===0?1:.92)});}return s.map(rows=>({rows}));}
test("allocation constraints and held-out months",()=>{const p=api.portfolioLab(series(),.75);close(p.weights.reduce((s,x)=>s+x,0),1);assert.ok(p.weights.every(w=>w<=.75));assert.equal(p.trainMonths,24);assert.equal(p.testMonths,12);assert.ok(p.test.vol<=p.equal.vol)});
test("holdout perturbations do not change selected weights",()=>{const a=series(),p=api.portfolioLab(a,.75);a[1].rows=a[1].rows.map((r,i)=>i>24?{...r,nav:r.nav*(i%2===0?2:.5)}:r);const q=api.portfolioLab(a,.75);assert.deepEqual(Array.from(p.weights),Array.from(q.weights));assert.notEqual(p.test.vol,q.test.vol)});
test("reject infeasible weights and short history",()=>{assert.throws(()=>api.portfolioLab(series(),.3));assert.throws(()=>api.portfolioLab(series().map(s=>({rows:s.rows.slice(0,10)})),.75))});
