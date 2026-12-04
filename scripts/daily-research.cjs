"use strict";
const fs=require("node:fs/promises");
const path=require("node:path");
const {officialNews}=require("./official-news.cjs");
function assessCompany(company,articles,errors){
 const clean=articles.filter(x=>typeof x.title==="string"&&typeof x.url==="string"&&Array.isArray(x.labels));
 const catalysts=clean.filter(x=>x.labels.includes("Potential business development")).map(x=>x.url);
 const risks=clean.filter(x=>x.labels.includes("Potential risk")).map(x=>x.url);
 const financial=clean.filter(x=>x.labels.includes("Financial/outlook mention")).map(x=>x.url);
 return {company,status:errors.length?"SOURCE_UNAVAILABLE":clean.length?"UNVERIFIED_LEADS":"NO_MATCHING_HEADLINES",articles:clean,errors,agents:{discovery:{catalystLinks:catalysts},risk:{riskLinks:risks},financial:{outlookLinks:financial},evidence:{officialFilingVerified:false,valuationVerified:false,decision:"ABSTAIN",missing:["Verified company identity and official filing","Current valuation and audited financial metrics","Independent counter-thesis and prospective evaluation"]}}};
}
function buildReport(companies,generated){
 if(!Number.isFinite(Date.parse(generated))||!Array.isArray(companies)||!companies.length)throw Error("Invalid report inputs");
 const complete=companies.every(c=>c.status!=="SOURCE_UNAVAILABLE"&&!c.errors.length);
 return {schemaVersion:1,generated,purpose:"Public company headline research; no investment recommendations",source:"GDELT DOC 2.0 / Infosys official RSS",dataStatus:complete?"QUERY_COMPLETED":"PARTIAL_OR_UNAVAILABLE",evidenceGate:"ABSTAIN — headlines are leads, not verified facts or return forecasts",companies};
}
function normalizeNews(payload,now){
 if(!Array.isArray(payload?.articles))throw Error("Unexpected provider response");
 const seen=new Set(),out=[];
 for(const a of payload.articles){
 if(typeof a.title!=="string"||!a.title.trim()||typeof a.url!=="string")continue;
 let u;try{u=new URL(a.url)}catch{continue}
 if(!["https:","http:"].includes(u.protocol)||u.username||u.password)continue;
 const m=/^(\d{4})(\d{2})(\d{2})T(\d{2})(\d{2})(\d{2})Z$/.exec(String(a.seendate));if(!m)continue;
 const iso=m[1]+"-"+m[2]+"-"+m[3]+"T"+m[4]+":"+m[5]+":"+m[6]+"Z",t=Date.parse(iso);
 if(!Number.isFinite(t)||new Date(t).toISOString().slice(0,19)!==iso.slice(0,19)||t>now||now-t>32*86400000)continue;
 u.hash="";if(seen.has(u.href))continue;seen.add(u.href);
 const title=a.title.slice(0,500),s=title.toLowerCase(),labels=[];
 if(/\b(contract|contracts|order book|order win|awarded|agreement|partnership|expansion|capacity|capex|launch|investment|acquisition)\b/.test(s))labels.push("Potential business development");
 if(/\b(loss|losses|fraud|probe|default|downgrade|penalty|lawsuit|layoffs|debt|recall|investigation|decline)\b/.test(s))labels.push("Potential risk");
 if(/\b(results|earnings|revenue|profit|margin|guidance|forecast|outlook)\b/.test(s))labels.push("Financial/outlook mention");
 out.push({title,url:u.href,seen:iso,dateType:"indexed_seen_time",source:"GDELT DOC 2.0",labels:labels.length?labels:["Needs review"]});
 }
 return out.sort((a,b)=>b.seen.localeCompare(a.seen)).slice(0,20);
}
const watchlist=["Reliance Industries","Tata Consultancy Services","Infosys","State Bank of India","HDFC Bank"];
async function queryCompany(name,now,fetcher=fetch){
 const query=new URLSearchParams({query:'"'+name+'"',mode:"artlist",format:"json",timespan:"30d",maxrecords:"20",sort:"datedesc"});
 const response=await fetcher("https://api.gdeltproject.org/api/v2/doc/doc?"+query,{signal:AbortSignal.timeout(20000),headers:{Accept:"application/json"}});
 if(!response.ok){const err=Error("HTTP "+response.status);err.rateLimited=response.status===429;throw err;}
 return normalizeNews(await response.json(),now);
}
async function run(){const generated=new Date().toISOString(),now=Date.parse(generated),companies=[];let blocked=false;
 for(let i=0;i<watchlist.length;i++){const name=watchlist[i];let articles=[],errors=[];if(blocked){errors.push("Skipped after provider throttling");}else{if(i>0)await new Promise(r=>setTimeout(r,6500));try{articles=await queryCompany(name,now);}catch(e){errors.push(e.rateLimited?"HTTP 429":"GDELT request failed");if(e.rateLimited)blocked=true;}}
 if(name==="Infosys"){try{const fallback=await officialNews(name,now);articles=[...articles,...fallback.articles].filter((a,i,all)=>all.findIndex(x=>x.url===a.url)===i).sort((a,b)=>b.seen.localeCompare(a.seen)).slice(0,20);errors.push(...fallback.errors);}catch{errors.push("Issuer RSS unavailable");}}
 const company=assessCompany(name,articles,errors);if(articles.length&&errors.length)company.status="UNVERIFIED_LEADS";companies.push(company);}
 const report=buildReport(companies,generated);const dir=path.join(__dirname,"..","data");await fs.mkdir(dir,{recursive:true});const temp=path.join(dir,"latest.json.tmp");await fs.writeFile(temp,JSON.stringify(report,null,2)+"\n");await fs.rename(temp,path.join(dir,"latest.json"));console.log(report.dataStatus);}
module.exports={assessCompany,buildReport,normalizeNews,queryCompany};if(require.main===module)run().catch(e=>{console.error(e.message);process.exitCode=1;});
