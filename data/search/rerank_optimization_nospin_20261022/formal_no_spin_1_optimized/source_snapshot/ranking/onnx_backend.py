"""Local-only ONNX scorer with verified, versioned model artifacts."""
import hashlib
import json
import math
import os
from pathlib import Path

from retrieval.performance import measured, span

ARTIFACT_DIR = Path(os.environ.get('RERANK_ONNX_DIR',
    str(Path(__file__).resolve().parents[1] / 'models/reranker/onnx'))).resolve()


def file_hash(path):
    digest = hashlib.sha256()
    with Path(path).open('rb') as stream:
        for block in iter(lambda: stream.read(4 * 1024 * 1024), b''):
            digest.update(block)
    return digest.hexdigest()


def artifact_identity(backend):
    manifest_path = ARTIFACT_DIR / (backend + '.json')
    data = json.loads(manifest_path.read_text(encoding='utf-8'))
    return dict(manifest_sha256=file_hash(manifest_path),
                files=[(name, (ARTIFACT_DIR / name).stat().st_size,
                        (ARTIFACT_DIR / name).stat().st_mtime_ns) for name in sorted(data['files'])])


def validate_artifact(backend):
    from ranking.reranker import MODEL_DIR, MODEL_ID, REVISION, RerankerUnavailable
    try:
        data = json.loads((ARTIFACT_DIR / (backend + '.json')).read_text(encoding='utf-8'))
        if (data['backend'] != backend or data['model'] != MODEL_ID or data['revision'] != REVISION
                or data['max_length'] != 512 or data['format_version'] != 1
                or data['entry'] not in data['files']):
            raise ValueError('Artifact metadata mismatch')
        for folder, hashes in [(ARTIFACT_DIR, data['files']), (MODEL_DIR, data['source_files'])]:
            for name, expected in hashes.items():
                target = (folder / name).resolve()
                if target.parent != folder.resolve() or file_hash(target) != expected:
                    raise ValueError('Artifact checksum mismatch')
        return data
    except (OSError, KeyError, ValueError, TypeError) as exc:
        raise RerankerUnavailable('ONNX artifact missing or incompatible; run tools.prepare_reranker_onnx') from exc


class ONNXReranker:
    def __init__(self, backend):
        from ranking.reranker import MODEL_DIR, RerankerUnavailable
        data = validate_artifact(backend)
        try:
            import onnxruntime as ort
            from transformers import AutoTokenizer
            self.tokenizer = AutoTokenizer.from_pretrained(str(MODEL_DIR), local_files_only=True, trust_remote_code=False)
            threads = int(os.environ.get('RERANK_THREADS', '4'))
            if not 1 <= threads <= 64:
                raise ValueError('RERANK_THREADS must be between 1 and 64')
            options = ort.SessionOptions()
            options.intra_op_num_threads = threads
            options.inter_op_num_threads = 1
            options.execution_mode = ort.ExecutionMode.ORT_SEQUENTIAL
            options.graph_optimization_level = ort.GraphOptimizationLevel.ORT_ENABLE_ALL
            spinning=os.environ.get('RERANK_ONNX_SPINNING','true').lower()
            if spinning not in ('true','false'):raise ValueError('RERANK_ONNX_SPINNING must be true or false')
            for kind in ('intra_op','inter_op'):
                options.add_session_config_entry('session.'+kind+'.allow_spinning','1' if spinning=='true' else '0')
            self.session = ort.InferenceSession(str(ARTIFACT_DIR / data['entry']),
                                              sess_options=options, providers=['CPUExecutionProvider'])
            self.inputs = {i.name for i in self.session.get_inputs()}
        except Exception as exc:
            # ORT uses provider-specific exception classes, not only RuntimeError.
            raise RerankerUnavailable('Requested ONNX backend unavailable; no automatic fallback') from exc

    def score(self, query, products):
        from ranking.reranker import document
        return self.score_texts(query, [document(p) for p in products])

    @measured('rerank.score_texts')
    def score_texts(self, query, texts, strict=False):
        from ranking.reranker import RerankerUnavailable
        pairs = [(query, text) for text in texts]
        if strict and any(len(ids) > 512 for ids in self.tokenizer(pairs, truncation=False)['input_ids']):
            raise RerankerUnavailable('Question plus evidence exceeds reranker token limit; shorten question')
        batch = int(os.environ.get('RERANK_BATCH_SIZE', '4'))
        if not 1 <= batch <= 64:
            raise ValueError('RERANK_BATCH_SIZE must be between 1 and 64')
        bucket = os.environ.get('RERANK_LENGTH_BUCKETS', 'false').lower() == 'true'
        order = sorted(range(len(texts)), key=lambda i: len(texts[i])) if bucket else list(range(len(texts)))
        scores = [0.] * len(texts)
        for start in range(0, len(order), batch):
            ids = order[start:start + batch]
            with span('rerank.tokenize'):
                inputs = self.tokenizer([pairs[i] for i in ids], padding=True, truncation=True,
                                        max_length=512, return_tensors='np')
            with span('rerank.forward'):
                values = self.session.run(None, {k: v for k, v in inputs.items() if k in self.inputs})[0].reshape(-1).tolist()
            if len(values) != len(ids) or any(not math.isfinite(v) for v in values):
                raise RerankerUnavailable('Invalid ONNX scores')
            for i, value in zip(ids, values):
                scores[i] = float(value)
        return scores
