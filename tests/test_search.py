import asyncio
import copy
import math
import unittest
from unittest.mock import patch

from retrieval.keyword_search import KeywordSearch, search_by_keyword
from retrieval.hybrid_search import HybridSearch, candidate_depth, fuse_rankings, hybrid_search
from retrieval.vector_search import VectorUnavailable
from retrieval.strategy import Strategy
from test_query_understanding import request

def products():
    return [
        {"product_id": "B", "title": "宝宝辅食奶锅", "category": "奶锅", "brand": "测试", "price": 89, "attributes": {}},
        {"product_id": "A", "title": "宝宝辅食奶锅", "category": "奶锅", "brand": "测试", "price": 99, "attributes": {}},
        {"product_id": "C", "title": "婴儿奶瓶", "category": "奶瓶", "brand": "测试", "price": 59, "attributes": {}},
    ]

class KeywordTests(unittest.TestCase):
    def test_keyword_order_ties_and_no_padding(self):
        engine = KeywordSearch(products())
        hits = engine.search("辅食奶锅", 10)
        self.assertEqual([p["product_id"] for p in hits], ["A", "B"])
        self.assertTrue(all(p["score"] > 0 for p in hits))
        self.assertEqual(engine.search("zzzzunmatched"), [])

    def test_empty_catalog_and_duplicate_ids(self):
        self.assertEqual(KeywordSearch([]).search("奶锅"), [])
        with self.assertRaises(ValueError):
            KeywordSearch([products()[0]] * 2)

    def test_validates_without_loading_index(self):
        for query, k in [("",10),(" ",10),(None,10),("x"*2001,10),("奶锅",True),("奶锅",0),("奶锅",1001),("奶锅",1.5)]:
            with self.subTest(query=query,k=k), patch("retrieval.keyword_search.get_keyword_engine") as load:
                with self.assertRaises(ValueError):
                    search_by_keyword(query, k)
                load.assert_not_called()

    def test_bm25_formula(self):
        docs = [
            {"title":"alpha alpha", "category":"", "brand":""},
            {"title":"beta", "category":"", "brand":""},
        ]
        index=Strategy(docs)
        expected=math.log(1+(2-1+.5)/(1+.5))*2*2.2/(2+1.2*(.25+.75*2/1.5))
        self.assertAlmostEqual(index.score_text("alpha")[0], expected, places=10)
        self.assertEqual(index.score_text("alpha alpha"),index.score_text("alpha"))

class FusionTests(unittest.TestCase):
    def test_rrf_overlap_ranks_raw_scores_and_order(self):
        a,b,c=products()
        result=fuse_rankings({"bm25":[dict(a,score=2000),dict(b,score=1000)],
                              "vector":[dict(c,score=.9),dict(b,score=.8)]},10)
        self.assertEqual([p["product_id"] for p in result],["A","B","C"])
        overlap=result[0]
        self.assertAlmostEqual(overlap["score"],2/62,places=7)
        self.assertEqual(overlap["route_ranks"],{"bm25":2,"vector":2})
        self.assertEqual(overlap["route_scores"],{"bm25":1000,"vector":.8})

    def test_duplicate_route_does_not_double_vote(self):
        item=dict(products()[0],score=1)
        output=fuse_rankings({"bm25":[item,item],"vector":[]},10)
        self.assertEqual(len(output),1)
        self.assertAlmostEqual(output[0]["score"],1/61,places=7)
        self.assertEqual(output[0]["sources"],["bm25"])

    def test_candidate_depth_and_nonmatching_keyword_route(self):
        keyword=KeywordSearch(products())
        class Vector:
            def __init__(self):
                self.products=products()
                self.depth=None
            def search(self, query, top_k):
                self.depth=top_k
                return [dict(self.products[2],score=.9)]
        vector=Vector()
        output=HybridSearch(keyword,vector).search("unmatchedword",1)
        self.assertEqual(vector.depth,50)
        self.assertEqual(output[0]["product_id"],"C")
        self.assertEqual(output[0]["sources"],["vector"])
        self.assertEqual(candidate_depth(500),1000)

    def test_snapshot_mismatch_rejected(self):
        keyword=KeywordSearch(products())
        class Vector:
            products=copy.deepcopy(products())
        vector=Vector()
        vector.products[0]["price"]=1
        with self.assertRaises(VectorUnavailable):
            HybridSearch(keyword,vector)

    def test_validation_before_model_load(self):
        with patch("retrieval.hybrid_search.get_hybrid_engine") as load:
            with self.assertRaises(ValueError):
                hybrid_search(" ",10)
            load.assert_not_called()

class SearchApiTests(unittest.TestCase):
    def test_default_hybrid_dispatch(self):
        output=[dict(products()[0],score=.02,sources=["bm25","vector"])]
        with patch("backend.search.hybrid_search",return_value=output) as search:
            status, body=asyncio.run(request("/search",{"query":" 奶锅 ","top_k":3}))
        self.assertEqual(status,200)
        search.assert_called_once_with("奶锅",3)
        self.assertEqual(body["method"],"hybrid")
        self.assertEqual(body["score_type"],"rrf")
        self.assertEqual(body["fusion"]["candidate_k_per_route"],50)

    def test_bm25_only_never_loads_bge(self):
        engine=KeywordSearch(products())
        with patch("backend.search.search_by_keyword",side_effect=engine.search), patch("backend.search.vector_search") as vector:
            status,body=asyncio.run(request("/search",{"query":"辅食奶锅","method":"bm25"}))
        self.assertEqual(status,200)
        self.assertEqual(body["returned_count"],2)
        self.assertEqual(body["results"][0]["sources"],["bm25"])
        vector.assert_not_called()

    def test_vector_dispatch(self):
        with patch("backend.search.vector_search",return_value=[dict(products()[0],score=.8)]):
            status,body=asyncio.run(request("/search",{"query":"煮宝宝饭的小锅","method":"vector"}))
        self.assertEqual(status,200)
        self.assertEqual(body["score_type"],"cosine")
        self.assertEqual(body["results"][0]["sources"],["vector"])

    def test_request_validation(self):
        for payload in [{},{"query":""},{"query":" "},{"query":1},{"query":"x"*2001},
                        {"query":"奶锅","top_k":0},{"query":"奶锅","top_k":True},
                        {"query":"奶锅","top_k":"10"},{"query":"奶锅","method":"llm"}]:
            with self.subTest(payload=payload), patch("backend.search.hybrid_search") as search:
                self.assertEqual(asyncio.run(request("/search",payload))[0],422)
                search.assert_not_called()

    def test_unavailable_is_not_silent_keyword_fallback(self):
        with patch("backend.search.hybrid_search",side_effect=VectorUnavailable("Rebuild embeddings")):
            status,body=asyncio.run(request("/search",{"query":"奶锅"}))
        self.assertEqual(status,503)
        self.assertIn("Rebuild",body["detail"])

    def test_missing_catalog_is_actionable(self):
        with patch("backend.search.search_by_keyword",side_effect=FileNotFoundError()):
            status,body=asyncio.run(request("/search",{"query":"奶锅","method":"bm25"}))
        self.assertEqual(status,503)
        self.assertIn("products.csv",body["detail"])

if __name__=="__main__":
    unittest.main()
