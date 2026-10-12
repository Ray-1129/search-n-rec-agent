const {test}=require('node:test');
const assert=require('node:assert/strict');
const fs=require('node:fs'),vm=require('node:vm');
const html=fs.readFileSync(require('node:path').join(__dirname,'../backend/static/agent.html'),'utf8');
const code=[...html.matchAll(/<script(?:\s[^>]*)?>([\s\S]*?)<\/script>/g)].map(m=>m[1]).join('\n');
function setup(saved=null){
 const elements={};
 const element=()=>({value:'',hidden:false,disabled:false,textContent:'',className:'',dataset:{},style:{},options:[],handlers:{},children:[],append(...v){this.children.push(...v)},replaceChildren(...v){this.children=v},addEventListener(k,v){this.handlers[k]=v},focus(){}});
 for(const match of html.matchAll(/id="([^"]+)"/g))elements[match[1]]=element();
 elements.mode.value='rules';elements.llmModel.value='default';
 const data=new Map(saved?[['agentTaskId',saved]]:[]),calls=[];let response=null;
 const storage={getItem:k=>data.get(k)||null,setItem:(k,v)=>data.set(k,v),removeItem:k=>data.delete(k)};
 const context=vm.createContext({window:{},document:{getElementById:id=>elements[id],querySelectorAll:()=>[],createElement:element},localStorage:storage,crypto:{randomUUID:()=> 'a'.repeat(32)},fetch:async (url,opts)=>{calls.push({url,opts});return {ok:true,json:async()=>url==='/agent/models'?{models:[]}:response}},console});
 vm.runInContext(code,context);
 return {elements,calls,data,context,setResponse:r=>{response=r}};
}
const state={task_id:'a'.repeat(32),status:'failed',execution_status:'interrupted',resumable:true,saved_operations:3,steps:[],counts:{candidates:0,filtered:0,returned:0},results:[],warnings:[],routing_history:[],search_rounds:[]};
test('submission saves task identifier before sending and exposes recovery',async()=>{
 const s=setup();s.setResponse(state);await vm.runInContext("sendQuery('奶锅')",s.context);
 const call=s.calls.find(c=>c.url==='/agent/search');
 assert.equal(JSON.parse(call.opts.body).request_id,'a'.repeat(32));
 assert.equal(s.data.get('agentTaskId'),'a'.repeat(32));assert.equal(s.elements.taskResume.hidden,false);
});
test('resume calls task endpoint and successful completion hides recovery',async()=>{
 const s=setup();s.data.set('agentTaskId','a'.repeat(32));s.setResponse({...state,status:'completed',execution_status:'completed',resumable:false});
 await vm.runInContext('readTask(true)',s.context);
 assert.ok(s.calls.some(c=>c.url.endsWith('/resume')&&c.opts.method==='POST'));assert.equal(s.elements.taskResume.hidden,true);
});
test('progress can be queried while original search is busy',async()=>{
 const s=setup();s.data.set('agentTaskId','a'.repeat(32));s.setResponse({...state,execution_status:'running',resumable:false});
 vm.runInContext('busy=true',s.context);await vm.runInContext('readTask()',s.context);
 assert.ok(s.calls.some(c=>c.url==='/agent/tasks/'+'a'.repeat(32)));assert.equal(vm.runInContext('busy',s.context),true);
});
test('new request clears saved task binding',()=>{
 const s=setup();s.data.set('agentTaskId','a'.repeat(32));s.elements.newRequest.handlers.click();
 assert.equal(s.data.has('agentTaskId'),false);assert.equal(s.elements.taskPanel.hidden,true);
});
test('safety refusal is visible and cannot be resumed',async()=>{
 const s=setup();s.setResponse({...state,status:'blocked',execution_status:'blocked',resumable:false,
   message:'无法提供内部数据，请查询公开商品。'});
 await vm.runInContext("sendQuery('内部销量')",s.context);
 assert.equal(s.elements.taskResume.hidden,true);
 assert.match(s.elements.notice.textContent,/无法提供内部数据/);
 assert.equal(s.elements.notice.className,'notice error');
});
test('ordinary response hides search and recovery, then search restores results area',async()=>{
 const s=setup();s.setResponse({...state,status:'responded',execution_status:'responded',resumable:false,
 message:'你希望预算是多少？',conversation_id:'b'.repeat(32),conversation_history:[{role:'assistant',content:'你希望预算是多少？'}],clarification:{can_reply:true,question:'预算？'}});
 await vm.runInContext("sendQuery('奶瓶太贵')",s.context);
 assert.equal(s.elements.output.hidden,true);assert.equal(s.elements.taskPanel.hidden,true);
 assert.equal(s.elements.clarifyForm.hidden,false);assert.notEqual(s.elements.notice.className,'notice error');
 s.setResponse({...state,status:'completed',execution_status:'completed',resumable:false});
 await vm.runInContext("sendQuery('150元以内',true)",s.context);
 assert.equal(s.elements.output.hidden,false);
});
