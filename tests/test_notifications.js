// Test worker behavior with mocked Chrome and local API, without desktop alerts.
const fs=require("node:fs"),vm=require("node:vm"),assert=require("node:assert/strict"),path=require("node:path");
const js=fs.readFileSync(path.join(__dirname,"../chrome_extension/background.js"),"utf8");
const id="a".repeat(32),bad="b".repeat(32);
const events=[{id,selected:25,completed:25,previously_completed:17,issues:0,done:true,title:"PRIVATE",url:"https://private.test"},
 {id:bad,selected:25,completed:24,issues:1,done:true}];
const created=[],acks=[],current={};
let level="granted",pending=events.slice();
const on={addListener(){}};
const chrome={alarms:{get:async()=>null,create:async()=>{},onAlarm:on},
 runtime:{getURL:name=>"chrome-extension://mock/"+name,onInstalled:on,onStartup:on,onMessage:on},
 action:{setTitle(){}},storage:{local:{get:async()=>({token:"test"})},onChanged:on},
 notifications:{getPermissionLevel:async()=>level,getAll:async()=>current,
  create:async(id,options)=>{current[id]=true;created.push({id,options});return id;}}};
const fetch=async(url,opts)=>{
 if(url.endsWith("/completion-events"))return {ok:true,json:async()=>pending};
 assert(url.endsWith("/ack-completion"));
 const {id}=JSON.parse(opts.body);acks.push(id);pending=pending.filter(e=>e.id!==id);
 return {ok:true};
};
const ctx={chrome,fetch};vm.createContext(ctx);vm.runInContext(js,ctx);
(async()=>{
 await ctx.pollCompletion();
 assert.equal(created.length,2);
 assert.equal(acks.length,2);
 assert(created[0].options.message.includes("25 / 25"));
 assert(created[0].options.message.includes("17"));
 assert(created[1].options.title.includes("wymaga uwagi"));
 assert(!JSON.stringify(created).includes("PRIVATE"));
 assert(!JSON.stringify(created).includes("private.test"));
 await ctx.pollCompletion();assert.equal(created.length,2);
 level="denied";pending=events.slice();await ctx.pollCompletion();assert.equal(acks.length,2);
 level="granted";await ctx.pollCompletion();assert.equal(created.length,2);assert.equal(acks.length,4);
 console.log("PASS: neutral notifications, error distinction, stable IDs, permission and acknowledgement");
})().catch(err=>{console.error(err);process.exitCode=1;});
