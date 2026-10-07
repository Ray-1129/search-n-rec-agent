import unittest
from evaluation.product_rerank_ablation import rank_record
from evaluation.product_rag_e2e import choose_sources

class Scorer:
 def score_texts(self,q,texts,strict=False):return [float(i) for i in range(len(texts))]
class RerankAblationTests(unittest.TestCase):
 def test_rerank_used_before_top4_without_changing_pool(self):
  candidates=[dict(chunk_id=str(i),text=str(i),tokens=100) for i in range(6)]
  record=dict(question='q',candidates=candidates,pool=candidates,recall_ms=0)
  ranked=rank_record(record,Scorer())
  self.assertEqual(ranked['candidates'],candidates)
  self.assertNotIn('ranked_candidates',record)
  self.assertEqual([x['chunk_id'] for x in choose_sources(ranked)],['5','4','3','2'])
 def test_budget_applies_after_reranking(self):
  record=dict(question='q',candidates=[dict(chunk_id=str(i),text=str(i),tokens=400) for i in range(6)],pool=[])
  self.assertEqual(len(choose_sources(rank_record(record,Scorer()))),2)
