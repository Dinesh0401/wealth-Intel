"use strict";
/**
 * Public research read model. No DOM, storage, network, AI, or broker access.
 * @typedef {"ready"|"partial"|"stale"|"unavailable"} Availability
 * @typedef {{name:string,nav:number,date:string,return365:number|null,drawdown365:number|null}} FundSnapshot
 * @typedef {{state:Availability,generated:string|null,fund:FundSnapshot|null,coverage:number,total:number,steps:number}} Brief
 */
const FRESH_MS=48*3600000;
const RESEARCH_WATCHLIST=["Reliance Industries","Tata Consultancy Services","Infosys","State Bank of India","HDFC Bank"];
const validDate=(x,now)=>typeof x==="string"&&Number.isFinite(Date.parse(x))&&Date.parse(x)<=now;
const finiteOrNull=x=>typeof x==="number"&&Number.isFinite(x)?x:null;
function projectBrief(raw,now=Date.now()){
 const empty={state:"unavailable",generated:null,fund:null,coverage:0,total:0,steps:0};
 if(!raw||raw.schemaVersion!==1||!validDate(raw.generated,now)||!Array.isArray(raw.evidence)||!Array.isArray(raw.trace))return empty;
 const unique=new Set();for(const e of raw.evidence){if(!e||typeof e.id!=="string"||unique.has(e.id))return empty;unique.add(e.id);}
 const n=raw.evidence.find(e=>e.id==="nav"&&e.kind==="daily_nav"),ret=raw.evidence.find(e=>e.id==="returns"&&e.kind==="historical_returns"),dd=raw.evidence.find(e=>e.id==="drawdown"&&e.kind==="historical_drawdown");
 let fund=null;
 if(n&&typeof n.values?.name==="string"&&n.values.name.length<=200&&finiteOrNull(n.values.nav)>0&&validDate(n.date,now)&&Date.parse(n.date)<=Date.parse(raw.generated)&&Date.parse(raw.generated)-Date.parse(n.date)<=10*86400000){
  const r=ret?.date===n.date?finiteOrNull(ret.values?.return365):null;
  const d=dd?.date===n.date?finiteOrNull(dd.values?.drawdown365):null;
  fund={name:n.values.name,nav:n.values.nav,date:n.date,return365:r!==null&&r>=-1?r:null,drawdown365:d!==null&&d>=-1&&d<=0?d:null};
 }
 const source=raw.evidence.find(e=>e.id==="company_sources"&&e.kind==="source_coverage");
 const companies=Array.isArray(source?.values?.companies)?source.values.companies:[],coverage=RESEARCH_WATCHLIST.filter(name=>companies.filter(x=>x?.company===name).length===1&&companies.some(x=>x?.company===name&&x.status==="UNVERIFIED_LEADS"&&Number.isInteger(x.links)&&x.links>0)).length;
 const stale=now-Date.parse(raw.generated)>FRESH_MS;
 const state=stale?"stale":raw.status==="RESEARCH_COMPLETED"&&fund&&fund.return365!==null&&fund.drawdown365!==null&&coverage===RESEARCH_WATCHLIST.length?"ready":fund||coverage?"partial":"unavailable";
 return {state,generated:raw.generated,fund,coverage,total:companies.length,steps:raw.trace.length};
}
function formatResearchState(state){return ({ready:"Research updated",partial:"Partial coverage",stale:"Previous report",unavailable:"Research unavailable"})[state]||"Research unavailable";}
function formatPercent(value){return typeof value==="number"&&Number.isFinite(value)?(value*100).toFixed(2)+"%":"—";}
function projectWatchlist(raw,now=Date.now()){
 if(!raw||raw.schemaVersion!==1||!validDate(raw.generated,now)||!Array.isArray(raw.companies))return [];
 const stale=now-Date.parse(raw.generated)>FRESH_MS;
 return raw.companies.slice(0,20).filter(c=>typeof c?.company==="string"&&c.company.length<=100).map(c=>({name:c.company,stale,available:c.status==="UNVERIFIED_LEADS"&&Array.isArray(c.articles)&&c.articles.length>0,articles:(Array.isArray(c.articles)?c.articles:[]).filter(a=>typeof a?.title==="string"&&typeof a.url==="string"&&/^https:\/\/[^\s\\]+$/i.test(a.url)&&validDate(a.seen,now)&&Date.parse(a.seen)<=Date.parse(raw.generated)).slice(0,20).map(a=>({title:a.title.slice(0,300),url:a.url,seen:a.seen,source:typeof a.source==="string"?a.source:"Public news index"}))}));
}
const ISSUER_LINKS=Object.freeze({
 "Reliance Industries":"https://www.ril.com/investor/resource-center/corporate-announcements?page=0",
 "Tata Consultancy Services":"https://www.tcs.com/who-we-are/newsroom",
 "Infosys":"https://www.infosys.com/investors/reports-filings/exchange-filings.html",
 "State Bank of India":"https://sbi.bank.in/web/investor-relations/investor-relations",
 "HDFC Bank":"https://www.hdfc.bank.in/about-us/investor-relations"
});
function issuerLink(name){return Object.hasOwn(ISSUER_LINKS,name)?ISSUER_LINKS[name]:null;}
function issuerWatchlist(){return Object.keys(ISSUER_LINKS).map(name=>({name,stale:false,available:false,articles:[],previousLeads:[]}));}
const WealthDomain=Object.freeze({projectBrief,projectWatchlist,formatResearchState,formatPercent,issuerLink,issuerWatchlist});
if(typeof module!=="undefined")module.exports=WealthDomain;
