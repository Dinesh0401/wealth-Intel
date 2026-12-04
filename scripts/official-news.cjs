"use strict";
const {execFile}=require("node:child_process"),{promisify}=require("node:util"),path=require("node:path");
const exec=promisify(execFile);
const feeds=["https://www.infosys.com/investors.xml?soc=rssinv","https://www.infosys.com/media.xml?soc=rssmed"];
async function officialNews(company,now,runner=exec){
 if(company!=="Infosys")return null;
 const {stdout}=await runner("python3",[path.join(__dirname,"official-feed.py")],{timeout:45000,maxBuffer:512*1024,encoding:"utf8"});
 const data=JSON.parse(stdout);
 if(!Array.isArray(data.items)||!Array.isArray(data.errors))throw Error("Invalid official feed result");
 const rows=[];
 for(const a of data.items){
  if(typeof a.title!=="string"||typeof a.url!=="string"||!feeds.includes(a.feed))continue;
  let u;try{u=new URL(a.url)}catch{continue}
  if(u.protocol!=="https:"||u.hostname!=="www.infosys.com"||u.username||u.password)continue;
  const t=Date.parse(a.published);
  if(!Number.isFinite(t)||t>now||now-t>90*86400000)continue;
  u.hash="";if(rows.some(x=>x.url===u.href))continue;
  rows.push({title:a.title.slice(0,300),url:u.href,seen:new Date(t).toISOString(),dateType:"publisher_reported_publication",source:"Infosys official RSS",sourceUrl:a.feed,labels:["Issuer disclosure lead — verify context"]});
 }
 return {articles:rows.sort((a,b)=>b.seen.localeCompare(a.seen)).slice(0,20),errors:data.errors.map(()=>"Issuer feed unavailable")};
}
module.exports={officialNews,feeds};
