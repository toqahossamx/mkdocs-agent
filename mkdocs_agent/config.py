from pathlib import Path
import os
ROOT = Path(__file__).resolve().parent.parent
REPO = ROOT / 'data' / 'mkdocs'
DB = ROOT / 'vector_db'
EVIDENCE = ROOT / 'evidence'
LLM = os.getenv('MKDOCS_LLM', 'qwen3:4b-instruct')
EMBED = 'nomic-embed-text'
RERANKER = 'cross-encoder/ms-marco-MiniLM-L6-v2'
CLIP = 'clip-ViT-B-32'
TEXT_COLLECTION = 'mkdocs_text'
IMAGE_COLLECTION = 'mkdocs_images'
TOP_BRANCH = 10
TOP_FINAL = 5
MAX_TOKENS = 400  # reranker tokenizer; leaves room for question and special tokens
MIN_TOKENS = 60
PERCENTILE = 90
