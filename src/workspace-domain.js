"use strict";
const PROFILE_KEY="wealthintel.workspace.v1";
const GOAL_FIELDS=["target","share","monthly","years","rate"];
function validateGoal(g){
 if(!g||GOAL_FIELDS.some(k=>typeof g[k]!=="number"||!Number.isFinite(g[k])))return null;
 if(g.target<=0||g.target>1e12||g.share<=0||g.share>100||g.monthly<0||g.monthly>1e10||g.years<1||g.years>50||g.rate<=-100||g.rate>100)return null;
 return Object.fromEntries(GOAL_FIELDS.map(k=>[k,g[k]]));
}
function validateFund(f){
 if(!f||typeof f.code!=="string"||!/^\d{1,12}$/.test(f.code)||typeof f.name!=="string"||!f.name.trim()||f.name.length>200)return null;
 return {code:f.code,name:f.name.trim()};
}
function normalizeWorkspace(raw){
 const clean={schemaVersion:1,goal:null,funds:[]};if(raw?.schemaVersion!==1)return clean;
 clean.goal=validateGoal(raw.goal);const seen=new Set();
 for(const entry of Array.isArray(raw.funds)?raw.funds.slice(0,100):[]){const f=validateFund(entry);if(f&&!seen.has(f.code)&&clean.funds.length<12){seen.add(f.code);clean.funds.push(f);}}
 return clean;
}
function readWorkspace(storage){try{return normalizeWorkspace(JSON.parse(storage.getItem(PROFILE_KEY)||"null"));}catch{return normalizeWorkspace(null);}}
function saveWorkspace(storage,state){const clean=normalizeWorkspace(state);storage.setItem(PROFILE_KEY,JSON.stringify(clean));return clean;}
const WealthWorkspace=Object.freeze({PROFILE_KEY,GOAL_FIELDS,validateGoal,validateFund,normalizeWorkspace,readWorkspace,saveWorkspace});
if(typeof module!=="undefined")module.exports=WealthWorkspace;
