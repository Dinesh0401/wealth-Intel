"use strict";
const test=require("node:test"),assert=require("node:assert/strict");
const {projectBrief,projectWatchlist,formatPercent}=require("../src/research-domain.js");
const now=Date.parse("2026-12-04T06:30:00Z"),fixture=()=>({schemaVersion:1,generated:"2026-12-04T06:29:10Z",status:"RESEARCH_COMPLETED",trace:[{}],evidence:[{id:"nav",kind:"daily_nav",date:"2026-12-02",values:{name:"Test growth fund",nav:180.85}},{id:"returns",kind:"historical_returns",date:"2026-12-02",values:{return365:0}},{id:"drawdown",kind:"historical_drawdown",date:"2026-12-02",values:{drawdown365:-.15}},{id:"company_sources",kind:"source_coverage",values:{companies:[{company:"Reliance Industries",status:"UNVERIFIED_LEADS",links:2},{company:"Infosys",status:"SOURCE_UNAVAILABLE",links:0}]}}]});
test("successful execution with incomplete provider coverage remains partial",()=>{const r=projectBrief(fixture(),now);assert.equal(r.state,"partial");assert.equal(r.coverage,1);assert.equal(r.total,2);assert.equal(r.fund.return365,0);assert.equal(formatPercent(r.fund.return365),"0.00%");});
test("missing metrics never become zero",()=>{const f=fixture();f.evidence[1].values.return365=null;assert.equal(projectBrief(f,now).fund.return365,null);assert.equal(formatPercent(null),"—");});
test("future reports and duplicate evidence fail closed",()=>{const f=fixture();assert.equal(projectBrief(f,now-3600000).state,"unavailable");f.evidence.push(f.evidence[0]);assert.equal(projectBrief(f,now).state,"unavailable");});
test("stale report explicitly labeled",()=>assert.equal(projectBrief(fixture(),now+3*86400000).state,"stale"));
test("cross-date risk values excluded",()=>{const f=fixture();f.evidence[2].date="2026-12-01";assert.equal(projectBrief(f,now).fund.drawdown365,null);});
test("invalid NAV not published as a fund snapshot",()=>{const f=fixture();f.evidence[0].values.nav=-1;assert.equal(projectBrief(f,now).fund,null);});
test("watchlist filters unsafe and future links",()=>{const f={schemaVersion:1,generated:"2026-12-04T06:29:10Z",companies:[{company:"Example",status:"UNVERIFIED_LEADS",articles:[{title:"Valid",url:"https://example.com/a",seen:"2026-12-03"},{title:"Bad",url:"javascript:alert(1)",seen:"2026-12-03"},{title:"Future",url:"https://example.com/b",seen:"2026-12-05"}]}]};assert.equal(projectWatchlist(f,now)[0].articles.length,1);});
test("bundled domain exactly matches source",()=>{const fs=require("node:fs"),path=require("node:path");const root=path.join(__dirname,".."),h=fs.readFileSync(path.join(root,"index.html"),"utf8");assert.equal(h.match(/<script id="research-domain-bundle">([\s\S]*?)<\/script>/)[1].trim(),fs.readFileSync(path.join(root,"src/research-domain.js"),"utf8").trim());});

test("missing coverage or missing risk metric cannot project a ready brief",()=>{
 const f=fixture();f.evidence=f.evidence.filter(e=>e.id!=="company_sources");
 assert.equal(projectBrief(f,now).state,"partial");
 const g=fixture();g.evidence.at(-1).values.companies=["Reliance Industries","Tata Consultancy Services","Infosys","State Bank of India","HDFC Bank"].map(company=>({company,status:"UNVERIFIED_LEADS",links:1}));
 assert.equal(projectBrief(g,now).state,"ready");
 g.evidence.at(-1).values.companies[4].company="Infosys";
 assert.equal(projectBrief(g,now).state,"partial");
 g.evidence.at(-1).values.companies[4].company="HDFC Bank";
 g.evidence[2].values.drawdown365=null;
 assert.equal(projectBrief(g,now).state,"partial");
});

test("issuer fallback provides five manual links without inventing evidence",()=>{const {issuerWatchlist,issuerLink}=require("../src/research-domain.js");const rows=issuerWatchlist();assert.equal(rows.length,5);assert.ok(rows.every(r=>!r.available&&r.articles.length===0&&issuerLink(r.name).startsWith("https://")));assert.equal(issuerLink("__proto__"),null);assert.equal(issuerLink("Unknown"),null);});
