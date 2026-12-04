"use strict";
(()=>{
 const install=document.getElementById("appInstall"),status=document.getElementById("appStatus"),update=document.getElementById("appUpdate");
 let deferred=null,reloading=false,registration=null;
 const standalone=()=>matchMedia("(display-mode: standalone)").matches||navigator.standalone===true;
 function connectivity(){status.textContent=(standalone()?"Installed app · ":"Browser app · ")+(navigator.onLine?"Online — source availability checked separately":"Offline — calculators only; live research unavailable");}
 addEventListener("online",connectivity);addEventListener("offline",connectivity);connectivity();
 addEventListener("beforeinstallprompt",e=>{e.preventDefault();deferred=e;install.textContent="Install app";install.hidden=false;});
 addEventListener("appinstalled",()=>{deferred=null;install.hidden=true;connectivity();});
 if(standalone())install.hidden=true;
 install.addEventListener("click",async()=>{if(deferred){const e=deferred;deferred=null;try{await e.prompt();await e.userChoice;}catch{}finally{install.textContent="Install instructions";}return;}document.getElementById("installHelp").hidden=false;});
 if("serviceWorker" in navigator&&isSecureContext){
 navigator.serviceWorker.register("./sw.js").then(reg=>{registration=reg;function offer(){if(reg.waiting&&navigator.serviceWorker.controller)update.hidden=false;}offer();reg.addEventListener("updatefound",()=>{const w=reg.installing;if(w)w.addEventListener("statechange",offer);});}).catch(()=>{status.textContent+=" · Offline setup unavailable";});
 update.addEventListener("click",()=>{if(registration?.waiting){reloading=true;registration.waiting.postMessage("ACTIVATE_UPDATE");}});
 navigator.serviceWorker.addEventListener("controllerchange",()=>{if(reloading)location.reload();});
 }
})();
