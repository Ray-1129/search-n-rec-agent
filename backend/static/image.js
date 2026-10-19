/* Cloud recognition -> editable confirmation -> exact SKU, independent of chat. */
window.setupImageSearch = function ({isBusy, setBusy, searchSimilar}) {
  const $ = id => document.getElementById(id);
  const keys = ['capacity_ml','size_cm','material','pack_count','net_weight_g','color'];
  const labels = {brand:'品牌',model:'型号',barcode:'条码',capacity_ml:'容量（ml）',size_cm:'尺寸（cm）',material:'材质',pack_count:'包装数量',net_weight_g:'净重（g）',color:'颜色'};
  let previewURL = null;
  let selected = null;
  let hasConfirmed = false;
  let imageStatus = "manual";
  let analysisId = null, nextAction = 'manual', dirty = false;
  let invalidation = Promise.resolve();
  const post = body => ({method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)});
  function fields() {
    const value={description:$('image_description').value.trim(),category:$('image_category').value.trim(),
      brand:$('image_brand').value.trim(),model:$('image_model').value.trim(),barcode:$('image_barcode').value.trim(),specs:{},image_status:imageStatus};
    keys.forEach(k=>{const v=$('image_'+k).value.trim();if(v)value.specs[k]=v;}); return value;
  }
  function invalidate() {
    clearResult(); nextAction='invalid'; dirty=true;
    if($('imageTargets'))$('imageTargets').replaceChildren();
    if($('imageConflict'))$('imageConflict').hidden=true;
    if(analysisId){const id=analysisId; invalidation=invalidation.then(()=>fetch('/agent/image/resolve',post({analysis_id:id,action:'invalidate'}))).catch(()=>{});}
    $('imageConfirm').hidden=true;
  }
  if($('imageRequest'))$('imageRequest').addEventListener('input',()=>{invalidate();say('需求已修改，请重新分析图片。');});
  async function resolve(action,target_id='') {
    if(isBusy()||!analysisId)return;
    const body={analysis_id:analysisId,action,target_id};
    if(action==='confirm'){
      body.correction=fields();
      if(!body.correction.description){say('请补充目标外观或需求描述。',true);return;}
    }
    const data=await run('/agent/image/resolve',post(body));if(data)renderAnalysis(data);
    return data;
  }
  if($('imageApprove'))$('imageApprove').addEventListener('click',async()=>{
    if(isBusy())return;
    const confirmed=await resolve('confirm');
    if(confirmed&&nextAction==='ready'&&!dirty)await searchCandidates();
  });
  if($('imageUseImage'))$('imageUseImage').addEventListener('click',()=>resolve('use_image'));
  if($('imageUseText'))$('imageUseText').addEventListener('click',()=>resolve('use_text'));
  if($('imageRetake'))$('imageRetake').addEventListener('click',()=>{if(isBusy())return;invalidate();say('请选择新的清晰图片，然后重新分析。');});
  if($('imageExit'))$('imageExit').addEventListener('click',async()=>{
    if(isBusy())return; await invalidation;
    const data=await run('/agent/image/exit',post({action:'exit_to_manual'}));if(!data)return;
    analysisId=null;nextAction='manual';dirty=false;selected=null;imageStatus='manual';
    $('imageMatch').hidden=false;$('imageCandidates').hidden=false;$('imageApprove').hidden=true;
    $('imageFile').value='';$('imagePreview').hidden=true;
    ['brand','model','barcode','category',...keys].forEach(k=>$('image_'+k).value='');
    $('image_description').value='';$('imageText').textContent='';$('imageEvidence').replaceChildren();
    $('imageTargets').replaceChildren();$('imageConflict').hidden=true;$('imageQuality').textContent='';
    clearResult();$('imageConfirm').hidden=false;say(data.message);
  });
  function allowed() {
    if(nextAction==='manual'&&!selected)return true;
    if(!analysisId||nextAction!=='ready'||dirty){say('请先完成图片分析、目标选择，并点击“确认并查找候选”。',true);return false;}
    return true;
  }
  function node(tag, text) { const n=document.createElement(tag); n.textContent=text; return n; }
  function formatSpecs(specs={}) {
    const names={capacity_ml:'容量',size_cm:'尺寸',material:'材质',pack_count:'包装数量',net_weight_g:'净重',color:'颜色'};
    const units={capacity_ml:' ml',size_cm:' cm',pack_count:' 个装',net_weight_g:' g'};
    const entries=Object.entries(specs).filter(([,v])=>v!=null&&String(v).trim());
    return entries.length?entries.map(([k,v])=>(names[k]||k)+'：'+v+(units[k]||'')).join(' · '):'规格暂未提供';
  }
  function say(text, error=false) { $('imageNotice').hidden=false; $('imageNotice').textContent=text; $('imageNotice').className='notice'+(error?' error':''); }
  function clearResult() { $('imageResults').replaceChildren(); $('imageSimilar').hidden=true; hasConfirmed=false; }
  keys.forEach(key=>{
    const wrap=node('div',''); const label=node('label',labels[key]); label.htmlFor='image_'+key;
    const input=node('input',''); input.id='image_'+key; input.maxLength=200; input.dataset.spec=key;
    wrap.append(label,input); $('imageSpecs').append(wrap);
  });
  $('imageFile').addEventListener('change',()=>{
    invalidate();
    if(previewURL)URL.revokeObjectURL(previewURL);
    previewURL=null; selected=$('imageFile').files[0]||null;
    $('imagePreview').hidden=true; clearResult(); $('imageConfirm').hidden=true;
    ['brand','model','barcode','category',...keys].forEach(k=>$('image_'+k).value='');
    imageStatus='manual'; if($('image_description'))$('image_description').value=''; if($('imageObservations'))$('imageObservations').textContent='';
    $('imageText').textContent='';$('imageEvidence').replaceChildren();
    if(!selected)return;
    if(selected.size>5*1024*1024 || !['image/jpeg','image/png','image/webp'].includes(selected.type)){
      selected=null; say('请选择不超过5MB的 JPG、PNG 或 WebP 图片。',true); return;
    }
    previewURL=URL.createObjectURL(selected); $('imagePreview').src=previewURL; $('imagePreview').hidden=false;
    say('图片已选好。点击识别后会发送至云端服务。');
  });
  async function run(url, options) {
    if(isBusy()) { say('请等待当前请求完成，或先停止语音输入。'); return null; }
    setBusy(true);
    ['imageRecognize','imageMatch','imageFile','imageCandidates','imageRequest','imageApprove','imageExit','imageManual','imageUseImage','imageUseText','imageRetake'].forEach(id=>{if($(id))$(id).disabled=true;});
    $('imageConfirm').querySelectorAll('input,textarea').forEach(input=>input.disabled=true);
    try {
      const response=await fetch(url, options); const data=await response.json();
      if(!response.ok)throw new Error(typeof data.detail==='string'?data.detail:'输入格式有误，请核对识别字段。');
      return data;
    } catch(error) { say(error.message||'无法连接图片服务。',true); return null; }
    finally {setBusy(false); ['imageRecognize','imageMatch','imageFile','imageCandidates','imageRequest','imageApprove','imageExit','imageManual','imageUseImage','imageUseText','imageRetake'].forEach(id=>{if($(id))$(id).disabled=false;}); $('imageConfirm').querySelectorAll('input,textarea').forEach(input=>input.disabled=false);}
  }
  $('imageRecognize').addEventListener('click',async()=>{
    if(!selected) {say('请先选择商品或包装照片。',true);return;}
    if(isBusy()) {say('请等待当前请求完成，或先停止语音输入。');return;}
    clearResult(); nextAction='analyzing';dirty=true;say('正在分析图片与需求，请稍候…');
    await invalidation;
    const form=new FormData();form.append('file',selected);
    if($('imageRequest'))form.append('text',$('imageRequest').value.trim());
    const data=await run('/agent/image/recognize',{method:'POST',body:form}); if(!data)return;
    renderAnalysis(data);
  });
  function renderAnalysis(data) {
    clearResult();analysisId=data.analysis_id||null;nextAction=data.next_action||'confirm';dirty=false;
    $('imageMatch').hidden=data.mode==='text';
    const e=data.extraction; imageStatus=e.status;
    if($('image_description'))$('image_description').value=e.appearance_description||'';
    if($('imageObservations'))$('imageObservations').textContent='外观观察：'+(e.observations||[]).join('；')+(e.scene_object_count?'。画面可见 '+e.scene_object_count+' 个物体，不代表包装数量。':'');
    ['brand','model','barcode'].forEach(k=>$('image_'+k).value=e[k]?.value||'');
    keys.forEach(k=>$('image_'+k).value=e.specs[k]?.value||'');
    $('image_category').value=e.suggested_category||'';
    $('imageText').textContent=e.visible_text||'未识别到可见文字。';
    $('imageEvidence').replaceChildren();
    Object.entries({...Object.fromEntries(['brand','model','barcode'].map(k=>[k,e[k]])),...e.specs}).forEach(([k,v])=>{
      if(v)$('imageEvidence').append(node('div',(labels[k]||{brand:'品牌',model:'型号',barcode:'条码'}[k])+ '：'+v.value+(data.mode==='text'?'；用户文字需求：':'；图片文字证据：')+v.evidence));
    });
    $('imageConfirm').hidden=!['confirm','ready'].includes(nextAction);
    $('imageApprove').hidden=nextAction==='ready';
    $('imageCandidates').hidden=nextAction!=='ready';
    $('imageMatch').hidden=data.mode==='text'||nextAction!=='ready';
    if($('imageQuality'))$('imageQuality').textContent=data.quality?.advice||'';
    if($('imageConflict'))$('imageConflict').hidden=nextAction!=='resolve_conflict';
    if($('imageTargets')){
      $('imageTargets').replaceChildren();
      if(nextAction==='select_target')(data.targets||[]).forEach(t=>{
        const button=node('button',t.position+'：'+(t.extraction.suggested_category||'未辨认商品')+' '+t.extraction.appearance_description);
        button.type='button';button.disabled=!['readable','describable'].includes(t.extraction.status);
        button.addEventListener('click',()=>resolve('select_target',t.target_id));$('imageTargets').append(button);
      });
    }
    if(data.confirmed){const c=data.confirmed;['brand','model','barcode','category',...keys].forEach(k=>{const v=keys.includes(k)?c.specs[k]:c[k];$('image_'+k).value=v||'';});$('image_description').value=c.description;}
    say(data.message||'请核对商品信息，再确认搜索。');
  }
  $('imageManual').addEventListener('click',()=>{if(isBusy())return;if(analysisId||selected||nextAction==='invalid'){say('请先点击“退出图片流程，开始手动查询”。');return;} imageStatus='manual'; $('imageConfirm').hidden=false;$('imageApprove').hidden=true;$('imageCandidates').hidden=false;$('imageMatch').hidden=false; say('可以手动填写包装信息；型号与规格必须来自你确认的商品。');});
  $('imageConfirm').addEventListener('input',()=>{clearResult();if(analysisId){dirty=true;$('imageApprove').hidden=false;$('imageCandidates').hidden=true;$('imageMatch').hidden=true;}});
  $('imageMatch').addEventListener('click',async()=>{
    if(!allowed())return;
    if(isBusy()) {say('请等待当前请求完成，或先停止语音输入。');return;}
    const body={brand:$('image_brand').value.trim(),model:$('image_model').value.trim(),barcode:$('image_barcode').value.trim(),specs:{}};
    keys.forEach(k=>{const v=$('image_'+k).value.trim();if(v)body.specs[k]=v;});
    if(analysisId)body.analysis_id=analysisId;
    clearResult();say('正在匹配商品目录并检索资料…');
    const data=await run('/agent/image/match',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)});
    if(!data)return;hasConfirmed=true;say(data.message,data.knowledge?.status==='failed');
    if(data.missing_fields?.length)$('imageResults').append(node('p','还需补充：'+data.missing_fields.map(k=>labels[k]||{brand:'品牌',model:'型号',barcode:'条码'}[k]||k).join('、')));
    (data.candidates||[]).forEach(p=>$('imageResults').append(node('p','待确认候选：'+p.title+' · '+formatSpecs(p.specs))));
    if(data.product){const p=data.product;const card=node('article','');card.className='card';card.append(node('h3','已确认同款：'+p.title),node('p','商品ID：'+p.product_id+'；品牌：'+p.brand+'；型号：'+p.model),node('p','规格：'+formatSpecs(p.specs)),node('small',p.price==null?'未提供价格。':'资料中记录的价格：¥'+p.price+'（非实时售价）')); $('imageResults').append(card);}
    const knowledge=data.knowledge;
    if(knowledge?.status==='success'){
      $('imageResults').append(node('h3','对应商品的知识证据'));
      knowledge.data.sources.forEach(s=>{const card=node('article','');card.className='card';card.append(node('h4',s.title||'资料'),node('p',s.text));
        if(typeof s.source_url==='string'&&s.source_url.startsWith('https://')){const a=node('a','查看资料来源');a.href=s.source_url;a.target='_blank';a.rel='noopener noreferrer';card.append(a);}
        $('imageResults').append(card);
      });
    }else if(knowledge?.error)$('imageResults').append(node('p','知识检索未完成：'+knowledge.error.message));
    $('imageSimilar').hidden=data.status!=='not_found';
  });
  function renderSelected(data) {
    clearResult(); say(data.message,data.knowledge?.status==='failed');
    const p=data.product; if(p)$('imageResults').append(node('h3','用户选定商品：'+p.title),node('p','型号：'+p.model+'；规格：'+formatSpecs(p.specs)));
    (data.knowledge?.data?.sources||[]).forEach(e=>{
      const card=node('article','');card.className='card';card.append(node('p',e.text),node('small',e.source_label||e.title||''));
      if(e.source_url?.startsWith('https://')){const a=node('a','查看官方来源');a.href=e.source_url;a.target='_blank';a.rel='noopener noreferrer';card.append(a);}
      $('imageResults').append(card);
    });
    if(data.knowledge?.error)$('imageResults').append(node('p','知识检索失败：'+data.knowledge.error.message));
  }
  async function searchCandidates() {
    if(!allowed())return;
    if(isBusy())return;
    const body={description:$('image_description').value.trim(),category:$('image_category').value.trim(),
      brand:$('image_brand').value.trim(),model:$('image_model').value.trim(),barcode:$('image_barcode').value.trim(),specs:{},image_status:imageStatus};
    keys.forEach(k=>{const v=$('image_'+k).value.trim();if(v)body.specs[k]=v;});
    if(analysisId)body.analysis_id=analysisId;
    if(!body.description){say('请先核对或填写可见外观描述。',true);return;}
    clearResult();say('正在检索真实商品文字资料…');
    const data=await run('/agent/image/candidates',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)});
    if(!data)return;say(data.message);
    (data.candidates||[]).forEach(c=>{
      const p=c.product,card=node('article','');card.className='card image-candidate';
      card.append(node('small',c.match_label||'相似候选（未经同款验证）'),node('h3',p.title),node('p','型号：'+p.model),node('p',formatSpecs(p.specs)),node('p',c.missing_fields.length?'尚需核对：'+c.missing_fields.map(k=>labels[k]||k).join('、'):'请选择前再次核对商品信息'));
      c.evidence.forEach(e=>{const evidence=node('div','');evidence.className='image-evidence';
        if(e.text)evidence.append(node('p',e.text));
        evidence.append(node('small',e.source_label||e.title||'资料依据'));
        if(e.source_url?.startsWith('https://')){const a=node('a','查看资料来源 ↗');a.href=e.source_url;a.target='_blank';a.rel='noopener noreferrer';evidence.append(a);}
        card.append(evidence);});
      const choose=node('button','选择这款查看资料');choose.type='button';choose.addEventListener('click',async()=>{
        if(!allowed())return;
        const selected=await run('/agent/image/select',post({product_id:p.product_id,...(analysisId?{analysis_id:analysisId}:{})}));
        if(selected)renderSelected(selected);
      });card.append(choose);$('imageResults').append(card);
    });
  }
  if($('imageCandidates'))$('imageCandidates').addEventListener('click',searchCandidates);
  $('imageSimilar').addEventListener('click',()=>{
    if(!hasConfirmed||isBusy())return;
    const category=$('image_category').value.trim();
    if(!category){say('请先填写或确认品类，例如“奶瓶”，再搜索相似商品。',true);return;}
    if(!$('image_description').value.trim())$('image_description').value=[category,$('image_material').value.trim()].filter(Boolean).join(' ');
    return $('imageCandidates').click();
  });
  fetch('/agent/image/status').then(async r=>{if(!r.ok)throw new Error();return r.json();}).then(d=>{
    $('imageConfig').textContent='视觉模型：'+d.model_id+' · '+(d.configured?'本地密钥已配置':'尚未配置密钥')+' · 真实商品 '+d.real_products+' 个。'+(d.real_products?'':'请先导入商品资料才能匹配同款。');
  }).catch(()=>$('imageConfig').textContent='无法读取视觉服务状态，请检查服务器配置。');
  window.addEventListener('pagehide',()=>{if(previewURL)URL.revokeObjectURL(previewURL);});
};
