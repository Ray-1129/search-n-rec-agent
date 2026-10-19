/* Browser UI replay only. Live model/API acceptance is check_image_multimodal.py. */
const {chromium}=require('playwright');
const fs=require('node:fs');
const path=require('node:path');
const assert=require('node:assert/strict');
(async()=>{
 const browser=await chromium.launch({headless:true,channel:'msedge'});
 const page=await browser.newPage({viewport:{width:1280,height:960}});
 const errors=[];page.on('pageerror',e=>errors.push(String(e)));
 const base=process.env.IMAGE_TEST_URL||'http://127.0.0.1:8000';
 const out=path.resolve('data/evaluation/image_multimodal_v2/ui');fs.mkdirSync(out,{recursive:true});
 try {
  await page.goto(base);await page.locator('#toggle').click();
  await page.locator('#username').fill('ImageQA'+Date.now());
  await page.locator('#password').fill('local-image-ui-test-only');await page.locator('#confirm').fill('local-image-ui-test-only');
  await page.locator('#submit').click();await page.waitForURL(base+'/');await page.locator('#imageBox').waitFor();
  await page.evaluate(()=>{const label=document.createElement('p');label.textContent='界面回放测试（模拟响应；真实模型结果见独立验收报告）';document.querySelector('#imageBox').prepend(label);});
  const extraction={status:'describable',visible_text:'',appearance_description:'透明瓶身、白色瓶环',suggested_category:'奶瓶',specs:{}};
  const target={target_id:'target_1',position:'左侧',extraction};
  const pot={target_id:'target_2',position:'右侧',extraction:{...extraction,appearance_description:'银色长柄小锅',suggested_category:'奶锅'}};
  let scenario='normal',state=null,candidateCalls=0;
  await page.route('**/agent/image/*',async route=>{
   const req=route.request();if(req.method()!=='POST')return route.continue();
   const endpoint=new URL(req.url()).pathname.split('/').at(-1);
   let data;
   if(endpoint==='recognize'){
    state={analysis_id:'ui-replay',provider:'UI replay',model_id:'mock',extraction:{...extraction},targets:[target],quality:{issues:[],advice:''},mode:'image'};
    if(scenario==='multiple')Object.assign(state,{next_action:'select_target',targets:[target,pot],message:'图片中有奶瓶和奶锅，请选择目标。'});
    else if(scenario==='conflict')Object.assign(state,{next_action:'resolve_conflict',message:'图片是奶瓶，文字需求是炒锅，请确认按哪个输入搜索。'});
    else if(scenario==='blur')Object.assign(state,{next_action:'retake',quality:{issues:['blur'],advice:'商品不够清晰，请近拍或重新上传。'},message:'暂时无法准确辨认商品，请上传清晰照片。'});
    else Object.assign(state,{next_action:'confirm',message:'请核对商品信息，再确认搜索。'});
    data=state;
   }else if(endpoint==='resolve'){
    const body=req.postDataJSON();
    if(body.action==='select_target')Object.assign(state,{extraction:pot.extraction,next_action:'confirm',message:'请确认右侧奶锅。'});
    if(body.action==='use_text')Object.assign(state,{mode:'text',extraction:{...extraction,appearance_description:'不锈钢炒锅',suggested_category:'炒锅'},next_action:'confirm',message:'将按文字需求检索真实商品。'});
    if(body.action==='confirm')Object.assign(state,{next_action:'ready',confirmed:body.correction,message:'信息已确认，可以检索真实商品。'});
    if(body.action==='invalidate')state.next_action='invalid';
    data=state;
   }else if(endpoint==='candidates'){
    candidateCalls++;data={status:'candidates',message:'相似候选，未经同款验证。',candidates:[{product:{product_id:'REAL_UI_REPLAY',title:'界面回放商品',model:'UI-123',specs:{material:'不锈钢'}},missing_fields:['model'],evidence:[{text:'仅用于界面测试的模拟资料'}]}]};
   }else if(endpoint==='exit')data={status:'manual',message:'已退出图片流程。'};
   else return route.continue();
   await route.fulfill({status:200,contentType:'application/json',body:JSON.stringify(data)});
  });
  const upload=async()=>{await page.locator('#imageFile').setInputFiles(path.resolve('data/evaluation/image_multimodal/assets/SCY900_01.png'));await page.locator('#imageRecognize').click();await page.waitForFunction(()=>!document.querySelector('#imageRecognize').disabled);};
  const screenshot=async name=>{await page.locator('#imageBox').screenshot({path:path.join(out,name+'.png')});};
  await upload();assert.equal(candidateCalls,0);await page.locator('#imageApprove').click();await page.locator('#imageResults article').waitFor();assert.equal(candidateCalls,1);await screenshot('normal');
  scenario='multiple';await upload();await page.locator('#imageTargets button').nth(1).click();await page.locator('#imageNotice').filter({hasText:'右侧奶锅'}).waitFor();assert.equal(await page.locator('#image_category').inputValue(),'奶锅');await screenshot('target-selected');
  scenario='conflict';await page.locator('#imageRequest').fill('不锈钢炒锅');await upload();await page.locator('#imageConflict').waitFor();await screenshot('conflict');
  await page.locator('#imageUseText').click();await page.locator('#imageNotice').filter({hasText:'按文字需求'}).waitFor();assert.equal(await page.locator('#image_category').inputValue(),'炒锅');await screenshot('text-confirm');
  scenario='blur';await upload();await page.locator('#imageNotice').filter({hasText:'无法准确辨认'}).waitFor();assert.equal(await page.locator('#imageConfirm').isVisible(),false);await screenshot('retake');
  await page.setViewportSize({width:390,height:844});await screenshot('mobile');
  assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth>innerWidth),false);
  assert.equal(candidateCalls,1);assert.deepEqual(errors,[]);
  fs.writeFileSync(path.join(out,'result.json'),JSON.stringify({kind:'browser_ui_replay_not_live_model',passed:true,candidateCalls,pageErrors:errors,viewports:['1280x960','390x844']},null,2));
  console.log('UI replay passed: normal, target selection, conflict/text confirmation, retake, mobile.');
 }finally{await browser.close();}
})().catch(e=>{console.error(e);process.exitCode=1;});
