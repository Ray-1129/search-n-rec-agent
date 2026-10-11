const {test}=require('node:test');
const assert=require('node:assert/strict');
const vm=require('node:vm');
const fs=require('node:fs');
const path=require('node:path');
const code=fs.readFileSync(path.join(__dirname,'../backend/static/voice.js'),'utf8');
function setup(supported=true){
  const elements={};
  for(const id of ['query','reply','queryMic','replyMic','queryVoiceStatus','replyVoiceStatus','clarifyForm']){
    elements[id]={id,value:'',disabled:false,hidden:false,readOnly:false,maxLength:2000,textContent:'',
      handlers:{},addEventListener(event,fn){this.handlers[event]=fn},setAttribute(){},dispatchEvent(){}};
  }
  elements.clarifyForm.hidden=true;
  const instances=[];let busy=false;const errors=[];const timers=new Map();let nextTimer=0;
  class Recognition{constructor(){instances.push(this)}start(){this.onstart?.()}stop(){this.stopped=true;this.stops=(this.stops||0)+1}abort(){this.aborted=true}}
  const window={addEventListener(){}};if(supported)window.SpeechRecognition=Recognition;
  vm.runInNewContext(code,{window,document:{getElementById:id=>elements[id]},Event:class{},setTimeout:(fn,ms)=>{timers.set(++nextTimer,{fn,ms});return nextTimer},clearTimeout:id=>timers.delete(id)});
  const controller=window.setupVoiceInputs({isBusy:()=>busy,report:(...args)=>errors.push(args)});
  function result(text,final=true){const r=[{transcript:text}];r.isFinal=final;instances.at(-1).onresult({resultIndex:0,results:[r]})}
  return {elements,instances,controller,result,errors,timers,setBusy(value){busy=value;controller.sync()}};
}
test('unsupported browser retains text input',()=>{
  const s=setup(false);assert.equal(s.elements.queryMic.disabled,true);assert.equal(s.elements.query.disabled,false);
});
test('final dictation appends once; interim text is not submitted',()=>{
  const s=setup();s.elements.query.value='100元以内';s.elements.queryMic.handlers.click();
  assert.equal(s.controller.active,true);assert.equal(s.elements.query.readOnly,true);
  s.result('奶',false);assert.equal(s.elements.query.value,'100元以内');
  s.result('奶锅');s.result('奶锅');assert.equal(s.elements.query.value,'100元以内 奶锅');
  s.instances[0].onend();assert.equal(s.controller.active,false);assert.equal(s.elements.query.readOnly,false);
});
test('clarification target, stop and late results after cancellation',()=>{
  const s=setup();s.elements.clarifyForm.hidden=false;s.controller.sync();s.elements.replyMic.handlers.click();
  s.result('不要涂层',false);assert.equal(s.elements.query.value,'');
  s.elements.replyMic.handlers.click();assert.equal(s.instances[0].stopped,true);
  s.controller.cancel();s.result('预算150元');assert.equal(s.elements.reply.value,'');
});
test('slow final result succeeds without an end event or false timeout',()=>{
  const s=setup();s.elements.queryMic.handlers.click();s.elements.queryMic.handlers.click();
  assert.equal(s.instances[0].stops,1);
  const pending=[...s.timers.values()];assert.equal(pending.length,1);assert.equal(pending[0].ms,20000);
  s.elements.queryMic.handlers.click();assert.equal(s.instances[0].stops,1);
  s.result('奶锅');assert.equal(s.controller.active,false);assert.equal(s.elements.query.value,'奶锅');
  assert.equal(s.timers.size,0);assert.equal(s.errors.length,0);
});
test('timeout restores editing and retains interim diagnostic without submitting it',()=>{
  const s=setup();s.elements.query.value='预算100元';s.elements.queryMic.handlers.click();s.result('奶锅',false);
  s.elements.queryMic.handlers.click();[...s.timers.values()].find(t=>t.ms===20000).fn();
  assert.equal(s.controller.active,false);assert.equal(s.elements.query.readOnly,false);
  assert.equal(s.elements.query.value,'预算100元');assert.match(s.elements.queryVoiceStatus.textContent,/临时识别：奶锅/);
  assert.match(s.errors[0][0],/20秒/);
});
test('permission failure and busy state restore controls',()=>{
  const s=setup();s.elements.queryMic.handlers.click();s.instances[0].onerror({error:'not-allowed'});
  assert.equal(s.controller.active,false);assert.match(s.errors[0][0],/权限/);
  assert.equal(s.elements.query.readOnly,false);s.setBusy(true);assert.equal(s.elements.queryMic.disabled,true);
  s.setBusy(false);assert.equal(s.elements.queryMic.disabled,false);
});
