"""Import reviewed v4 official facts; back up the matching v3 catalog/index first."""
import json
import shutil
from decimal import Decimal
from pathlib import Path
from agent.image_catalog import CATALOG, KNOWLEDGE_DB, RealProduct

BASE=CATALOG.parent/'expansion_v4'
OBSERVATIONS={
 '40850-206-0':'银色圆弧深锅身，单根细长银色柄，柄尾有孔，无盖，无副把手。',
 '40850-604-0':'银色圆弧深锅身，单根细长银色柄，柄尾有孔，无盖，无副把手。',
 '40850-207-0':'银色圆弧深锅身，右侧细长银色柄，左侧小环形副把手，无盖。',
 '40511-344-0':'黑色圆弧锅身，左右两侧短方形耳柄，透明圆盖配银色圆钮，可见半圆网架。',
 '1037129':'黑色深圆锅身，细银色锅沿，银色弯曲长柄带椭圆挂孔，无盖。',
 '1037133':'黑色深圆锅身，细银色锅沿，黑色长柄末端有挂孔及银色端片，无盖。',
 '65121-300-0':'银色宽口深圆锅身，左右两侧弧形短耳柄，无盖，内壁光滑。',
 '1029682':'银色圆筒锅身，平面银色盖配桥形提手，分叉连接的扁长柄。',
 '1035051':'黑色圆筒锅身，黑色扁长柄，透明盖带黑色弧形提手。',
 '1034503':'亮银色圆筒锅身，内壁密集点状纹理，镂空长柄，银色平盖单独摆在左侧。',
 '65125-200-0':'银色圆筒锅身，银色镂空长柄，透明圆盖带银色桥形提手，内壁有刻度。',
 '40915-140-0':'银色圆筒锅身，银色扁长柄带挂孔，银色平盖配弧形提手。',
 '40915-160-0':'银色圆筒锅身，银色扁长柄带挂孔，银色平盖配弧形提手。',
 '40915-180-0':'银色圆筒锅身，银色扁长柄带挂孔，银色平盖配弧形提手。',
}

def main():
    products=json.loads(CATALOG.read_text(encoding='utf-8-sig'))
    backup=CATALOG.parent/'rollback_v3';backup.mkdir(exist_ok=True)
    if len(products)==16 and not (backup/'catalog.json').exists():
        shutil.copy2(CATALOG,backup/'catalog.json')
        if KNOWLEDGE_DB.exists():shutil.copy2(KNOWLEDGE_DB,backup/KNOWLEDGE_DB.name)
    for model,observation in OBSERVATIONS.items():
        source=json.loads((BASE/(model+'.json')).read_text(encoding='utf-8'))
        attrs=source['attributes'];brand=source['title'].split()[0].upper()
        specs={'size_cm':format(Decimal(attrs['Upper diameter'].split()[0]).normalize(),'f'),
               'material':{'18/10 Stainless Steel':'18/10不锈钢','Aluminium':'铝','Cast iron':'铸铁'}[attrs['Material']]}
        if 'Capacity' in attrs:specs['capacity_ml']=format((Decimal(attrs['Capacity'].split()[0])*1000).normalize(),'f')
        if 'Net weight' in attrs:specs['net_weight_g']=str(int(Decimal(attrs['Net weight'].split()[0])*1000))
        if 'Colour' in attrs:specs['color']={'silver':'银色','black':'黑色'}.get(attrs['Colour'],attrs['Colour'])
        category='炒锅' if ' Wok' in source['title'] else '奶锅'
        pid='REAL_'+brand+'_'+model.replace('-','_')
        document=f"官方商品：{source['title']}。型号 {model}。品类映射：{category}。锅口直径 {specs['size_cm']} cm；材质 {specs['material']}。"
        if 'capacity_ml' in specs:document+=f"标称容量 {specs['capacity_ml']} ml。"
        document+='其余官方规格：'+json.dumps(attrs,ensure_ascii=False)+'。单柄 saucepan 在本目录归为奶锅，不表示厂家宣称专供婴儿。'
        p=RealProduct(product_id=pid,title=source['title'],category=category,brand=brand,model=model,
             brand_aliases={'ZWILLING':['双立人'],'DEMEYERE':['德迈耶'],'STAUB':['珐宝']}[brand],specs=specs,
             required_specs=['size_cm'],price=None,image_source_url=source['image_url'],
             photo_reference='data/real_products/expansion_v4/'+model+'.jpg',appearance_description=observation,
             appearance_source='官方图片；AI逐张观察，不证明身份或规格；2026-10-18',
             documents=[dict(source_url=source['source_url'],title=source['title'],text=document,collected_at=source['collected_at'])]).model_dump()
        products=[old for old in products if old['product_id']!=pid]+[p]
    assert len(products)==30
    CATALOG.write_text(json.dumps(products,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print('Imported 30 products; original 16 preserved')

if __name__=='__main__':main()
