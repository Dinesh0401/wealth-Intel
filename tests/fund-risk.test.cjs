"use strict";
const test=require("node:test"),assert=require("node:assert/strict"),fs=require("node:fs"),path=require("node:path");
const {annualDrawdown}=require("../src/fund-risk.js");
function fixture(){return Array.from({length:366},(_,i)=>({date:new Date(Date.UTC(2026,11,2)-i*86400000).toISOString().slice(0,10),nav:i===180?80:100}));}
test("annual maximum drawdown measures peak to trough",()=>{const r=annualDrawdown(fixture());assert.ok(Math.abs(r.loss-.2)<1e-12);assert.equal(r.to,"2026-12-02");});
test("inadequate or interrupted data returns null",()=>{assert.equal(annualDrawdown(fixture().slice(0,50)),null);assert.equal(annualDrawdown(fixture().filter((_,i)=>i<100||i>125)),null);});
test("flat history is genuine zero loss",()=>assert.equal(annualDrawdown(fixture().map(r=>({...r,nav:100}))).loss,0));
test("invalid values and duplicates fail closed",()=>{const r=fixture();r[100].nav=0;assert.equal(annualDrawdown(r),null);const d=fixture();d[100].date=d[99].date;assert.equal(annualDrawdown(d),null);});
test("release bundles exact domain source",()=>{const root=path.join(__dirname,"..");const h=fs.readFileSync(path.join(root,"index.html"),"utf8");assert.equal(h.match(/<script id="fund-risk-bundle">([\s\S]*?)<\/script>/)[1].trim(),fs.readFileSync(path.join(root,"src/fund-risk.js"),"utf8").trim());});
