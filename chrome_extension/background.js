"use strict";
// A service-worker alarm checks neutral completion events while the popup is closed.
const COMPLETION_ALARM="tranyvid-completion";
let polling=false;
async function ensureAlarm(){
  if(!await chrome.alarms.get(COMPLETION_ALARM))
    await chrome.alarms.create(COMPLETION_ALARM,{periodInMinutes:0.5});
}
function completionNotification(event){
  const issues=Number(event.issues)||0;
  return {type:"basic",iconUrl:chrome.runtime.getURL("notification.png"),
    title:issues?"TranyVid — Zlecenie wymaga uwagi":"TranyVid — Pobieranie zakończone",
    message:"Gotowe: "+event.completed+" / "+event.selected+
      (event.previously_completed?" · wcześniej ukończone: "+event.previously_completed:"")+
      (issues?" · wymaga uwagi: "+issues:""),
    priority:0};
}
async function pollCompletion(){
  if(polling)return;
  polling=true;
  try{
    const {token}=await chrome.storage.local.get("token");
    if(!token||await chrome.notifications.getPermissionLevel()!=="granted")return;
    const headers={"X-TranyVid-Token":token,"Content-Type":"application/json"};
    const base="http://127.0.0.1:18745";
    const response=await fetch(base+"/completion-events",{headers,cache:"no-store"});
    if(!response.ok)return;
    const events=await response.json();
    if(!Array.isArray(events))return;
    const current=await chrome.notifications.getAll();
    for(const event of events){
      if(!event.done||!(/^[a-f0-9]{32}$/).test(event.id))continue;
      const id="tranyvid-"+event.id;
      // Stable IDs avoid duplicate visible alerts if a prior acknowledgment failed.
      if(!current[id])await chrome.notifications.create(id,completionNotification(event));
      const ack=await fetch(base+"/ack-completion",{method:"POST",headers,body:JSON.stringify({id:event.id})});
      if(!ack.ok)break;
    }
  }catch(e){/* Offline or notification unavailable; leave events pending for retry. */}
  finally{polling=false;}
}
chrome.runtime.onInstalled.addListener(()=>{
  chrome.action.setTitle({title:"TranyVid — Video Manager"});
  ensureAlarm().catch(()=>{});pollCompletion();
});
chrome.runtime.onStartup.addListener(()=>{ensureAlarm().catch(()=>{});pollCompletion();});
chrome.alarms.onAlarm.addListener(alarm=>{if(alarm.name===COMPLETION_ALARM)pollCompletion();});
chrome.runtime.onMessage.addListener(msg=>{if(msg?.type==="tranyvid-completion")pollCompletion();});
chrome.storage.onChanged.addListener((changes,area)=>{if(area==="local"&&changes.token)pollCompletion();});
ensureAlarm().catch(()=>{});
