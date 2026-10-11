const {test}=require('node:test');
const assert=require('node:assert/strict');
const fs=require('node:fs'),vm=require('node:vm'),path=require('node:path');
const code=fs.readFileSync(path.join(__dirname,'../backend/static/account.js'),'utf8');
const tick=()=>new Promise(resolve=>setImmediate(resolve));
function setup(){
  const elements={},events={},calls=[],redirects=[],data=new Map([['agentTaskId','legacy']]);
  const element=()=>({value:'',hidden:true,disabled:false,textContent:'',children:[],handlers:{},append(...v){this.children.push(...v)},replaceChildren(...v){this.children=v},addEventListener(k,v){this.handlers[k]=v},click(){return this.handlers.click?.()}});
  const document={getElementById:id=>elements[id]||(elements[id]=element()),createElement:element};
  let active={id:'user-a',username:'Alice'},pending=null,learning=true,inferred=[];
  const reply=(value,status=200)=>({ok:status<400,status,json:async()=>value});
  const rawFetch=async(url,options={})=>{
    calls.push({url,options});
    if(options.signal?.aborted)throw new DOMException('aborted','AbortError');
    if(url==='/auth/me')return active?reply({user:{...active},csrf_token:'csrf-a'}):reply({},401);
    if(url==='/account/profile')return reply({preferred_price:null,preferred_material:[],recent_categories:[]});
    if(url==='/account/memories'||url==='/account/chats')return reply({items:[]});
    if(url==='/account/inferred-memories')return reply({items:inferred});
    if(url==='/account/memory-settings'){if(options.method==='PUT')learning=JSON.parse(options.body).enabled;return reply({enabled:learning});}
    if(url==='/auth/logout'){active=null;return reply({ok:true});}
    if(url==='/agent/search'&&pending)return pending;
    return reply({ok:true});
  };
  const window={fetch:rawFetch,addEventListener:(name,fn)=>events[name]=fn,dispatchEvent:e=>events[e.type]?.(e)};
  const localStorage={getItem:k=>data.get(k)||null,setItem:(k,v)=>data.set(k,v),removeItem:k=>data.delete(k)};
  const context=vm.createContext({window,document,localStorage,location:{replace:url=>redirects.push(url)},Headers,AbortController,Event,crypto:{randomUUID:()=> 'changed'}});
  vm.runInContext(code,context);
  return {window,elements,calls,redirects,data,events,setUser:v=>active=v,setPending:v=>pending=v,setInferred:v=>inferred=v};
}
test('account identity and task cache are bound to the signed-in user',async()=>{
  const s=setup();await s.window.accountReady;await tick();
  assert.equal(s.elements.accountName.textContent,'Alice');assert.equal(s.elements.app.hidden,false);
  assert.equal(s.elements.user.value,'user-a');
  assert.equal(s.window.accountTaskStorage.getItem('agentTaskId'),null);
  s.window.accountTaskStorage.setItem('agentTaskId','task-a');
  assert.equal(s.data.get('agentTaskId:user-a'),'task-a');assert.equal(s.data.get('agentTaskId'),'legacy');
  await s.window.fetch('/agent/search',{method:'POST',headers:{'Content-Type':'application/json'},body:'{}'});
  const call=s.calls.find(c=>c.url==='/agent/search');assert.equal(call.options.headers.get('X-CSRF-Token'),'csrf-a');
});
test('cross-tab change cancels requests and prevents late responses from rendering',async()=>{
  const s=setup();await s.window.accountReady;await tick();
  let resolve;s.setPending(new Promise(r=>resolve=r));
  const work=s.window.fetch('/agent/search',{method:'POST'});await tick();
  const controllerSignal=s.calls.find(c=>c.url==='/agent/search').options.signal;
  s.events.storage({key:'agentAccountChanged'});
  assert.equal(controllerSignal.aborted,true);assert.equal(s.elements.app.hidden,true);
  resolve({ok:true,status:200,json:async()=>({private:'a'})});
  await assert.rejects(work);assert.deepEqual(s.redirects,['/login']);assert.equal(s.data.has('agentTaskId'),false);
});
test('a cookie account change is detected before submitting the next search',async()=>{
  const s=setup();await s.window.accountReady;await tick();s.setUser({id:'user-b',username:'Bob'});
  await assert.rejects(s.window.fetch('/agent/search',{method:'POST'}));
  assert.equal(s.calls.some(c=>c.url==='/agent/search'),false);assert.deepEqual(s.redirects,['/login']);
});
test('logout revokes the server session and clears account task state',async()=>{
  const s=setup();await s.window.accountReady;await tick();s.window.accountTaskStorage.setItem('agentTaskId','task-a');
  await s.elements.logout.handlers.click();
  const call=s.calls.find(c=>c.url==='/auth/logout');assert.equal(call.options.method,'POST');
  assert.equal(call.options.headers.get('X-CSRF-Token'),'csrf-a');
  assert.equal(s.data.has('agentTaskId:user-a'),false);assert.equal(s.data.get('agentAccountChanged'),'changed');
  assert.deepEqual(s.redirects,['/login']);
});
test('automatic learning can be paused and resumed with CSRF protection',async()=>{
  const s=setup();await s.window.accountReady;await tick();await tick();
  await s.elements.learningToggle.handlers.click();
  assert.equal(s.elements.learningToggle.textContent,'恢复自动学习');
  const call=s.calls.find(c=>c.url==='/account/memory-settings'&&c.options.method==='PUT');
  assert.equal(JSON.parse(call.options.body).enabled,false);assert.equal(call.options.headers.get('X-CSRF-Token'),'csrf-a');
  await s.elements.learningToggle.handlers.click();assert.equal(s.elements.learningToggle.textContent,'暂停自动学习');
});
test('inferred preferences show evidence and offer category confirmation and deletion',async()=>{
  const s=setup();await s.window.accountReady;await tick();
  s.setInferred([{id:'m1',category:'奶瓶',value:'PPSU',polarity:1,kind:'recent',status:'active',last_seen:1,time_weight:.5,expires:100,conflict:1,evidence:[{quote:'我喜欢PPSU',created:1}]}]);
  await s.elements.inferredRefresh.handlers.click();await tick();await tick();
  const box=s.elements.inferredList.children[0];
  assert.ok(box.children.some(c=>c.textContent.includes('我喜欢PPSU')));
  await box.children.find(c=>c.textContent==='确认并长期保留').handlers.click();
  assert.ok(s.calls.some(c=>c.url==='/account/inferred-memories/m1/confirm'&&c.options.method==='POST'));
  const next=s.elements.inferredList.children[0];
  await next.children.find(c=>c.textContent==='删除并撤销现有证据').handlers.click();
  assert.ok(s.calls.some(c=>c.url==='/account/inferred-memories/m1'&&c.options.method==='DELETE'));
});
