// Run: node data/week1_task2/generate_products.mjs
import { writeFileSync } from 'node:fs';
function generateDataset(seed=20260922) {
  let state=seed>>>0;
  const random=()=>{state=(Math.imul(1664525,state)+1013904223)>>>0;return state/4294967296;};
  const pick=a=>a[Math.floor(random()*a.length)];
  const integer=(a,b)=>a+Math.floor(random()*(b-a+1));
  const specs=[
    {category:"奶粉",count:4000,brands:["爱他美","诺优能","美素佳儿","飞鹤","伊利"],range:[100,420],attrs:()=>{const stage=pick([3,4]);return {stage,age_range:stage===3?"12–36个月":"36个月以上",net_weight_g:pick([400,700,800,900]),pack_count:pick([1,2,3,4]),milk_source:"牛乳"};}},
    {category:"奶瓶",count:2600,brands:["贝亲","飞利浦新安怡","布朗博士","NUK"],range:[35,180],attrs:()=>({material:pick(["PPSU","玻璃","PP"]),capacity_ml:pick([160,180,240,260,300]),neck_type:pick(["宽口径","标准口径"]),color:pick(["透明","浅绿","浅蓝","粉色"]),pack_count:pick([1,2])})},
    {category:"奶瓶清洗剂",count:2200,brands:["贝亲","NUK","babycare"],range:[15,65],attrs:()=>({volume_ml:pick([400,500,600,800]),package_type:pick(["瓶装","补充装"]),scent:pick(["无香型","淡香型"]),application:"奶瓶及餐具",pack_count:pick([1,2,3])})},
    {category:"纸尿裤",count:3000,brands:["花王","大王","尤妮佳","好奇","帮宝适"],range:[35,160],attrs:()=>{const size=pick(["NB","S","M","L","XL"]);return {size,weight_range_kg:{NB:"0–5",S:"4–8",M:"6–11",L:"9–14",XL:"12–17"}[size],pieces_per_pack:pick([32,48,64,80]),pack_count:pick([1,2,3])};}},
    {category:"拉拉裤",count:1800,brands:["花王","大王","尤妮佳","好奇","帮宝适"],range:[40,180],attrs:()=>{const size=pick(["L","XL","XXL"]);return {size,weight_range_kg:{L:"9–14",XL:"12–17",XXL:"15以上"}[size],pieces_per_pack:pick([24,36,48,60]),pack_count:pick([1,2,3])};}},
    {category:"婴儿湿巾",count:1400,brands:["贝亲","好奇","babycare","全棉时代"],range:[5,25],attrs:()=>({sheets_per_pack:pick([20,60,80]),material:pick(["无纺布","棉柔无纺布"]),package_type:pick(["翻盖装","便携装"]),pack_count:pick([3,6,10,12])})},
    {category:"奶瓶刷",count:1200,brands:["贝亲","NUK","babycare"],range:[10,45],attrs:()=>({brush_material:pick(["硅胶","海绵","尼龙"]),handle_type:pick(["直柄","旋转柄"]),includes_nipple_brush:pick([true,false]),pack_count:pick([1,2])})},
    {category:"儿童餐具",count:1400,brands:["贝亲","babycare","NUK"],range:[20,120],attrs:()=>({material:pick(["PP","硅胶","304不锈钢"]),set_pieces:pick([2,3,4,5]),color:pick(["浅绿","浅蓝","米白","粉色"]),age_range:"6个月以上",pack_count:1})},
    {category:"辅食奶锅",count:1200,brands:["苏泊尔","爱仕达","九阳"],range:[45,220],attrs:()=>{const material=pick(["304不锈钢","316L不锈钢","铝合金"]);return {material,coating:material==="铝合金",size:pick(["14cm","16cm","18cm"]),lid_included:pick([true,false]),pack_count:1};}},
    {category:"儿童水杯",count:1200,brands:["贝亲","NUK","babycare","膳魔师"],range:[30,160],attrs:()=>({material:pick(["PP","Tritan","316L不锈钢"]),capacity_ml:pick([240,300,350,400]),cup_type:pick(["吸管杯","直饮杯"]),color:pick(["浅绿","浅蓝","米白","粉色"]),age_range:"12个月以上",pack_count:1})}
  ];
  const rows=[];
  for(const spec of specs) for(let i=0;i<spec.count;i++){
    const brand=pick(spec.brands), attributes=spec.attrs(), product_id="SIM"+String(rows.length+1).padStart(7,"0");
    attributes.model="学习款"+product_id.slice(3); attributes.synthetic=true;
    const tokens=[attributes.stage?attributes.stage+"段":null, attributes.material||attributes.brush_material,attributes.net_weight_g?attributes.net_weight_g+"g":null,attributes.volume_ml?attributes.volume_ml+"ml":null,attributes.capacity_ml?attributes.capacity_ml+"ml":null,attributes.size,attributes.pieces_per_pack?attributes.pieces_per_pack+"片/包":null,attributes.sheets_per_pack?attributes.sheets_per_pack+"抽/包":null,attributes.set_pieces?attributes.set_pieces+"件套":null,attributes.package_type,attributes.color,attributes.cup_type].filter(Boolean);
    const price=Number(((spec.range[0]+(spec.range[1]-spec.range[0])*random())*attributes.pack_count*(attributes.pack_count>1?0.9:1)).toFixed(2));
    const impressions=Math.round(Math.exp(Math.log(500)+random()*(Math.log(2000000)-Math.log(500))));
    const latentQuality=random();
    const clicks=Math.max(1,Math.round(impressions*(0.008+0.1*latentQuality+random()*0.025)));
    const conversion=Math.max(0.004,0.018+latentQuality*0.065+random()*0.02-Math.min(price/15000,0.04));
    const sales=Math.round(clicks*conversion);
    rows.push({product_id,title:[brand,...tokens,spec.category,attributes.pack_count+"包装",attributes.model,"[模拟]"].join(" "),category:spec.category,brand,price:price.toFixed(2),description:`学习用模拟${spec.category}，品牌名为${brand}。规格：${tokens.join("、")}；每件商品含${attributes.pack_count}包装。适用于母婴商品检索、属性筛选和排序实验；不代表真实在售型号或产品承诺。`,attributes:JSON.stringify(attributes),sales,ctr:Number((clicks/impressions).toFixed(6)),cvr:Number((sales/clicks).toFixed(6)),rating:Number((3.2+latentQuality*1.45+random()*0.35).toFixed(1)),impressions,clicks,currency:"CNY",is_synthetic:true});
  }
  const headers=["product_id","title","category","brand","price","description","attributes","sales","ctr","cvr","rating","impressions","clicks","currency","is_synthetic"];
  if(rows.length!==20000||new Set(rows.map(x=>x.product_id)).size!==20000||new Set(rows.map(x=>x.title)).size!==20000)throw Error("Row count or uniqueness validation failed");
  for(const r of rows){
    if(headers.some(h=>r[h]===undefined||r[h]===null||r[h]===""))throw Error("Missing field");
    if(!(Number(r.price)>0&&r.sales>=0&&r.sales<=r.clicks&&r.clicks<=r.impressions&&r.ctr>=0&&r.ctr<=1&&r.cvr>=0&&r.cvr<=1&&r.rating>=1&&r.rating<=5))throw Error("Invalid metric");
    if(Math.abs(r.ctr-r.clicks/r.impressions)>0.00000051||Math.abs(r.cvr-r.sales/r.clicks)>0.00000051)throw Error("Metric inconsistency");
    JSON.parse(r.attributes);
  }
  const escape=v=>'"'+String(v).replace(/"/g,'""')+'"';
  const csv="\uFEFF"+headers.join(",")+"\r\n"+rows.map(r=>headers.map(h=>escape(r[h])).join(",")).join("\r\n")+"\r\n";
  return {csv,report:{rows:rows.length,seed,columns:headers,brands:[...new Set(rows.map(r=>r.brand))],category_counts:Object.fromEntries(specs.map(s=>[s.category,s.count])),checks:{unique_ids:true,unique_titles:true,required_fields:true,json_attributes:true,metric_ranges:true,metric_consistency:true},price_range:[Math.min(...rows.map(r=>+r.price)),Math.max(...rows.map(r=>+r.price))]}};
}
const {csv,report}=generateDataset();
writeFileSync(new URL('./products.csv',import.meta.url),csv,'utf8');
writeFileSync(new URL('./validation_report.json',import.meta.url),JSON.stringify(report,null,2)+'\n','utf8');
console.log(JSON.stringify(report,null,2));

