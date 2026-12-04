const routes = ["home","plan","stock","fund","trade","market","research","more","settings"];
function parseRoute(value) {
  return routes.includes(value) ? value : "home";
}
function resolveQuery(value) {
  const q = value.trim().toLowerCase().replace(/[^a-z0-9\s]/g," ");
  if (!q) return null;
  if (/\b(xbrl|filing|filings|xml)\b/.test(q)) return {route:"research",anchor:"xFile"};
  if (/\b(report|reports|export|download)\b/.test(q)) return {route:"research",anchor:"reportRun"};
  if (/\b(agent|agents|ai|review)\b/.test(q)) return {route:"research",anchor:"orchestratorRead"};
  if (/\b(nav|nifty|market|sensex|quote|quotes)\b/.test(q)) return {route:"market"};
  if (/\b(house|home|emi|loan|goal|saving|savings)\b/.test(q)) return {route:"plan"};
  if (/\b(paper|trade|trading)\b/.test(q)) return {route:"trade"};
  if (/\b(company|news|financials|fundamentals)\b/.test(q)) return {route:"research",anchor:"newsCompany"};
  if (/\b(portfolio|allocation)\b/.test(q)) return {route:"research",anchor:"portRun"};
  if (/\b(fund|funds|sip|mutual)\b/.test(q)) return {route:"fund"};
  if (/\b(stock|stocks|valuation|eps)\b/.test(q)) return {route:"stock"};
  if (/\b(settings|install|offline|privacy)\b/.test(q)) return {route:"settings"};
  if (/\b(research|risk)\b/.test(q)) return {route:"research"};
  return null;
}
function initModernUI() {
  const el = (id) => {
    const node=document.getElementById(id);
    if(!node) throw new Error("Missing UI element: "+id);
    return node;
  };
  const drawer=el("modernDrawer"), query=el("modernQuery"), feedback=el("queryFeedback");
  const main=el("modernMain"), menu=el("modernMenu");
  let active="home";
  function navigate(dest, push=true) {
    active=dest.route;
    for(const route of routes) el(route==="home"?"modernHome":route==="more"?"modernMore":route==="settings"?"modernSettings":route).hidden=route!==active;
    el("modernGoal").hidden=active!=="plan";
    el("modernFooter").hidden=active==="home";
    el("modernTitle").textContent=({home:"",plan:"House fund plan",stock:"Stock valuation",fund:"Fund research",trade:"Paper trading",market:"Market feed",research:"Research lab",more:"Explore",settings:"Settings"})[active];
    el("modernTitle").hidden=active==="home";
    for(const b of document.querySelectorAll("[data-modern-route]")) {
      if(b.closest("#modernBottom")) {
        const selected=b.dataset.modernRoute===(active==="home"||active==="plan"||active==="market"||active==="research"?active:active==="fund"||active==="stock"?"research":"more");
        b.setAttribute("aria-current",selected?"page":"false");
      }
    }
    if(drawer.open)drawer.close();
    const hash="#"+active+(active==="research"&&dest.anchor?"/"+dest.anchor:"");
    if(push&&location.hash!==hash)history.pushState(null,"",hash);
    window.scrollTo(0,0);
    const target=dest.anchor?document.getElementById(dest.anchor):null;
    const selectedGroup=active==="research"?target?.closest(".research-group"):null;
    el("researchLanding").hidden=Boolean(selectedGroup);
    el("researchBack").hidden=!selectedGroup;
    for(const group of document.querySelectorAll("#research .research-group")){
      group.hidden=group!==selectedGroup;
      group.open=group===selectedGroup;
    }
    if(active==="research"&&selectedGroup){
      el("modernTitle").textContent=selectedGroup.querySelector("summary")?.textContent||"Research";
      if(dest.anchor==="orchestratorRead")el("orchestratorRead").click();
      if(dest.anchor==="navAgentRead")el("navAgentRead").click();
      if(dest.anchor==="agentRead")el("agentRead").click();
      if(dest.anchor==="dailyRead")el("dailyRead").click();
    }else if(active==="research"){el("modernTitle").textContent="Discover";el("researchRefresh").click();}
    if(target&&!selectedGroup)requestAnimationFrame(()=>{target.scrollIntoView({block:"center"});});

  }
  document.addEventListener("click",e=>{
    const node=(e.target)?.closest("[data-modern-route]");
    if(node){navigate({route:parseRoute(node.dataset.modernRoute||""),anchor:node.dataset.anchor});}
  });
  menu.addEventListener("click",()=>{drawer.showModal();menu.setAttribute("aria-expanded","true");});
  el("modernClose").addEventListener("click",()=>drawer.close());
  drawer.addEventListener("close",()=>{menu.setAttribute("aria-expanded","false");});
  drawer.addEventListener("click",e=>{if(e.target===drawer){const r=drawer.getBoundingClientRect();if(e.clientX>r.right||e.clientX<r.left||e.clientY<r.top||e.clientY>r.bottom)drawer.close();}});
  el("modernSearch").addEventListener("submit",e=>{
    e.preventDefault();const dest=resolveQuery(query.value);
    if(dest){feedback.textContent="Opening matching research tool.";navigate(dest);}
    else feedback.textContent="Try house plan, mutual fund NAV, company research, filings or reports. This is a tool search, not an AI chat.";
  });
  el("modernFocusSearch").addEventListener("click",()=>{navigate({route:"home"});query.focus();});
  el("modernQuick").addEventListener("click",()=>navigate({route:"more"}));
  function fromHash(){const [route,anchor]=location.hash.slice(1).split("/");return {route:parseRoute(route),anchor:route==="research"&&anchor&&document.getElementById(anchor)?.closest("#research .research-group")?anchor:undefined};}
  window.addEventListener("popstate",()=>navigate(fromHash(),false));
  window.addEventListener("hashchange",()=>navigate(fromHash(),false));
  main.classList.add("modern-ready");
  navigate(fromHash(),false);
}
if(typeof document!=="undefined") initModernUI();
if(typeof module!=="undefined")module.exports={parseRoute,resolveQuery,routes};
