const {test}=require('node:test');
const assert=require('node:assert/strict');
const fs=require('node:fs');
const vm=require('node:vm');
const code=fs.readFileSync(require('node:path').join(__dirname,'../backend/static/image.js'),'utf8');
function setup(){
  const elements={};
  function element(){let id='';return {children:[],handlers:{},value:'',hidden:false,disabled:false,
    get id(){return id},set id(value){id=value;elements[id]=this},dataset:{},
    click(){return this.handlers.click?.()},addEventListener(event,fn){this.handlers[event]=fn},append(...nodes){this.children.push(...nodes)},
    replaceChildren(...nodes){this.children=nodes},querySelectorAll(){return Object.values(elements).filter(e=>e.dataset.spec)}};}
  for(const id of ['imageFile','imagePreview','imageResults','imageSimilar','imageConfirm','imageNotice',
    'imageSpecs','imageRecognize','imageMatch','image_brand','image_model','image_barcode','image_category',
    'imageText','imageEvidence','imageManual','imageConfig','imageCandidates','image_description','imageObservations',
    'imageRequest','imageExit','imageQuality','imageTargets','imageConflict','imageUseImage','imageUseText','imageRetake','imageApprove']){const e=element();e.id=id;}
  const responses=[];const calls=[];let busy=false;const searches=[];
  const fetch=async (url,options)=>{
    if(url.endsWith('/status'))return {ok:true,json:async()=>({configured:true,model_id:'test',real_products:0})};
    calls.push({url,options});const next=responses.shift();if(next instanceof Error)throw next;
    return {ok:true,json:async()=>next};
  };
  const window={addEventListener(){}};
  vm.runInNewContext(code,{window,document:{getElementById:id=>elements[id],createElement:element},fetch,
    FormData:class{append(){}},URL:{createObjectURL:()=> 'blob:test',revokeObjectURL(){}}});
  window.setupImageSearch({isBusy:()=>busy,setBusy:v=>busy=v,searchSimilar:q=>searches.push(q)});
  const click=id=>elements[id].handlers.click();
  function select(){elements.imageFile.files=[{type:'image/png',size:30}];elements.imageFile.handlers.change();}
  return {elements,click,select,responses,calls,searches,setBusy:v=>busy=v};
}
test('recognition fills editable facts and never searches automatically',async()=>{
  const s=setup();s.select();s.responses.push({provider:'deepseek',model_id:'test',extraction:{status:'readable',
    visible_text:'TEST 240ml',brand:{value:'TEST',evidence:'TEST'},model:null,specs:{capacity_ml:{value:'240',evidence:'240ml'}},suggested_category:'奶瓶'}});
  await s.click('imageRecognize');assert.equal(s.elements.image_brand.value,'TEST');
  assert.equal(s.elements.image_capacity_ml.value,'240');assert.equal(s.elements.imageConfirm.hidden,false);
  assert.equal(s.calls.length,1);assert.equal(s.searches.length,0);
});
test('cloud failure retains manually entered identity and restores controls',async()=>{
  const s=setup();s.select();s.elements.image_model.value='MY-MODEL';s.responses.push(new Error('network'));
  await s.click('imageRecognize');assert.equal(s.elements.image_model.value,'MY-MODEL');
  assert.equal(s.elements.imageRecognize.disabled,false);assert.equal(s.elements.imageFile.disabled,false);
  assert.match(s.elements.imageNotice.textContent,/network/);
});
test('unknown exact match offers explicit similar search only after confirmation',async()=>{
  const s=setup();s.elements.image_brand.value='贝亲';s.elements.image_category.value='奶瓶';
  s.elements.image_material.value='PPSU';s.responses.push({status:'not_found',message:'未找到',candidates:[],missing_fields:[]});
  await s.click('imageMatch');assert.equal(s.searches.length,0);assert.equal(s.elements.imageSimilar.hidden,false);
  s.responses.push({status:'not_found',message:'未找到真实候选',candidates:[]});
  await s.click('imageSimilar');assert.equal(s.searches.length,0);assert.equal(s.calls[1].url,'/agent/image/candidates');
  s.elements.imageConfirm.handlers.input();assert.equal(s.elements.imageSimilar.hidden,true);
});
test('busy requests and oversize images cannot start recognition',async()=>{
  const s=setup();s.select();s.setBusy(true);await s.click('imageRecognize');assert.equal(s.calls.length,0);
  s.setBusy(false);s.elements.imageFile.files=[{type:'image/png',size:6*1024*1024}];s.elements.imageFile.handlers.change();
  await s.click('imageRecognize');assert.equal(s.calls.length,0);
});
test('choosing another photo clears previous identity evidence',()=>{
  const s=setup();s.elements.image_model.value='OLD-MODEL';s.elements.imageText.textContent='OLD-TEXT';
  s.select();assert.equal(s.elements.image_model.value,'');assert.equal(s.elements.imageText.textContent,'');
});

