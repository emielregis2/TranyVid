"use strict";
const $=id=>document.getElementById(id);
let token="", online=false, candidates=[], cfg=null, sourceTab=null, scanSequence=0, analyzing=false;
const selectedCandidates=()=>candidates.filter(v=>v.checked);
let folderDirty=false,speedDirty=false,folderSaving=false,speedSaving=false,refreshing=false,connecting=false,enqueueing=false,settingsGeneration=0;
let pickerOperation="",recentSignature="",folderError="";
let bootstrapTask=null,lastNativeAttempt=0;
const initialTab=Number(new URL(location.href).searchParams.get("sourceTab"))||null;
const locals=chrome.storage.local;
function msg(value,error=false){$("message").textContent=value;$("message").classList.toggle("error",error);}
function valid(url){try{const u=new URL(url);return /^https?:$/.test(u.protocol)&&!u.username&&!u.password;}catch{return false;}}
function node(tag,text,cls){const el=document.createElement(tag);if(text!==undefined)el.textContent=text;if(cls)el.className=cls;return el;}
async function api(path,body){
  const res=await fetch("http://127.0.0.1:18745"+path,{method:body===undefined?"GET":"POST",headers:{"X-TranyVid-Token":token,"Content-Type":"application/json"},body:body===undefined?undefined:JSON.stringify(body),cache:"no-store"});
  const data=await res.json();if(!res.ok)throw Error(data.error||"Błąd połączenia");return data;
}
function setOnline(value){
  online=value;$("connection").textContent=value?"Połączony":"Offline";$("connection").classList.toggle("online",value);$("connectPanel").hidden=value;syncSelection();updateFolderUI();updateResetUI();updateRedownloadUI();updatePauseUI();
}
function updateFolderUI(){
  const picker=cfg?.picker, picking=picker?.state==="open", current=cfg?.folder||"—";
  $("folder").disabled=!online||folderSaving||picking;
  $("saveFolder").disabled=!online||folderSaving||picking;
  $("pickFolder").disabled=!online||folderSaving||picking;
  $("recent").disabled=!online||folderSaving||picking;
  $("saveSpeed").disabled=!online||speedSaving;
  const disk=cfg?.disk, panel=$("diskPanel");
  panel.hidden=!online||!disk;
  $("diskReserveLabel").hidden=!disk;
  $("diskReserve").disabled=!online||speedSaving||!disk;
  if(!panel.hidden){
    const gib=n=>(n/1073741824).toLocaleString("pl-PL",{maximumFractionDigits:1})+" GiB";
    $("diskFree").textContent=disk.free_bytes==null?"Niedostępny":gib(disk.free_bytes);
    $("diskUsage").max=disk.total_bytes||1;
    $("diskUsage").value=disk.free_bytes==null?0:Math.max(0,disk.total_bytes-disk.free_bytes);
    $("diskReserveInfo").textContent="Rezerwa: "+gib(disk.reserve_bytes)+(disk.available?"":" · Oczekiwanie na miejsce");
    panel.classList.toggle("low",!disk.available);
  }
  $("savedFolder").textContent="Zapisany: "+current;
  $("savedFolder").title=current;
  const change=cfg?.last_folder_change, box=$("folderChange");
  box.hidden=!change||change.folder!==cfg?.folder;
  if(!box.hidden){
    const parts=["Przekierowano: "+change.moved,"W poprzednim katalogu: "+change.protected];
    if(change.conflicts)parts.push("Konflikty (pozostały w poprzednim): "+change.conflicts);
    box.textContent=parts.join(" · ");
  }
  let label="",style="";
  if(picking){label="Wybieranie folderu w oknie Windows…";style="pending";}
  else if(folderSaving){label="Zapisywanie katalogu…";style="pending";}
  else if(folderError){label=folderError;style="error";}
  else if(folderDirty){label="Enter lub Zapisz — brakujący katalog zostanie utworzony";style="pending";}
  else if(picker?.state==="error"){label=picker.message;style="error";}
  else if(online){label="✓ Aktywny katalog zapisany";style="success";}
  else {label="Silnik offline";style="pending";}
  $("folderStatus").textContent=label;$("folderStatus").className="folderStatus "+style;
}
function renderSettings(data,{forceFolder=false,forceSpeed=false}={}){
  const picker=data.picker;
  if(picker?.state==="saved"&&picker.operation!==pickerOperation){
    forceFolder=true;
    pickerOperation=picker.operation;
  }
  cfg=data;
  if(forceFolder||!folderDirty){$("folder").value=data.folder;folderDirty=false;folderError="";}
  if(forceSpeed||!speedDirty){$("segments").value=data.segments;$("parallel").value=data.parallel;$("diskReserve").value=data.disk_reserve_gib??5;speedDirty=false;}
  const signature=JSON.stringify(data.recent||[]);
  if(signature!==recentSignature){
    recentSignature=signature;
    $("recent").replaceChildren(new Option("Ostatnie katalogi…",""));
    for(const path of data.recent||[])$("recent").append(new Option(path,path));
  }
  updateFolderUI();syncSelection();
}
async function connect(quiet=false){
  if(connecting||!token)return;
  connecting=true;
  try{
    const data=await api("/settings");renderSettings(data);setOnline(true);
    if(!quiet)msg("Połączono z lokalnym silnikiem.");
    await refreshJobs();
  }catch(e){setOnline(false);if(!quiet)msg("Silnik niedostępny. Uruchom start.bat i sprawdź token.",true);}
  finally{connecting=false;}
}
async function ensureBackend(quiet=false){
  if(bootstrapTask)return bootstrapTask;
  bootstrapTask=(async()=>{
    if(token)await connect(true);
    if(online)return true;
    if(Date.now()-lastNativeAttempt<15000)return false;
    lastNativeAttempt=Date.now();
    $("connection").textContent="Uruchamianie…";
    $("autoConnect").disabled=true;
    if(!quiet)msg("Uruchamianie lokalnego silnika…");
    try{
      const data=await chrome.runtime.sendNativeMessage("com.tranyvid.host",{action:"ensure"});
      if(!data?.ok||!/^[a-f0-9]{64}$/.test(data.token||""))
        throw Error(data?.error||"Brak odpowiedzi lokalnego komponentu");
      token=data.token;
      $("token").value=token;
      await locals.set({token});
      await connect(true);
      if(!online)throw Error("Silnik niedostępny po uruchomieniu.");
      if(!quiet)msg(data.started?"Silnik uruchomiony automatycznie.":"Połączono z lokalnym silnikiem.");
      return true;
    }catch(e){
      setOnline(false);
      if(!quiet)msg("Automatyczne uruchomienie niedostępne. Jednorazowo uruchom register_native.bat lub połącz ręcznie.",true);
      return false;
    }finally{$("autoConnect").disabled=false;}
  })();
  try{return await bootstrapTask;}finally{bootstrapTask=null;}
}
async function refreshSettings(){
  if(refreshing||folderSaving||speedSaving)return;
  if(!online){await ensureBackend(true);return;}
  refreshing=true;
  const generation=settingsGeneration;
  try{const data=await api("/settings");if(generation===settingsGeneration&&!folderSaving&&!speedSaving)renderSettings(data);}
  catch(e){setOnline(false);}
  finally{refreshing=false;}
}
async function saveFolder(){
  if(!online||folderSaving||cfg?.picker?.state==="open")return false;
  folderSaving=true;folderError="";settingsGeneration++;updateFolderUI();syncSelection();
  try{
    const saved=await api("/settings",{folder:$("folder").value});
    renderSettings(saved,{forceFolder:true});
    msg(saved.folder_created?"Utworzono i zapisano katalog docelowy.":"Aktywny katalog zapisany. Nierozpoczęte zadania przekierowano; rozpoczęte zachowują swój katalog.");await refreshJobs();return true;
  }catch(e){folderDirty=true;folderError=e.message;msg(e.message,true);return false;}
  finally{folderSaving=false;settingsGeneration++;updateFolderUI();syncSelection();}
}
async function saveSpeed(){
  if(!online||speedSaving)return;
  speedSaving=true;settingsGeneration++;updateFolderUI();
  try{
    const payload={segments:Number($("segments").value),parallel:Number($("parallel").value)};
    if(cfg?.disk){
      const reserve=Number($("diskReserve").value);
      if(!Number.isInteger(reserve)||reserve<1||reserve>100)throw Error("Rezerwa dysku musi wynosić od 1 do 100 GiB.");
      payload.disk_reserve_gib=reserve;
    }
    renderSettings(await api("/settings",payload),{forceSpeed:true});msg("Ustawienia wydajności i rezerwy zapisane.");
  }
  catch(e){msg(e.message,true);}
  finally{speedSaving=false;settingsGeneration++;updateFolderUI();}
}
function syncSelection(){
  const n=selectedCandidates().length;
  $("selectedCount").textContent=n+" / "+candidates.length;
  $("download").disabled=!online||!n||enqueueing||folderSaving||cfg?.picker?.state==="open";
  $("inspect").disabled=!online||!n||analyzing;
}
function renderCandidates(){
  const list=$("videos");list.replaceChildren();
  candidates.forEach(v=>{
    const label=node("label",undefined,"video");
    const cb=node("input");cb.type="checkbox";cb.checked=v.checked;
    cb.addEventListener("change",()=>{v.checked=cb.checked;syncSelection();});
    const details=node("div",undefined,"details");
    details.append(node("span",v.title||"Film","name"));
    const metadata=[v.main?"Główny":"Powiązany",v.duration||"",v.quality||v.labelQuality||"",new URL(v.urls[0]).hostname].filter(Boolean).join(" · ");
    details.append(node("small",metadata));
    if(v.error)details.append(node("small",v.error,"candidateError"));
    label.append(cb);
    if($("showThumbnails").checked){
      const cover=node("div",undefined,"thumbnailFrame");cover.setAttribute("aria-label","Miniatura filmu");
      const placeholder=()=>{cover.replaceChildren(node("span","▶","thumbnailFallback"));cover.title="Brak dostępnej miniatury";};
      if(v.thumbnail&&valid(v.thumbnail)){
        const img=node("img");img.className="thumbnail";img.alt="";img.loading="lazy";img.referrerPolicy="no-referrer";img.src=v.thumbnail;
        img.addEventListener("error",placeholder,{once:true});cover.append(img);
      }else placeholder();
      label.append(cover);
    }
    label.append(details);list.append(label);
  });syncSelection();
}
async function scan(){
  $("scan").disabled=true;$("scanStatus").textContent="Analiza aktywnej karty…";
  try{
    const tab=initialTab?await chrome.tabs.get(initialTab):(await chrome.tabs.query({active:true,currentWindow:true}))[0];
    if(!tab?.id)throw Error("Brak karty źródłowej");
    sourceTab=tab.id;
    const [res]=await chrome.scripting.executeScript({target:{tabId:tab.id},func:discoverPage});
    const old=new Map(candidates.map(v=>[v.urls[0],v]));
    const result=res.result||{items:[],skippedVariants:0};
    const items=Array.isArray(result)?result:result.items||[];
    candidates=items.map(v=>{
      const prev=old.get(v.urls[0]);
      return {...v,checked:prev?prev.checked:true,quality:prev?.quality,error:prev?.error};
    });
    scanSequence++;renderCandidates();
    const related=candidates.filter(v=>!v.main).length;
    const skipped=Number(result.skippedVariants||0);
    $("scanStatus").textContent="Wykryto: "+(candidates.length-related)+" głównych, "+related+" powiązanych."+
      (skipped?" Pominięto "+skipped+" linków do wariantów jakości.":"");
  }catch(e){$("scanStatus").textContent="Nie można analizować tej karty. Dodaj adres ręcznie.";}
  finally{$("scan").disabled=false;}
}
let displayedJobs=[],jobsRefreshing=false,resettingCounter=false,pausingQueue=false,queueGeneration=0,lastSummary=null;
function updatePauseUI(){
  const button=$("pauseQueue"),s=lastSummary;
  const paused=!!s?.paused;
  button.disabled=!online||pausingQueue||!s?.pause_supported;
  button.textContent=pausingQueue?"Zapisywanie…":paused?"Wznów pobieranie":"Wstrzymaj pobieranie";
  button.classList.toggle("resume",paused);
  $("pauseStatus").textContent=paused?(s.active?"Pauza — kończenie aktywnych transferów: "+s.active:"Kolejka wstrzymana"):"";
}
function updateResetUI(){
  const button=$("resetCounter");
  button.disabled=!online||resettingCounter||!lastSummary?.counter_reset_supported||!(lastSummary?.completed||lastSummary?.skipped_completed);
  button.textContent=resettingCounter?"Zerowanie…":"Resetuj licznik";
  button.title=online&&lastSummary&&!lastSummary.counter_reset_supported?"Wymagany nowy silnik TranyVid":"Wyzeruj liczniki gotowych i pominiętych, zachowując pliki i kolejkę";
}
function localTime(epoch){
  if(!epoch)return "";
  const d=new Date(epoch*1000),now=new Date();
  const clock=d.toLocaleTimeString("pl-PL",{hour:"2-digit",minute:"2-digit",second:"2-digit"});
  return d.toDateString()===now.toDateString()?clock:d.toLocaleDateString("pl-PL")+" "+clock;
}
const queueMetricsState=newQueueMetricsState();
let lastNotifiedBatch="";
function batchText(b){
  const summary="Wybrano: "+b.selected+" · Dodano: "+b.added+" · Pominięto: "+b.skipped;
  const reasons=[];
  if(b.skipped_completed)reasons.push("Już ukończone: "+b.skipped_completed);
  if(b.skipped_queued)reasons.push("Już w kolejce: "+b.skipped_queued);
  if(b.skipped_failed)reasons.push("Błędy/anulowane: "+b.skipped_failed);
  if(b.skipped_invalid)reasons.push("Nieprawidłowe: "+b.skipped_invalid);
  if(b.redownloaded)reasons.push("Ponowne pobrania: "+b.redownloaded);
  if(b.restored)reasons.push("Brakujący plik: "+b.restored);
  return [summary,reasons.join(" · ")];
}
function renderBatch(b){
  const box=$("lastBatch");
  box.hidden=!b||!Number.isInteger(b.selected);
  box.replaceChildren();
  if(box.hidden)return;
  const [summary,details]=batchText(b);
  box.append(node("small","Ostatnie zlecenie · "+localTime(b.at),"muted"),node("strong",summary));
  if(details)box.append(node("small",details));
  if(b.completion){
    const c=b.completion;
    const status=c.done?(c.issues?"Zlecenie zakończone — wymaga uwagi: "+c.issues:"Zlecenie zakończone"):
      "Zlecenie w toku · pozostało: "+c.pending;
    box.append(node("strong",status+" · Gotowe: "+c.completed+" / "+c.selected));
    if(c.done&&lastNotifiedBatch!==c.id){
      lastNotifiedBatch=c.id;
      chrome.runtime.sendMessage({type:"tranyvid-completion"}).catch(()=>{});
    }
  }
}
function updateRedownloadUI(){
  const cb=$("redownload");
  cb.disabled=!online||!lastSummary?.redownload_supported;
  if(cb.disabled)cb.checked=false;
}
function renderSummary(s){
  lastSummary=s;updateResetUI();updateRedownloadUI();updatePauseUI();renderBatch(s.last_enqueue);
  const active=s.active+s.waiting,deferred=s.deferred;
  let title="Kolejka pusta";
  if(s.total){
    if(active)title="Pobieranie w toku";
    else if(deferred)title="Oczekiwanie na ponowienie";
    else if(s.errors)title="Kolejka zakończona z błędami";
    else if(s.canceled)title="Kolejka zakończona";
    else title="Pobieranie zakończone";
  }
  const blocked=Number(s.disk_blocked)||0;
  if(blocked&&!s.active&&blocked>=s.waiting+s.deferred)title="Oczekiwanie na miejsce";
  if(s.paused)title=s.active?"Wstrzymywanie kolejki":"Kolejka wstrzymana";
  $("diskBlocked").hidden=!blocked;
  $("diskBlocked").textContent=blocked?"Brak miejsca: "+blocked+" zadań. Wznowienie automatyczne po zwolnieniu miejsca.":"";
  $("queueTitle").textContent=title;
  $("queueTitle").classList.toggle("success",s.total>0&&!active&&!deferred&&!s.errors&&!s.paused);
  $("queueCompleted").textContent=s.completed+" / "+s.total+" gotowe";
  $("queueProgress").max=Math.max(1,s.total);$("queueProgress").value=s.completed;
  for(const [id,key] of [["queueActive","active"],["queueWaiting","waiting"],["queueDeferred","deferred"],["queueErrors","errors"],["queueCanceled","canceled"]])
    $(id).textContent=s[key];
  $("queueSkipped").textContent=s.skipped_completed??"—";
  const metric=estimateQueueMetrics(displayedJobs,s,queueMetricsState);
  $("queueSpeed").textContent=metric.speed>=1e6?(metric.speed/1e6).toLocaleString("pl-PL",{minimumFractionDigits:1,maximumFractionDigits:1})+" MB/s":
    (metric.speed/1000).toLocaleString("pl-PL",{maximumFractionDigits:0})+" KB/s";
  $("queueEta").textContent=metric.eta!==null?"~ "+formatQueueDuration(metric.eta):metric.mode==="done"?"—":metric.mode==="finalizing"?"Finalizacja":"Obliczanie…";
  $("queueEtaNote").textContent=metric.eta!==null?"Przewidywany koniec: ok. "+localTime(Date.now()/1000+metric.eta)+" · szacunek rozmiarów i stałej prędkości":
    metric.mode==="waiting"?"Brak aktywnego transferu — oczekiwanie na dane.":metric.mode==="estimating"?"Szacunek pojawi się po zebraniu danych o rozmiarze.":"";
  if(blocked){
    $("queueEta").textContent="Brak miejsca";
    $("queueEtaNote").textContent="Szacunek całej kolejki niedostępny do odblokowania zadań.";
  }
  if(s.paused){
    $("queueEta").textContent="Wstrzymano";
    $("queueEtaNote").textContent=s.active?"Aktywne transfery kończą się bezpiecznie. Nowe nie są uruchamiane.":"Wznów kolejkę, aby kontynuować pobieranie.";
  }
  $("queueLast").textContent=s.last_completed?"Ostatnie zakończenie: "+localTime(s.last_completed)+(s.unknown_completed?" · starsze bez zapisanej godziny":""):
    (s.unknown_completed?"Godzina zakończenia starszych zadań nie została zapisana.":"Ostatnie zakończenie: —");
}
const jobActionsBusy=new Set();
function renderJobs(){
  const list=$("jobs"),scroll=list.scrollTop,filter=$("jobFilter").value;
  list.replaceChildren();
  const activeStatuses=["analiza","pobieranie","konwersja","oczekuje","odroczono"];
  const items=displayedJobs.filter(j=>j.status!=="gotowe"&&(
    (filter==="all"&&(activeStatuses.includes(j.status)||j.status==="błąd"))||
    (filter==="active"&&activeStatuses.includes(j.status))||
    (filter==="error"&&["błąd","anulowano"].includes(j.status))));
  if(!items.length)list.append(node("p",filter==="all"?"Nie ma zadań do wykonania.":"Brak zadań w tym widoku.","muted"));
  for(const j of items){
    const item=node("div",undefined,"job");
    if(j.status==="błąd")item.classList.add("jobFailed");
    const heading=node("div",undefined,"heading");
    const badge=node("small",j.disk_wait?"Brak miejsca":j.status,"jobStatus "+(j.disk_wait||j.status==="odroczono"?"deferred":j.status==="błąd"?"failed":""));
    heading.append(node("span",j.title||"Film","name"),badge);
    const p=node("progress");p.max=100;p.value=j.progress;
    let detail=j.detail||"";
    if(j.status==="pobieranie"){
      if(j.bytes_downloaded)detail=(detail?detail+" · ":"")+(j.bytes_downloaded/1048576).toFixed(1)+" MiB";
      if(j.effective_segments)detail+=" · "+j.effective_segments+" seg.";
      const age=j.last_activity?Math.max(0,Math.floor(Date.now()/1000-j.last_activity)):null;
      if(age!==null&&age>=15)detail+=" · brak przyrostu "+age+" s";
    }
    const meta=node("small",detail);
    const folder=node("small",j.result||j.folder);
    item.append(heading,p,meta);
    if(j.selected_height){
      let available=[];try{available=JSON.parse(j.available_heights||"[]");}catch{}
      const quality="Wybrano: "+j.selected_height+"p · "+(j.selected_format||"MP4")+(available.length?" · dostępne: "+available.map(h=>h+"p").join(", "):"");
      item.append(node("small",quality,"jobQuality"));
    }
    if(j.status==="odroczono")item.append(node("small","Ponowienie nie wcześniej niż: "+localTime(j.next_attempt),"jobTime deferred"));
    else if(j.status==="błąd"||j.status==="anulowano"){if(j.finished_at)item.append(node("small","Zakończono: "+localTime(j.finished_at),"jobTime"));}
    else if(j.started_at)item.append(node("small","Rozpoczęto: "+localTime(j.started_at)+(j.attempts?" · próba "+j.attempts:""),"jobTime"));
    item.append(folder);
    {
      const retry=["błąd","anulowano"].includes(j.status);
      const actions=node("div",undefined,"jobActions");
      async function act(action){
        if(jobActionsBusy.has(j.id))return;
        jobActionsBusy.add(j.id);
        try{await api("/job",{id:j.id,action});await refreshJobs();}
        catch(e){msg(e.message,true);}
        finally{jobActionsBusy.delete(j.id);}
      }
      const b=node("button",retry?"Ponów od początku":"Anuluj",retry?"retryButton":"ghost");
      b.onclick=(event)=>{event?.stopPropagation();return act(retry?"restart":"cancel");};
      actions.append(b);
      if(retry){
        const forget=node("button","Zapomnij","ghost forgetButton");
        forget.onclick=(event)=>{event?.stopPropagation();return act("forget");};
        actions.append(forget);
      }
      if(j.status==="błąd"){item.onclick=()=>act("restart");item.title="Kliknij, aby ponowić od początku";}
      item.append(actions);
    }
    list.append(item);
  }
  list.scrollTop=scroll;
}
async function refreshJobs(){
  if(!online||jobsRefreshing||resettingCounter||pausingQueue)return;
  jobsRefreshing=true;
  const generation=queueGeneration;
  try{
    const [items,summary]=await Promise.all([api("/jobs"),api("/queue-summary")]);
    if(generation!==queueGeneration)return;
    displayedJobs=items;renderSummary(summary);renderJobs();
  }catch(e){if(generation===queueGeneration){setOnline(false);msg("Utracono połączenie z silnikiem.",true);}}
  finally{jobsRefreshing=false;}
}
$("resetCounter").onclick=async()=>{
  if(!online||resettingCounter||!lastSummary?.counter_reset_supported||!(lastSummary?.completed||lastSummary?.skipped_completed))return;
  if(!window.confirm("Wyzerować liczniki zakończonych i pominiętych? Pliki, historia, błędy i bieżące zadania pozostaną bez zmian."))return;
  resettingCounter=true;queueGeneration++;updateResetUI();
  try{
    renderSummary(await api("/reset-counter",{}));
    msg("Liczniki zakończonych i pominiętych zostały zresetowane.");
  }catch(e){msg(e.message,true);}
  finally{resettingCounter=false;updateResetUI();await refreshJobs();}
};
$("pauseQueue").onclick=async()=>{
  if(!online||pausingQueue||!lastSummary?.pause_supported)return;
  const paused=!lastSummary.paused;
  pausingQueue=true;queueGeneration++;updatePauseUI();
  try{
    renderSummary(await api("/queue-pause",{paused}));
    msg(paused?"Nie uruchamiam nowych pobrań. Aktywne transfery bezpiecznie się zakończą.":"Pobieranie wznowione.");
  }catch(e){msg(e.message,true);}
  finally{pausingQueue=false;updatePauseUI();await refreshJobs();}
};
$("jobFilter").onchange=renderJobs;
$("connect").onclick=async()=>{token=$("token").value.trim();await locals.set({token});await connect();};
$("autoConnect").onclick=async()=>{lastNativeAttempt=0;await ensureBackend();};
$("saveFolder").onclick=saveFolder;
$("folder").oninput=()=>{folderError="";folderDirty=$("folder").value!==cfg?.folder;updateFolderUI();};
$("folder").onkeydown=e=>{if(e.key==="Enter"){e.preventDefault();saveFolder();}};
$("pickFolder").onclick=async()=>{
  settingsGeneration++;
  try{renderSettings(await api("/pick-folder",{}));msg("Katalog zapisze się automatycznie po zatwierdzeniu okna wyboru.");}
  catch(e){msg(e.message,true);}
  finally{settingsGeneration++;}
};
$("segments").onchange=$("parallel").onchange=$("diskReserve").oninput=()=>{speedDirty=true;};
$("saveSpeed").onclick=saveSpeed;
$("recent").onchange=async()=>{const selected=$("recent").value;if(selected){$("folder").value=selected;folderDirty=true;await saveFolder();$("recent").value="";}};
$("scan").onclick=scan;$("refresh").onclick=refreshJobs;
$("showThumbnails").onchange=()=>{locals.set({showThumbnails:$("showThumbnails").checked});renderCandidates();};
$("openPanel").onclick=async()=>{if(!sourceTab){msg("Najpierw przeskanuj kartę.",true);return;}await chrome.tabs.create({url:chrome.runtime.getURL("popup.html?sourceTab="+sourceTab)});};
$("inspect").onclick=async()=>{
  if(analyzing||!online)return;
  analyzing=true;syncSelection();
  const version=scanSequence;
  const targets=selectedCandidates();let done=0;
  let cursor=0;
  async function worker(){
    while(cursor<targets.length&&version===scanSequence){
      const v=targets[cursor++];
      try{const info=await api("/inspect",{urls:v.urls});v.quality=info.height+"p · "+info.format;v.error="";}
      catch(e){v.error=e.message;v.quality="";}
      if(version===scanSequence){done++;$("scanStatus").textContent="Sprawdzono jakość: "+done+" / "+targets.length;renderCandidates();}
    }
  }
  try{await Promise.all(Array.from({length:Math.min(3,targets.length)},worker));}
  finally{analyzing=false;syncSelection();}
};
$("selectAll").onclick=()=>{candidates.forEach(v=>v.checked=true);renderCandidates();};
$("selectNone").onclick=()=>{candidates.forEach(v=>v.checked=false);renderCandidates();};
$("add").onclick=()=>{const url=$("manual").value.trim();if(!valid(url))return msg("Nieprawidłowy adres HTTP(S).",true);if(candidates.some(v=>v.urls.includes(url)))return msg("Adres jest już na liście.");if(candidates.length>=50)return msg("Limit 50 filmów.",true);candidates.push({urls:[url],title:"",main:false,checked:true});$("manual").value="";renderCandidates();};
$("download").onclick=async()=>{
  if(!online||enqueueing)return;
  enqueueing=true;syncSelection();
  try{
    if(folderDirty&&!await saveFolder())return;
    const displayed=cfg?.folder;
    const fresh=await api("/settings");
    renderSettings(fresh);
    if(fresh.folder!==displayed){msg("Aktywny katalog został zmieniony. Sprawdź ścieżkę i ponownie kliknij Dodaj do kolejki.",true);return;}
    if(fresh.picker?.state==="open"){msg("Najpierw zakończ wybór katalogu.",true);return;}
    const items=selectedCandidates().map(({title,urls})=>({title,urls}));
    const data=await api("/enqueue",{expected_folder:fresh.folder,items,redownload:$("redownload").checked});
    $("redownload").checked=false;
    queueGeneration++;
    renderBatch(data);
    chrome.runtime.sendMessage({type:"tranyvid-completion"}).catch(()=>{});
    msg("Dodano: "+data.added+", pominięto: "+data.skipped+" · "+data.folder);
    await refreshJobs();
  }catch(e){msg(e.message,true);await refreshSettings();}
  finally{enqueueing=false;syncSelection();}
};
(async()=>{const saved=await locals.get(["token","showThumbnails","thumbnailPreferenceVersion"]);token=saved.token||"";$("token").value=token;
  // Enable previews on first run after this requested update; later user opt-outs remain saved.
  const show=saved.thumbnailPreferenceVersion===2?saved.showThumbnails!==false:true;
  $("showThumbnails").checked=show;
  if(saved.thumbnailPreferenceVersion!==2)await locals.set({showThumbnails:true,thumbnailPreferenceVersion:2});if(initialTab){document.body.classList.add("expanded");$("openPanel").hidden=true;}
  await Promise.all([ensureBackend(),scan()]);setInterval(refreshJobs,2200);setInterval(refreshSettings,1200);})();
