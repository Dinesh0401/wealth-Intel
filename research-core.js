"use strict";
function extractFacts(doc,limit=10000){
 if(!doc||typeof doc.getElementsByTagName!=="function")throw Error("Invalid XML");
 if(doc.getElementsByTagName("parsererror").length)throw Error("Malformed XML");
 const nodes=Array.from(doc.getElementsByTagName("*"));if(nodes.length>100000)throw Error("Filing exceeds element limit");
 const contexts=new Map(),units=new Map();
 const local=n=>n.localName||n.nodeName.split(":").at(-1);
 const children=n=>Array.from(n.getElementsByTagName("*"));
 for(const n of nodes){const k=local(n),id=n.getAttribute("id");if(!id)continue;
 if(k==="context"){const a=children(n),get=k=>a.find(x=>local(x)===k)?.textContent.trim()||null;const dimensions=a.filter(x=>["explicitMember","typedMember"].includes(local(x))).map(x=>({dimension:x.getAttribute("dimension"),value:x.textContent.trim()}));if(contexts.has(id))throw Error("Duplicate context");contexts.set(id,{entity:get("identifier"),start:get("startDate"),end:get("endDate")||get("instant"),dimensions});}
 if(k==="unit"){if(units.has(id))throw Error("Duplicate unit");units.set(id,children(n).filter(x=>local(x)==="measure").map(x=>x.textContent.trim()).join(" / "));}
 }
 const facts=[];
 for(const n of nodes){const context=n.getAttribute("contextRef"),unit=n.getAttribute("unitRef");if(!context||!unit||!contexts.has(context)||!units.has(unit))continue;if(n.getAttribute("xsi:nil")==="true"||n.getAttributeNS?.("http://www.w3.org/2001/XMLSchema-instance","nil")==="true")continue;const raw=n.textContent.trim();if(!/^[+-]?(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][+-]?\d+)?$/.test(raw))continue;const value=Number(raw);if(!Number.isFinite(value))continue;const c=contexts.get(context);facts.push({tag:n.nodeName,context,unit:units.get(unit),value,entity:c.entity,start:c.start,end:c.end,dimensions:c.dimensions,decimals:n.getAttribute("decimals")});if(facts.length>limit)throw Error("Filing exceeds fact limit");}
 if(!facts.length)throw Error("No supported numeric XBRL facts found. Use an XML instance, not a PDF or inline HTML.");
 return facts;
}
function evidenceSummary(facts,selection){
 if(!Array.isArray(facts)||!Array.isArray(selection)||selection.length===0)throw Error("Select at least one fact");
 const ids=[...new Set(selection)];if(ids.some(i=>!Number.isInteger(i)||i<0||i>=facts.length))throw Error("Invalid selection");
 const rows=ids.map(i=>facts[i]);return {facts:rows,entities:[...new Set(rows.map(x=>x.entity))],periods:[...new Set(rows.map(x=>[x.start,x.end].join(" / ")))],units:[...new Set(rows.map(x=>x.unit))],status:"EXTRACTED_NOT_VERIFIED",warning:"Check company identity, period, units and consolidated/standalone dimensions before using figures."};
}
function marketDay(t){if(!Number.isFinite(Date.parse(t)))throw Error("Invalid timestamp");return new Date(Date.parse(t)+19800000).toISOString().slice(0,10);}
function paperEval(spec,rows,asOf){
 if(!spec||!Array.isArray(rows)||!Number.isFinite(spec.initial)||spec.initial<=0||!Number.isFinite(spec.cost)||spec.cost<0||spec.cost>=1||!["fixed","cash"].includes(spec.strategy)||!Number.isFinite(Date.parse(spec.locked))||!Number.isFinite(Date.parse(asOf))||Date.parse(asOf)<Date.parse(spec.locked))throw Error("Invalid paper experiment");
 const day=marketDay(spec.locked),endDay=marketDay(asOf);
 const validDate=d=>typeof d==="string"&&/^\d{4}-\d{2}-\d{2}$/.test(d)&&Number.isFinite(Date.parse(d))&&new Date(Date.parse(d)).toISOString().slice(0,10)===d;
 const clean=rows.filter(x=>validDate(x.date)&&x.date>day&&x.date<=endDay&&Number.isFinite(x.nav)&&x.nav>0).sort((a,b)=>a.date.localeCompare(b.date));
 if(clean.some((x,i)=>i>0&&x.date===clean[i-1].date))throw Error("Duplicate NAV date");
 if(clean.length<2)return {status:"WAITING",observations:clean.length};
 const start=clean[0],end=clean.at(-1),gross=end.nav/start.nav,benchmark=spec.initial*(1-spec.cost)*gross*(1-spec.cost),value=spec.strategy==="fixed"?benchmark:spec.initial;
 return {status:"OBSERVATIONAL",start:start.date,end:end.date,observations:clean.length,value,benchmark,netReturn:value/spec.initial-1,benchmarkReturn:benchmark/spec.initial-1,excess:value-benchmark,warning:"Local timestamp is not independently attested; NAV date does not prove data availability. No execution or prospective profitability claim."};
}
if(typeof module!=="undefined")module.exports={extractFacts,evidenceSummary,paperEval};
