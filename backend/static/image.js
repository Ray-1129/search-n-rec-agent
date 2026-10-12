/* Cloud recognition -> editable confirmation -> exact SKU, independent of chat. */
window.setupImageSearch = function ({isBusy, setBusy, searchSimilar}) {
  const $ = id => document.getElementById(id);
  const keys = ['capacity_ml','size_cm','material','pack_count','net_weight_g','color'];
  const labels = {brand:'品牌',model:'型号',barcode:'条码',capacity_ml:'容量（ml）',size_cm:'尺寸（cm）',material:'材质',pack_count:'包装数量',net_weight_g:'净重（g）',color:'颜色'};
  let previewURL = null;
  let selected = null;
  let hasConfirmed = false;
  let imageStatus = "manual";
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
    ['imageRecognize','imageMatch','imageFile','imageCandidates'].forEach(id=>{if($(id))$(id).disabled=true;});
    $('imageConfirm').querySelectorAll('input,textarea').forEach(input=>input.disabled=true);
    try {
      const response=await fetch(url, options); const data=await response.json();
      if(!response.ok)throw new Error(typeof data.detail==='string'?data.detail:'输入格式有误，请核对识别字段。');
      return data;
    } catch(error) { say(error.message||'无法连接图片服务。',true); return null; }
    finally {setBusy(false); ['imageRecognize','imageMatch','imageFile','imageCandidates'].forEach(id=>{if($(id))$(id).disabled=false;}); $('imageConfirm').querySelectorAll('input,textarea').forEach(input=>input.disabled=false);}
  }
  $('imageRecognize').addEventListener('click',async()=>{
    if(!selected) {say('请先选择商品或包装照片。',true);return;}
    if(isBusy()) {say('请等待当前请求完成，或先停止语音输入。');return;}
    clearResult(); say('正在识别图片文字，请稍候…');
    const form=new FormData();form.append('file',selected);
    const data=await run('/agent/image/recognize',{method:'POST',body:form}); if(!data)return;
    const e=data.extraction; imageStatus=e.status;
    if($('image_description'))$('image_description').value=e.appearance_description||'';
    if($('imageObservations'))$('imageObservations').textContent='外观观察：'+(e.observations||[]).join('；')+(e.scene_object_count?'。画面可见 '+e.scene_object_count+' 个物体，不代表包装数量。':'');
    ['brand','model','barcode'].forEach(k=>$('image_'+k).value=e[k]?.value||'');
    keys.forEach(k=>$('image_'+k).value=e.specs[k]?.value||'');
    $('image_category').value=e.suggested_category||'';
    $('imageText').textContent=e.visible_text||'未识别到可见文字。';
    $('imageEvidence').replaceChildren();
    Object.entries({...Object.fromEntries(['brand','model','barcode'].map(k=>[k,e[k]])),...e.specs}).forEach(([k,v])=>{
      if(v)$('imageEvidence').append(node('div',(labels[k]||{brand:'品牌',model:'型号',barcode:'条码'}[k])+ '：'+v.value+'；图片文字证据：'+v.evidence));
    });
    $('imageConfirm').hidden=false;
    say('模型：'+data.provider+' / '+data.model_id+'。'+(['readable','describable'].includes(e.status)?'请核对下方信息。没有型号时可根据外观描述找候选。':e.status==='multiple'?'图片包含多个商品，请更换单商品照片，或手动填写一个目标商品。':e.status==='unrelated'?'未识别为商品图片，请更换图片。':'图片信息不足，请换清晰包装图，或手动填写品牌、型号及规格。'));
  });
  $('imageManual').addEventListener('click',()=>{if(isBusy())return; imageStatus='manual'; $('imageConfirm').hidden=false; say('可以手动填写包装信息；型号与规格必须来自你确认的商品。');});
  $('imageConfirm').addEventListener('input',clearResult);
  $('imageMatch').addEventListener('click',async()=>{
    if(isBusy()) {say('请等待当前请求完成，或先停止语音输入。');return;}
    const body={brand:$('image_brand').value.trim(),model:$('image_model').value.trim(),barcode:$('image_barcode').value.trim(),specs:{}};
    keys.forEach(k=>{const v=$('image_'+k).value.trim();if(v)body.specs[k]=v;});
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
  if($('imageCandidates'))$('imageCandidates').addEventListener('click',async()=>{
    if(isBusy())return;
    const body={description:$('image_description').value.trim(),category:$('image_category').value.trim(),
      brand:$('image_brand').value.trim(),model:$('image_model').value.trim(),barcode:$('image_barcode').value.trim(),specs:{},image_status:imageStatus};
    keys.forEach(k=>{const v=$('image_'+k).value.trim();if(v)body.specs[k]=v;});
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
        const selected=await run('/agent/image/select',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({product_id:p.product_id})});
        if(selected)renderSelected(selected);
      });card.append(choose);$('imageResults').append(card);
    });
  });
  $('imageSimilar').addEventListener('click',()=>{
    if(!hasConfirmed||isBusy())return;
    const category=$('image_category').value.trim();
    if(!category){say('请先填写或确认品类，例如“奶瓶”，再搜索相似商品。',true);return;}
    const query=[$('image_brand').value.trim(),category,$('image_material').value.trim()].filter(Boolean).join(' ');
    say('即将进入相似商品搜索；结果不代表精确同款，现有文字商品库为模拟数据。');
    searchSimilar(query);
  });
  fetch('/agent/image/status').then(async r=>{if(!r.ok)throw new Error();return r.json();}).then(d=>{
    $('imageConfig').textContent='视觉模型：'+d.model_id+' · '+(d.configured?'本地密钥已配置':'尚未配置密钥')+' · 真实商品 '+d.real_products+' 个。'+(d.real_products?'':'请先导入商品资料才能匹配同款。');
  }).catch(()=>$('imageConfig').textContent='无法读取视觉服务状态，请检查服务器配置。');
  window.addEventListener('pagehide',()=>{if(previewURL)URL.revokeObjectURL(previewURL);});
};
