"use strict";
// Pure domain operation. Input is validated NAV history in descending date order.
function annualDrawdown(rows){
 if(!Array.isArray(rows)||rows.length<100)return null;
 const end=Date.parse(rows[0].date),target=end-365*86400000;
 if(!Number.isFinite(end))return null;
 const start=rows.findIndex(r=>Date.parse(r.date)<=target);
 if(start<0||target-Date.parse(rows[start].date)>10*86400000)return null;
 const window=rows.slice(0,start+1).reverse();
 if(window.length<100)return null;
 let peak=0,loss=0,prior=null;
 for(const r of window){
  const date=Date.parse(r.date);
  if(!Number.isFinite(date)||typeof r.nav!=="number"||!Number.isFinite(r.nav)||r.nav<=0||prior!==null&&(date<=prior||date-prior>10*86400000))return null;
  prior=date;peak=Math.max(peak,r.nav);loss=Math.max(loss,1-r.nav/peak);
 }
 return {loss,from:window[0].date,to:window.at(-1).date};
}
const FundRisk=Object.freeze({annualDrawdown});
if(typeof module!=="undefined")module.exports=FundRisk;
