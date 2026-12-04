const routes = ["home","plan","stock","fund","trade","market","research","more","settings"] as const;
type Route = typeof routes[number];
type Destination = {route: Route; anchor?: string};
function parseRoute(value: string): Route {
  return (routes as readonly string[]).includes(value) ? value as Route : "home";
}
function resolveQuery(value: string): Destination | null {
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
function initModernUI(): void {
  const el = <T extends HTMLElement = HTMLElement>(id: string): T => {
    const node=document.getElementById(id);
    if(!node) throw new Error("Missing UI element: "+id);
    return node as T;
  };
  const drawer=el<HTMLDialogElement>("modernDrawer"), query=el<HTMLInputElement>("modernQuery"), feedback=el("queryFeedback");
  const main=el("modernMain"), menu=el<HTMLButtonElement>("modernMenu");
  let active: Route="home";
  function navigate(dest: Destination, push=true): void {
    active=dest.route;
    for(const route of routes) el(route==="home"?"modernHome":route==="more"?"modernMore":route==="settings"?"modernSettings":route).hidden=route!==active;
    el("modernGoal").hidden=active!=="plan";
    el("modernFooter").hidden=active==="home";
    el("modernTitle").textContent=({home:"",plan:"House fund plan",stock:"Stock valuation",fund:"Fund research",trade:"Paper trading",market:"Market feed",research:"Research lab",more:"Explore",settings:"Settings"} as Record<Route,string>)[active];
    el("modernTitle").hidden=active==="home";
    for(const b of document.querySelectorAll<HTMLElement>("[data-modern-route]")) {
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
    const selectedGroup=active==="research"?target?.closest<HTMLDetailsElement>(".research-group"):null;
    el("researchLanding").hidden=Boolean(selectedGroup);
    el("researchBack").hidden=!selectedGroup;
    for(const group of document.querySelectorAll<HTMLDetailsElement>("#research .research-group")){
      group.hidden=group!==selectedGroup;
      group.open=group===selectedGroup;
    }
    if(active==="research"&&selectedGroup){
      el("modernTitle").textContent=selectedGroup.querySelector("summary")?.textContent||"Research";
      if(dest.anchor==="orchestratorRead")el<HTMLButtonElement>("orchestratorRead").click();
      if(dest.anchor==="navAgentRead")el<HTMLButtonElement>("navAgentRead").click();
      if(dest.anchor==="agentRead")el<HTMLButtonElement>("agentRead").click();
      if(dest.anchor==="dailyRead")el<HTMLButtonElement>("dailyRead").click();
    }else if(active==="research"){el("modernTitle").textContent="Discover";el<HTMLButtonElement>("researchRefresh").click();}
    if(target&&!selectedGroup)requestAnimationFrame(()=>{target.scrollIntoView({block:"center"});});

  }
  document.addEventListener("click",e=>{
    const node=(e.target as Element | null)?.closest<HTMLElement>("[data-modern-route]");
    if(node){navigate({route:parseRoute(node.dataset.modernRoute||""),anchor:node.dataset.anchor});}
  });
  menu.addEventListener("click",()=>{drawer.showModal();menu.setAttribute("aria-expanded","true");});
  el("modernClose").addEventListener("click",()=>drawer.close());
  drawer.addEventListener("close",()=>{menu.setAttribute("aria-expanded","false");});
  drawer.addEventListener("click",e=>{if(e.target===drawer){const r=drawer.getBoundingClientRect();if(e.clientX>r.right||e.clientX<r.left||e.clientY<r.top||e.clientY>r.bottom)drawer.close();}});
  el<HTMLFormElement>("modernSearch").addEventListener("submit",e=>{
    e.preventDefault();const dest=resolveQuery(query.value);
    if(dest){feedback.textContent="Opening matching research tool.";navigate(dest);}
    else feedback.textContent="Try house plan, mutual fund NAV, company research, filings or reports. This is a tool search, not an AI chat.";
  });
  el("modernFocusSearch").addEventListener("click",()=>{navigate({route:"home"});query.focus();});
  el("modernQuick").addEventListener("click",()=>navigate({route:"more"}));
  function fromHash(): Destination{const [route,anchor]=location.hash.slice(1).split("/");return {route:parseRoute(route),anchor:route==="research"&&anchor&&document.getElementById(anchor)?.closest("#research .research-group")?anchor:undefined};}
  window.addEventListener("popstate",()=>navigate(fromHash(),false));
  window.addEventListener("hashchange",()=>navigate(fromHash(),false));
  main.classList.add("modern-ready");
  navigate(fromHash(),false);
}
if(typeof document!=="undefined") initModernUI();
export {parseRoute,resolveQuery,routes};
