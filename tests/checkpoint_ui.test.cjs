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

test('Word export follows visible result task and renders reasons',async()=>{
 const s=setup();
 const result={...state,status:'completed',execution_status:'completed',results:[{product_id:'SIM1',title:'奶锅',price:99,brand:'示例',category:'辅食奶锅',recommendation_reasons:['价格符合预算。']}],counts:{candidates:1,filtered:1,returned:1}};
 s.setResponse(result);await vm.runInContext("sendQuery('奶锅')",s.context);
 assert.equal(s.elements.downloadWord.hidden,false);
 assert.ok(s.elements.products.children[0].children.some(n=>n.textContent==='价格符合预算。'));
 const calls=[],downloads=[];
 s.context.fetch=async(url,opts)=>{calls.push({url,opts});return {ok:true,blob:async()=>({})}};
 s.context.URL={createObjectURL:()=> 'blob:test',revokeObjectURL:()=>{}};
 s.context.setTimeout=fn=>fn();
 s.context.document.body={append:()=>{}};
 s.context.document.createElement=()=>({click(){downloads.push(this.download)},remove(){}});
 await s.elements.downloadWord.handlers.click();
 assert.equal(calls[0].url,'/agent/tasks/'+'a'.repeat(32)+'/recommendations.docx');
 assert.equal(calls[0].opts.body,'{}');
 assert.equal(downloads[0],'recommendations-aaaaaaaa.docx');
 assert.equal(s.elements.downloadWord.disabled,false);
 assert.match(s.elements.wordStatus.textContent,/已下载/);
 s.elements.newRequest.handlers.click();
 assert.equal(s.context.window.recommendationExportTask,null);
});

test('failed Word export stays retryable and empty results hide button',async()=>{
 const s=setup();s.setResponse({...state,status:'completed',results:[{product_id:'SIM1',title:'奶锅',price:10}],counts:{candidates:1,filtered:1,returned:1}});
 await vm.runInContext("sendQuery('奶锅')",s.context);
 s.context.fetch=async()=>({ok:false,json:async()=>({detail:'暂时无法生成'})});
 await s.elements.downloadWord.handlers.click();
 assert.equal(s.elements.wordStatus.textContent,'暂时无法生成');
 assert.equal(s.elements.downloadWord.disabled,false);
 vm.runInContext('render('+JSON.stringify({...state,status:'completed'})+')',s.context);
 assert.equal(s.elements.downloadWord.hidden,true);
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
