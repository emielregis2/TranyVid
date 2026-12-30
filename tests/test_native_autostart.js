// UI startup regression: only use native messaging when HTTP is unavailable.
const fs=require("node:fs"),vm=require("node:vm"),assert=require("node:assert/strict"),path=require("node:path");
const js=fs.readFileSync(path.join(__dirname,"../chrome_extension/popup.js"),"utf8");
const manifest=JSON.parse(fs.readFileSync(path.join(__dirname,"../chrome_extension/manifest.json"),"utf8"));
assert(manifest.permissions.includes("nativeMessaging"));
const source=js.slice(js.indexOf("async function ensureBackend("),js.indexOf("async function refreshSettings("));
function context({initialToken="",running=false,nativeFailure=false}={}){
  const elements={},calls={native:0,stored:0,connect:0};
  const ctx={bootstrapTask:null,lastNativeAttempt:0,token:initialToken,online:false,calls,
    $:id=>elements[id]??={disabled:false,value:"",textContent:""},
    msg:()=>{},setOnline:v=>{ctx.online=v;},
    connect:async()=>{calls.connect++;ctx.online=running&&ctx.token==="b".repeat(64);},
    locals:{set:async value=>{calls.stored++;assert.equal(value.token,"b".repeat(64));}},
    chrome:{runtime:{sendNativeMessage:async(name,msg)=>{
      calls.native++;assert.equal(name,"com.tranyvid.host");assert.equal(msg.action,"ensure");
      if(nativeFailure)throw Error("not registered");
      running=true;return {ok:true,token:"b".repeat(64),started:true};
    }}}
  };
  vm.createContext(ctx);vm.runInContext(source,ctx);return ctx;
}
(async()=>{
  const existing=context({initialToken:"b".repeat(64),running:true});
  assert.equal(await existing.ensureBackend(),true);assert.equal(existing.calls.native,0);
  const fresh=context();
  assert.deepEqual(await Promise.all([fresh.ensureBackend(),fresh.ensureBackend()]),[true,true]);
  assert.equal(fresh.calls.native,1);assert.equal(fresh.calls.stored,1);
  assert.equal(fresh.online,true);
  const unregistered=context({nativeFailure:true});
  assert.equal(await unregistered.ensureBackend(),false);
  assert.equal(await unregistered.ensureBackend(),false);
  assert.equal(unregistered.calls.native,1);assert.equal(unregistered.online,false);
  console.log("PASS: online shortcut, native startup, token bootstrap, concurrent clicks, offline throttle");
})().catch(err=>{console.error(err);process.exitCode=1;});
