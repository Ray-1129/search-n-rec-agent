import asyncio
import unittest
from unittest.mock import patch
from agent.query_enhancement import Intent
from retrieval.attribute_filter import filter_products
from retrieval.multi_query import multi_query_search
from test_week2_query import intent, client
from test_query_understanding import request

class FilterTests(unittest.TestCase):
    def product(self, **changes):
        p = dict(product_id='p', category='辅食奶锅', brand='九阳', price=100.0,
                 attributes={'material':'316L不锈钢','coating':False}, score=1)
        p.update(changes)
        return p

    def test_combined_constraints_boundary_and_material_family(self):
        i = Intent(**intent(price_min=80.0, material='不锈钢'))
        good = self.product()
        products = [good, self.product(price=100.01), self.product(price=79.99),
                    self.product(category='奶瓶'), self.product(attributes={'material':'铝合金','coating':False}),
                    self.product(attributes={'material':'316L不锈钢','coating':True})]
        self.assertEqual(filter_products(products,i),[good])
        self.assertEqual(len(products),6)

    def test_missing_or_invalid_metadata_fails_closed(self):
        i=Intent(**intent(material='不锈钢'))
        for p in [self.product(price=None), self.product(price=float('nan')), self.product(price=True),
                  self.product(attributes={}), self.product(attributes=None),
                  self.product(attributes={'material':'316L不锈钢','coating':'false'}),
                  self.product(attributes={'material':'316L不锈钢','coating':0})]:
            self.assertEqual(filter_products([p],i),[])

    def test_exclusions_and_unknowns(self):
        i=Intent(**intent(coating=None, excluded_brands=['贝亲'], excluded_materials=['不锈钢']))
        self.assertEqual(filter_products([self.product(),self.product(brand='贝亲'),self.product(attributes={})],i),[])
        p=self.product(attributes={'material':'铝合金'})
        self.assertEqual(filter_products([p],i),[p])

    def test_brand_and_unconstrained_attributes(self):
        i=Intent(**intent(brands=['九阳'],coating=None,price_max=None))
        p=self.product(attributes={})
        self.assertEqual(filter_products([p,self.product(brand='苏泊尔')],i),[p])

    def test_filter_before_topk(self):
        bad=self.product(product_id='bad',price=200)
        good=self.product(product_id='good')
        r=multi_query_search('奶锅',top_k=1,client=client(),search_fn=lambda *_:[bad,good],apply_filters=True)
        self.assertEqual([p['product_id'] for p in r['results']],['good'])
        self.assertEqual(r['candidate_count_before_filter'],2)
        self.assertEqual(r['candidate_count_after_filter'],1)
        self.assertTrue(r['hard_filters_applied'])

    def test_empty_no_padding(self):
        r=multi_query_search('奶锅',client=client(),search_fn=lambda *_:[self.product(price=200)],apply_filters=True)
        self.assertEqual(r['results'],[])
        self.assertTrue(r['warnings'])

    def test_filtered_api(self):
        with patch('backend.query_enhancement.filtered_search',return_value={'results':[]}) as fn:
            code,_=asyncio.run(request('/search/filtered',{'query':'奶锅','mode':'rules','method':'bm25','top_k':3}))
        self.assertEqual(code,200)
        fn.assert_called_once_with('奶锅',3,'rules','bm25')

    def test_clarification_does_not_search(self):
        r=multi_query_search('今天是什么日子',mode='rules',apply_filters=True,search_fn=lambda *_:self.fail('must not search'))
        self.assertEqual(r['results'],[])
        self.assertFalse(r['hard_filters_applied'])
