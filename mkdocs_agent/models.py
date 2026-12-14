from functools import lru_cache
from langchain_ollama import ChatOllama, OllamaEmbeddings
from .config import LLM, EMBED, RERANKER

@lru_cache(maxsize=1)
def llm():
    return ChatOllama(model=LLM, temperature=0, num_ctx=8192, num_predict=700)

@lru_cache(maxsize=1)
def embedder():
    return OllamaEmbeddings(model=EMBED)

def embed_batch(texts, prefix='search_document'):
    result=[]
    for i in range(0,len(texts),24):
        result.extend(embedder().embed_documents([f'{prefix}: {s}' for s in texts[i:i+24]]))
    return result

def query_vector(text):
    return embedder().embed_query('search_query: '+text)

@lru_cache(maxsize=1)
def tokenizer():
    from transformers import AutoTokenizer
    return AutoTokenizer.from_pretrained(RERANKER)

def count_tokens(text):
    return len(tokenizer().encode(text, add_special_tokens=False, verbose=False))

@lru_cache(maxsize=1)
def reranker():
    from sentence_transformers import CrossEncoder
    return CrossEncoder(RERANKER, device='cpu', max_length=512)
