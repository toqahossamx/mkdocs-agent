"""CLIP image index, separate embedding space from Nomic text collection."""
import argparse, hashlib, json
from functools import lru_cache
from PIL import Image
from .config import REPO, IMAGE_COLLECTION, CLIP, EVIDENCE
from .index import client, source_commit

@lru_cache(maxsize=1)
def model():
    from sentence_transformers import SentenceTransformer
    return SentenceTransformer(CLIP,device='cpu')

def build_images():
    base=REPO/'docs'/'img'; commit=source_commit()
    paths=sorted(p for p in base.rglob('*') if p.suffix.lower() in {'.png','.jpg','.jpeg','.webp','.gif','.bmp','.tiff','.ico'})
    records=[]; vectors=[]; skipped=[]
    for p in paths:
        try:
            with Image.open(p) as img:
                v=model().encode([img.convert('RGB')],normalize_embeddings=True,show_progress_bar=False)[0].tolist()
            rel=p.relative_to(REPO).as_posix(); records.append({'path':rel,'url':f'https://github.com/mkdocs/mkdocs/blob/{commit}/{rel}','commit':commit}); vectors.append(v)
        except Exception as exc: skipped.append({'file':str(p),'error':str(exc)})
    if not records: raise RuntimeError(f'No image embeddings created. Errors: {skipped}')
    db=client()
    if IMAGE_COLLECTION in [c.name if hasattr(c,'name') else c for c in db.list_collections()]: db.delete_collection(IMAGE_COLLECTION)
    col=db.create_collection(IMAGE_COLLECTION,embedding_function=None,configuration={'hnsw':{'space':'cosine'}},metadata={'model':CLIP,'commit':commit})
    col.add(ids=[hashlib.sha256(r['path'].encode()).hexdigest()[:20] for r in records],embeddings=vectors,documents=[r['path'] for r in records],metadatas=records)
    EVIDENCE.mkdir(exist_ok=True)
    report={'model':CLIP,'commit':commit,'indexed':len(records),'dimensions':len(vectors[0]),'skipped':skipped,'unsupported_files':[p.relative_to(REPO).as_posix() for p in base.rglob('*') if p.is_file() and p not in paths]}
    (EVIDENCE/'image_index.json').write_text(json.dumps(report,indent=2),encoding='utf-8'); print(json.dumps(report,indent=2))

def search_images(query,k=3):
    col=client().get_collection(IMAGE_COLLECTION,embedding_function=None)
    if not col.count(): return []
    vector=model().encode([query],normalize_embeddings=True,show_progress_bar=False)[0].tolist()
    found=col.query(query_embeddings=[vector],n_results=min(k,col.count()),include=['metadatas','distances'])
    return [dict(m,cosine_distance=float(d)) for m,d in zip(found['metadatas'][0],found['distances'][0])]

if __name__=='__main__':
    parser=argparse.ArgumentParser(); parser.add_argument('--query'); args=parser.parse_args()
    if args.query: print(json.dumps(search_images(args.query),indent=2))
    else: build_images()
