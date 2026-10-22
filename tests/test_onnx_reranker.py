import json
import os
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch
import numpy as np

from ranking import reranker as rr
from ranking import onnx_backend as ob


class ArtifactTests(unittest.TestCase):
    def test_artifact_binding_hashes_and_path_traversal(self):
        with tempfile.TemporaryDirectory() as folder:
            base=Path(folder)
            source=base/'source'; source.mkdir()
            exported=base/'exported'; exported.mkdir()
            (source/'weights').write_bytes(b'source')
            (exported/'model.onnx').write_bytes(b'artifact')
            data=dict(backend='onnx_fp32',model=rr.MODEL_ID,revision=rr.REVISION,max_length=512,
                      format_version=1,entry='model.onnx',files={'model.onnx':ob.file_hash(exported/'model.onnx')},
                      source_files={'weights':ob.file_hash(source/'weights')})
            target=exported/'onnx_fp32.json'
            target.write_text(json.dumps(data))
            with patch.object(ob,'ARTIFACT_DIR',exported),patch.object(rr,'MODEL_DIR',source):
                self.assertEqual(ob.validate_artifact('onnx_fp32')['entry'],'model.onnx')
                old=ob.artifact_identity('onnx_fp32')
                (exported/'model.onnx').write_bytes(b'tampered')
                self.assertNotEqual(old,ob.artifact_identity('onnx_fp32'))
                with self.assertRaises(rr.RerankerUnavailable): ob.validate_artifact('onnx_fp32')
                data['files']={'../escape': 'x'}
                target.write_text(json.dumps(data))
                with self.assertRaises(rr.RerankerUnavailable): ob.validate_artifact('onnx_fp32')

    def test_unknown_backend_does_not_fall_back(self):
        rr.get_reranker.cache_clear()
        try:
            with patch.dict(os.environ,RERANK_BACKEND='unknown'),patch.object(rr,'BGEReranker') as torch:
                with self.assertRaises(rr.RerankerUnavailable):rr.get_reranker()
                torch.assert_not_called()
        finally:rr.get_reranker.cache_clear()

    def test_backend_selection_and_cache_invalidation(self):
        rr.get_reranker.cache_clear()
        try:
            with patch.dict(os.environ,RERANK_BACKEND='onnx_int8'),patch.object(ob,'ONNXReranker') as ctor:
                self.assertIs(rr.get_reranker(),ctor.return_value)
                ctor.assert_called_once_with('onnx_int8')
        finally:rr.get_reranker.cache_clear()
        with patch.dict(os.environ,RERANK_BACKEND='torch'):
            torch_version=rr.cache_version([])
        with patch.dict(os.environ,RERANK_BACKEND='onnx_fp32'),patch.object(ob,'artifact_identity',return_value={'hash':'x'}):
            onnx_version=rr.cache_version([])
        self.assertNotEqual(torch_version,onnx_version)
        self.assertEqual(onnx_version['precision'],'fp32')


class ONNXScoreTests(unittest.TestCase):
    def test_provider_specific_failure_is_explicit(self):
        class ProviderFailure(Exception):pass
        def fail(*args,**kwargs):raise ProviderFailure('provider init failure')
        runtime=SimpleNamespace(SessionOptions=lambda:SimpleNamespace(add_session_config_entry=lambda *args:None),
            ExecutionMode=SimpleNamespace(ORT_SEQUENTIAL=0),GraphOptimizationLevel=SimpleNamespace(ORT_ENABLE_ALL=0),
            InferenceSession=fail)
        with patch('transformers.AutoTokenizer.from_pretrained',return_value=object()), \
             patch.object(ob,'validate_artifact',return_value={'entry':'fixture.onnx'}), \
             patch.dict('sys.modules',{'onnxruntime':runtime}):
            with self.assertRaisesRegex(rr.RerankerUnavailable,'no automatic fallback') as error:
                ob.ONNXReranker('onnx_fp32')
            self.assertIsInstance(error.exception.__cause__,ProviderFailure)

    def test_spinning_setting_and_cache_version_are_explicit(self):
        entries={}
        options=SimpleNamespace(add_session_config_entry=lambda k,v:entries.update({k:v}))
        runtime=SimpleNamespace(SessionOptions=lambda:options,
            ExecutionMode=SimpleNamespace(ORT_SEQUENTIAL=0),GraphOptimizationLevel=SimpleNamespace(ORT_ENABLE_ALL=0),
            InferenceSession=lambda *a,**k:SimpleNamespace(get_inputs=lambda:[]))
        with patch('transformers.AutoTokenizer.from_pretrained',return_value=object()), \
             patch.object(ob,'validate_artifact',return_value={'entry':'fixture.onnx'}), \
             patch.dict('sys.modules',{'onnxruntime':runtime}), \
             patch.dict(os.environ,RERANK_ONNX_SPINNING='false',RERANK_BACKEND='onnx_fp32'), \
             patch.object(ob,'artifact_identity',return_value={'hash':'x'}):
            ob.ONNXReranker('onnx_fp32')
            self.assertEqual(entries,{'session.intra_op.allow_spinning':'0','session.inter_op.allow_spinning':'0'})
            disabled=rr.cache_version([])
            with patch.dict(os.environ,RERANK_ONNX_SPINNING='true'):
                self.assertNotEqual(disabled,rr.cache_version([]))
            with patch.dict(os.environ,RERANK_ONNX_SPINNING='invalid'):
                with self.assertRaises(rr.RerankerUnavailable):ob.ONNXReranker('onnx_fp32')

    def scorer(self):
        scorer=ob.ONNXReranker.__new__(ob.ONNXReranker)
        class Tokenizer:
            def __call__(self,pairs,**kwargs):
                if kwargs.get('truncation') is False:return {'input_ids':[[0]*len(text) for _,text in pairs]}
                assert kwargs['max_length']==512 and kwargs['truncation'] is True
                assert kwargs['return_tensors']=='np'
                return {'input_ids':np.array([[min(512,len(text))] for _,text in pairs]),'unused':np.ones((len(pairs),1))}
        scorer.tokenizer=Tokenizer()
        scorer.inputs={'input_ids'}
        scorer.session=SimpleNamespace(run=lambda _,feeds:[feeds['input_ids'].astype(np.float32)])
        return scorer

    def test_empty_order_batches_and_same_truncation(self):
        scorer=self.scorer()
        with patch.dict(os.environ,RERANK_BATCH_SIZE='2',RERANK_LENGTH_BUCKETS='true'):
            self.assertEqual(scorer.score_texts('q',['long text','x','abc']),[9.,1.,3.])
            self.assertEqual(scorer.score_texts('q',[]),[])
            self.assertEqual(scorer.score_texts('q',['x'*600]),[512.])
            with self.assertRaises(rr.RerankerUnavailable):scorer.score_texts('q',['x'*600],strict=True)

    def test_invalid_outputs_and_batch(self):
        scorer=self.scorer()
        scorer.session.run=lambda *_:[np.array([[np.nan]])]
        with self.assertRaises(rr.RerankerUnavailable):scorer.score_texts('q',['x'])
        with patch.dict(os.environ,RERANK_BATCH_SIZE='0'):
            with self.assertRaises(ValueError):scorer.score_texts('q',['x'])


if __name__=='__main__':unittest.main()
