"""Additional exact FP32 Transformer fusions, preserving raw exports and original weights."""
import gc
import argparse
import json
from pathlib import Path

from ranking.onnx_backend import ARTIFACT_DIR, file_hash, validate_artifact
from evaluation.search_dataset import now


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--quantize-only',action='store_true')
    args=parser.parse_args()
    import onnx
    from onnxruntime.transformers.optimizer import optimize_model
    from onnxruntime.transformers.fusion_options import FusionOptions
    from onnxruntime.quantization import quantize_dynamic, QuantType
    original=validate_artifact('onnx_fp32')
    target=ARTIFACT_DIR.parent/'onnx_optimized'
    if args.quantize_only:
        manifest=json.loads((target/'onnx_fp32.json').read_text(encoding='utf-8'))
        fp32=target/manifest['entry']
        if file_hash(fp32)!=manifest['files'][fp32.name]:
            raise ValueError('Optimized FP32 artifact hash mismatch')
        original={k:v for k,v in manifest.items() if k not in ('files','entry','backend')}
        fused=original['graph_optimization']['fused_operators']
        return quantize(target,fp32,original,fused)
    target.mkdir(exist_ok=False)
    options=FusionOptions('bert')
    options.enable_embed_layer_norm=False  # Keep XLM-R's original positional-embedding computation.
    options.enable_gelu_approximation=False
    options.use_raw_attention_mask(True)
    print('Fusing exact Attention/GELU/SkipLayerNorm patterns; no text/length changes...',flush=True)
    optimizer=optimize_model(onnx.load(str(ARTIFACT_DIR/original['entry'])),model_type='bert',num_heads=12,
                             hidden_size=768,optimization_options=options,opt_level=0,use_gpu=False)
    fused=optimizer.get_fused_operator_statistics()
    fp32=target/'model.fp32.onnx'
    optimizer.save_model_to_file(str(fp32))
    onnx.checker.check_model(str(fp32))
    del optimizer
    gc.collect()
    original.pop('files');original.pop('entry');original.pop('backend')
    original.update(created_at=now(),graph_optimization=dict(fused_operators=fused,gelu_approximation=False,
                    embed_layer_norm_fusion=False,raw_attention_mask=True))
    (target/'onnx_fp32.json').write_text(json.dumps(dict(original,backend='onnx_fp32',entry=fp32.name,
                              files={fp32.name:file_hash(fp32)}),indent=2),encoding='utf-8')
    quantize(target,fp32,original,fused)


def quantize(target,fp32,original,fused):
    import onnx
    from onnxruntime.quantization import quantize_dynamic, QuantType
    int8=target/'model.int8.onnx'
    if int8.exists() or (target/'onnx_int8.json').exists():
        raise FileExistsError('Refusing to overwrite INT8 artifacts')
    quantize_dynamic(onnx.load(str(fp32)),str(int8),weight_type=QuantType.QInt8,per_channel=True,
                     reduce_range=True,op_types_to_quantize=['MatMul','Gemm','Attention'],
                     extra_options={'MatMulConstBOnly':True,'DefaultTensorType':onnx.TensorProto.FLOAT})
    onnx.checker.check_model(str(int8))
    (target/'onnx_int8.json').write_text(json.dumps(dict(original,backend='onnx_int8',entry=int8.name,
                     files={int8.name:file_hash(int8)},quantization=dict(per_channel=True,reduce_range=True,
                     weight_type='QInt8',ops=['MatMul','Gemm','Attention'])),indent=2),encoding='utf-8')
    print('Optimized artifact manifests complete: '+str(fused),flush=True)


if __name__=='__main__':main()
