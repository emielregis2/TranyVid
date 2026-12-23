const assert=require("node:assert/strict");
const {newQueueMetricsState,estimateQueueMetrics,formatQueueDuration}=require("../chrome_extension/queue_metrics.js");
const t=1000,state=newQueueMetricsState();
const live=[
{id:"a",status:"pobieranie",progress:50,bytes_downloaded:500e6,speed_bps:20e6,last_activity:t},
{id:"b",status:"pobieranie",progress:25,bytes_downloaded:250e6,speed_bps:10e6,last_activity:t},
{id:"c",status:"oczekuje"},
{id:"d",status:"oczekuje"}
];
let r=estimateQueueMetrics(live,{active:2,waiting:2,deferred:0},state,t);
assert.equal(r.speed,30e6);
assert.equal(r.remaining,3.25e9);
assert.equal(r.eta,109);
assert.equal(r.mode,"estimate");
r=estimateQueueMetrics(live,{active:2,waiting:2,deferred:0},state,t+60);
assert.equal(r.speed,0);assert.equal(r.eta,null);
r=estimateQueueMetrics([{id:"a",status:"konwersja"}],{active:1,waiting:0,deferred:0},state,t);
assert.equal(r.mode,"finalizing");
r=estimateQueueMetrics([],{active:0,waiting:0,deferred:0},state,t);
assert.equal(r.mode,"done");assert.equal(state.samples.size,0);
r=estimateQueueMetrics([{id:"a",status:"pobieranie",progress:0,bytes_downloaded:0,speed_bps:1e6,last_activity:t}],
 {active:1,waiting:5,deferred:0},state,t);
assert.equal(r.mode,"estimating");assert.equal(r.eta,null);
assert.equal(formatQueueDuration(3601),"1 godz. 0 min");
console.log("PASS: combined speed, queue ETA estimate, stale speeds, missing size, finalization and completion");
