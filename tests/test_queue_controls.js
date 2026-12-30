// Regression: summary displays persistent pause and skipped count, without mixing queue totals.
const fs=require("node:fs"),vm=require("node:vm"),assert=require("node:assert/strict"),path=require("node:path");
const js=fs.readFileSync(path.join(__dirname,"../chrome_extension/popup.js"),"utf8");
const html=fs.readFileSync(path.join(__dirname,"../chrome_extension/popup.html"),"utf8");
for(const id of ["pauseQueue","pauseStatus","queueSkipped","folderChange"])assert(html.includes('id="'+id+'"'));
const elements={};
const $=id=>elements[id]??=({textContent:"",classList:{toggle(){}},disabled:false});
const ctx={$,online:true,pausingQueue:false,lastSummary:null,displayedJobs:[],
  queueMetricsState:{},updateResetUI(){},updateRedownloadUI(){},renderBatch(){},
  localTime:()=>"14:00",estimateQueueMetrics:()=>({speed:0,eta:null,mode:"waiting"})};
vm.createContext(ctx);
vm.runInContext(js.slice(js.indexOf("function updatePauseUI()"),js.indexOf("function updateResetUI()")),ctx);
vm.runInContext(js.slice(js.indexOf("function renderSummary(s)"),js.indexOf("const jobActionsBusy")),ctx);
const base={total:10,completed:3,active:0,waiting:6,deferred:1,errors:0,canceled:0,
  skipped_completed:17,pause_supported:true,paused:true,last_completed:null,unknown_completed:0};
ctx.renderSummary(base);
assert.equal($("queueTitle").textContent,"Kolejka wstrzymana");
assert.equal($("queueSkipped").textContent,17);
assert.equal($("queueCompleted").textContent,"3 / 10 gotowe");
assert.equal($("pauseQueue").textContent,"Wznów pobieranie");
assert.equal($("queueEta").textContent,"Wstrzymano");
ctx.renderSummary({...base,active:1,waiting:5});
assert.equal($("queueTitle").textContent,"Wstrzymywanie kolejki");
assert($("pauseStatus").textContent.includes("1"));
ctx.renderSummary({...base,paused:false});
assert.equal($("pauseQueue").textContent,"Wstrzymaj pobieranie");
assert.equal($("queueTitle").textContent,"Pobieranie w toku");
ctx.renderSummary({...base,pause_supported:false,paused:false,skipped_completed:undefined});
assert.equal($("pauseQueue").disabled,true);
assert.equal($("queueSkipped").textContent,"—");
ctx.renderSummary({...base,paused:false,disk_blocked:7});
assert.equal($("queueTitle").textContent,"Oczekiwanie na miejsce");
assert.equal($("queueEta").textContent,"Brak miejsca");
assert($("diskBlocked").textContent.includes("7"));
ctx.renderSummary({...base,paused:true,disk_blocked:7});
assert.equal($("queueEta").textContent,"Wstrzymano");
console.log("PASS: queue controls, paused ETA, independent skipped counter, disk wait, older backend fallback");
