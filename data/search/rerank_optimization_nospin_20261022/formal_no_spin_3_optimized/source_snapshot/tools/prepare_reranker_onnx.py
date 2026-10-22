"""Export local BGE to dynamic-shape ONNX FP32 and AVX2-safe dynamic INT8."""
import argparse
import gc
import importlib.metadata
import json
from pathlib import Path
from datetime import datetime, timezone

from ranking.onnx_backend import ARTIFACT_DIR, file_hash
from ranking.reranker import MODEL_DIR, MODEL_ID, REVISION


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--quantize-only', action='store_true')
    args = parser.parse_args()
    import torch
    import onnx
    from transformers import AutoTokenizer, AutoModelForSequenceClassification
    from onnxruntime.quantization import quantize_dynamic, QuantType
    torch.set_num_threads(4)
    ARTIFACT_DIR.mkdir(parents=True, exist_ok=True)
    fp32 = ARTIFACT_DIR / 'model.fp32.onnx'
    int8 = ARTIFACT_DIR / 'model.int8.onnx'
    if int8.exists():
        raise FileExistsError('INT8 export exists; do not overwrite verified artifacts or manifests')
    if not args.quantize_only:
        if fp32.exists():
            raise FileExistsError('Export exists; preserve it or select quantize-only')
        tokenizer = AutoTokenizer.from_pretrained(str(MODEL_DIR), local_files_only=True, trust_remote_code=False)
        model = AutoModelForSequenceClassification.from_pretrained(str(MODEL_DIR), local_files_only=True,
                    trust_remote_code=False, use_safetensors=True, attn_implementation='eager').eval()
        class Wrapper(torch.nn.Module):
            def __init__(self, model):
                super().__init__()
                self.model = model
            def forward(self, input_ids, attention_mask):
                return self.model(input_ids=input_ids, attention_mask=attention_mask).logits
        example = tokenizer([('宝宝奶锅', '标题：304不锈钢奶锅'), ('奶瓶', '标题：玻璃奶瓶')], padding=True, return_tensors='pt')
        print('Exporting local FP32 model (opset17, dynamic batch/sequence)...', flush=True)
        with torch.inference_mode():
            torch.onnx.export(Wrapper(model), (example['input_ids'], example['attention_mask']), str(fp32),
                              dynamo=False, opset_version=17, input_names=['input_ids','attention_mask'],
                              output_names=['logits'], dynamic_axes={'input_ids':{0:'batch',1:'sequence'},
                              'attention_mask':{0:'batch',1:'sequence'}, 'logits':{0:'batch'}})
        onnx.checker.check_model(str(fp32))
        del model
        gc.collect()
    sources = {p.name: file_hash(p) for p in sorted(MODEL_DIR.iterdir()) if p.is_file()}
    base = dict(format_version=1, model=MODEL_ID, revision=REVISION, max_length=512, opset=17,
                source_files=sources, created_at=datetime.now(timezone.utc).isoformat(),
                packages={n:importlib.metadata.version(n) for n in ('onnx','onnxruntime','torch','transformers')})
    (ARTIFACT_DIR / 'onnx_fp32.json').write_text(json.dumps(dict(base, backend='onnx_fp32', entry=fp32.name,
                             files={fp32.name:file_hash(fp32)}), indent=2), encoding='utf-8')
    print('Quantizing MatMul/Gemm weights: per-channel, reduced range for AVX2...', flush=True)
    # Passing a ModelProto uses ORT's temporary ASCII path for shape inference;
    # ONNX's path-based C++ helper cannot handle this Windows workspace's Unicode name.
    quantize_dynamic(onnx.load(str(fp32)), str(int8), weight_type=QuantType.QInt8, per_channel=True,
                     reduce_range=True, op_types_to_quantize=['MatMul','Gemm'],
                     extra_options={'MatMulConstBOnly':True})
    onnx.checker.check_model(str(int8))
    (ARTIFACT_DIR / 'onnx_int8.json').write_text(json.dumps(dict(base, backend='onnx_int8', entry=int8.name,
                  quantization=dict(per_channel=True,reduce_range=True,weight_type='QInt8',ops=['MatMul','Gemm']),
                  files={int8.name:file_hash(int8)}), indent=2), encoding='utf-8')
    print('Verified export files and wrote artifact manifests.', flush=True)


if __name__ == '__main__':
    main()
