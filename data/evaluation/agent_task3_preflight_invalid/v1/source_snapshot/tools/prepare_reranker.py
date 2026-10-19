from huggingface_hub import snapshot_download
from ranking.reranker import MODEL_ID, REVISION, MODEL_DIR
if __name__ == '__main__':
    snapshot_download(MODEL_ID,revision=REVISION,local_dir=str(MODEL_DIR),allow_patterns=['config.json','model.safetensors','tokenizer.json','tokenizer_config.json','special_tokens_map.json','sentencepiece.bpe.model'])