test('appearance candidates are explicit and selection is not exact identity',async()=>{
 const s=setup();s.elements.image_description.value='白色瓶环透明高瓶';s.elements.image_category.value='奶瓶';
 s.responses.push({status:'candidates',message:'相似候选',candidates:[{product:{product_id:'REAL_TEST',title:'测试',model:'ABC',specs:{capacity_ml:'240',pack_count:'1',material:'玻璃'}},match_label:'相似候选',missing_fields:['model'],evidence:[{text:'外观观察',source_label:'用户参考照片'}]}]});
 await s.click('imageCandidates');assert.equal(s.calls[0].url,'/agent/image/candidates');
 const card=s.elements.imageResults.children[0];const choose=card.children.at(-1);
 const text=card.children.map(n=>n.textContent).join(' ');assert.match(text,/容量：240 ml/);assert.match(text,/包装数量：1 个装/);assert.match(text,/材质：玻璃/);assert.match(text,/尚需核对：型号/);assert.doesNotMatch(text,/capacity_ml|pack_count|\{\"/);
 s.responses.push({status:'user_selected',message:'用户选定；未经同款验证',product:{title:'测试',model:'ABC',specs:{}},knowledge:{status:'success',data:{sources:[]}}});
 await choose.handlers.click();assert.equal(s.calls[1].url,'/agent/image/select');assert.match(s.elements.imageNotice.textContent,/未经同款验证/);
});
test('candidate network error retains description',async()=>{
 const s=setup();s.elements.image_description.value='蓝色瓶环';s.responses.push(new Error('network'));
 await s.click('imageCandidates');assert.equal(s.elements.image_description.value,'蓝色瓶环');assert.equal(s.elements.imageCandidates.disabled,false);
});

function analysis(action='confirm',extra={}) {return {analysis_id:'analysis1',next_action:action,message:'请核对',provider:'test',model_id:'test',
 extraction:{status:'describable',visible_text:'',appearance_description:'透明瓶身',suggested_category:'奶瓶',specs:{}},...extra};}

test('image search is blocked until explicit server confirmation',async()=>{
 const s=setup();s.select();s.responses.push(analysis());await s.click('imageRecognize');
 await s.click('imageCandidates');assert.equal(s.calls.length,1);
 s.responses.push(analysis('ready'),{status:'candidates',message:'ok',candidates:[]});await s.click('imageApprove');
 assert.equal(JSON.parse(s.calls[1].options.body).action,'confirm');
 assert.equal(JSON.parse(s.calls[2].options.body).analysis_id,'analysis1');
 assert.equal(s.calls.length,3); // One user confirmation performs confirm then search.
});
test('multiple target choice does not search automatically',async()=>{
 const s=setup();s.select();s.responses.push(analysis('select_target',{targets:[{target_id:'target_2',position:'右侧',extraction:{status:'describable',suggested_category:'奶锅',appearance_description:'银色锅'}}]}));
 await s.click('imageRecognize');assert.equal(s.elements.imageConfirm.hidden,true);
 s.responses.push(analysis());await s.elements.imageTargets.children[0].handlers.click();
 assert.equal(JSON.parse(s.calls[1].options.body).target_id,'target_2');assert.equal(s.calls.length,2);
});
test('conflict presents explicit choices and cannot use manual bypass',async()=>{
 const s=setup();s.select();s.responses.push(analysis('resolve_conflict'));await s.click('imageRecognize');
 assert.equal(s.elements.imageConflict.hidden,false);await s.click('imageManual');
 assert.equal(s.elements.imageConfirm.hidden,true);await s.click('imageCandidates');assert.equal(s.calls.length,1);
 s.responses.push(analysis());await s.click('imageUseText');assert.equal(JSON.parse(s.calls[1].options.body).action,'use_text');
});
test('editing request invalidates server analysis before next recognition',async()=>{
 const s=setup();s.select();s.responses.push(analysis('ready'));await s.click('imageRecognize');
 s.responses.push({next_action:'invalid'});s.elements.imageRequest.value='炒锅';s.elements.imageRequest.handlers.input();
 await Promise.resolve();await Promise.resolve();
 await s.click('imageCandidates');assert.equal(s.calls.filter(c=>c.url.endsWith('/candidates')).length,0);
 assert.equal(JSON.parse(s.calls[1].options.body).action,'invalidate');
});
test('explicit exit clears image identity and opens new manual query',async()=>{
 const s=setup();s.select();s.responses.push(analysis());await s.click('imageRecognize');
 s.elements.image_brand.value='OLD';s.responses.push({status:'manual',message:'已退出'});await s.click('imageExit');
 assert.equal(s.elements.image_brand.value,'');assert.equal(s.elements.imageConfirm.hidden,false);assert.equal(s.elements.imagePreview.hidden,true);
});
test('correction requires a new confirmation and survives confirmed response',async()=>{
 const s=setup();s.select();s.responses.push(analysis('ready'));await s.click('imageRecognize');
 s.elements.image_model.value='ABC123';s.elements.imageConfirm.handlers.input();
 await s.click('imageMatch');assert.equal(s.calls.length,1);
 s.responses.push(analysis('ready',{confirmed:{description:'透明瓶身',category:'奶瓶',brand:'',model:'ABC123',barcode:'',specs:{}}}),{status:'candidates',message:'ok',candidates:[]});
 await s.click('imageApprove');assert.equal(s.elements.image_model.value,'ABC123');
});

test('failed confirmation never starts candidate retrieval',async()=>{
 const s=setup();s.select();s.responses.push(analysis());await s.click('imageRecognize');
 s.responses.push(new Error('确认失败'));await s.click('imageApprove');
 assert.equal(s.calls.filter(c=>c.url.endsWith('/candidates')).length,0);
 assert.match(s.elements.imageNotice.textContent,/确认失败/);
});

test('failed candidate request can retry without repeating successful confirmation',async()=>{
 const s=setup();s.select();s.responses.push(analysis());await s.click('imageRecognize');
 s.responses.push(analysis('ready'),new Error('检索失败'));await s.click('imageApprove');
 assert.equal(s.elements.imageCandidates.hidden,false);
 s.responses.push({status:'candidates',message:'ok',candidates:[]});await s.click('imageCandidates');
 assert.equal(s.calls.filter(c=>c.url.endsWith('/resolve')).length,1);
 assert.equal(s.calls.filter(c=>c.url.endsWith('/candidates')).length,2);
});
