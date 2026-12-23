/* Conservative queue estimate from existing byte counters and measured transfer speeds. */
function newQueueMetricsState(){
  return {samples:new Map(),smoothedSpeed:0};
}
function median(values){
  if(!values.length)return null;
  const sorted=[...values].sort((a,b)=>a-b),mid=Math.floor(sorted.length/2);
  return sorted.length%2?sorted[mid]:(sorted[mid-1]+sorted[mid])/2;
}
function estimateQueueMetrics(jobs,summary,state,now=Date.now()/1000){
  const outstanding=(Number(summary.active)||0)+(Number(summary.waiting)||0)+(Number(summary.deferred)||0);
  if(!outstanding){
    state.samples.clear();state.smoothedSpeed=0;
    return {speed:0,eta:null,remaining:null,mode:"done"};
  }
  const live=jobs.filter(j=>["analiza","pobieranie","konwersja","oczekuje","odroczono"].includes(j.status));
  // Estimate total from observed bytes and percentage. Keep recent samples only.
  for(const j of live){
    const p=Number(j.progress),bytes=Number(j.bytes_downloaded);
    if(j.status==="pobieranie"&&p>=2&&p<=99&&bytes>0&&Number.isFinite(bytes)){
      const size=bytes*100/p;
      if(Number.isFinite(size)&&size>=bytes){
        state.samples.delete(j.id);state.samples.set(j.id,size);
      }
    }
  }
  while(state.samples.size>30)state.samples.delete(state.samples.keys().next().value);
  const averageSize=median([...state.samples.values()]);
  // Stalled or stale speed measurements must not influence the estimate.
  const speed=live.reduce((sum,j)=>{
    const bps=Number(j.speed_bps),age=now-Number(j.last_activity);
    return sum+(j.status==="pobieranie"&&Number.isFinite(bps)&&bps>0&&age>=-5&&age<20?bps:0);
  },0);
  state.smoothedSpeed=speed>0?(state.smoothedSpeed>0?0.35*speed+0.65*state.smoothedSpeed:speed):0;
  let remaining=0,unknown=0,delays=0,finalizing=0;
  for(const j of live){
    if(j.status==="konwersja"){finalizing++;continue;}
    const size=state.samples.get(j.id)||averageSize;
    if(!size){unknown++;continue;}
    const downloaded=Math.max(0,Number(j.bytes_downloaded)||0);
    // Waiting/analysis may still need a full transfer; resume savings are not guaranteed.
    remaining+=j.status==="pobieranie"?Math.max(0,size-downloaded):size;
    if(j.status==="odroczono")delays=Math.max(delays,Math.max(0,(Number(j.next_attempt)||0)-now));
  }
  const missing=Math.max(0,outstanding-live.length);
  if(missing){
    if(averageSize)remaining+=missing*averageSize;
    else unknown+=missing;
  }
  if(unknown||!speed||!state.smoothedSpeed||remaining<=0){
    return {speed,eta:null,remaining:unknown?null:remaining,mode:finalizing===outstanding?"finalizing":speed?"estimating":"waiting"};
  }
  return {speed,eta:Math.ceil(Math.max(remaining/state.smoothedSpeed,delays)),remaining,mode:"estimate"};
}
function formatQueueDuration(seconds){
  if(!Number.isFinite(seconds)||seconds<0)return "—";
  const s=Math.max(1,Math.ceil(seconds)),h=Math.floor(s/3600),m=Math.floor((s%3600)/60);
  if(h)return h+" godz. "+m+" min";
  if(m)return m+" min "+(s%60)+" s";
  return s+" s";
}
if(typeof module!=="undefined"&&module.exports)module.exports={newQueueMetricsState,estimateQueueMetrics,formatQueueDuration};
