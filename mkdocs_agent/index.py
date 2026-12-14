"""Build a persistent text collection from the official MkDocs repository."""
import argparse, hashlib, json, subprocess
import chromadb
from .config import REPO, DB, TEXT_COLLECTION, EMBED, EVIDENCE
from .chunking import split_headings, semantic_chunks, clean, Section
from .models import embed_batch, count_tokens

def client():
    return chromadb.PersistentClient(path=str(DB))

def source_commit():
    return subprocess.check_output(['git','-C',str(REPO),'rev-parse','HEAD'], text=True).strip()

def build(mode='hybrid'):
    docs=REPO/'docs'/'user-guide'
    if not docs.is_dir(): raise RuntimeError('Run setup.cmd to clone the official MkDocs repository.')
    commit=source_commit()
    records=[]
    for path in sorted(docs.glob('*.md')):
        text=path.read_text(encoding='utf-8')
        sections=split_headings(text) if mode!='fixed' else [Section(path.stem,text)]
        for si, section in enumerate(sections):
            if mode=='fixed':
                from .models import tokenizer
                tok=tokenizer(); ids=tok.encode(section.text,add_special_tokens=False,verbose=False)
                chunks=[tok.decode(ids[i:i+400],skip_special_tokens=True) for i in range(0,len(ids),400)]
            else:
                chunks=semantic_chunks(section,lambda xs: embed_batch(xs,'clustering'),count_tokens,mode)
            for ci, raw in enumerate(chunks):
                heading=section.heading
                source=f'docs/user-guide/{path.name}'
                ident=hashlib.sha256(f'{commit}:{mode}:{source}:{si}:{ci}'.encode()).hexdigest()[:20]
                content=f'{path.stem} | {heading}\n\n{raw}'
                records.append(dict(id=ident, original=content, cleaned=f'{path.stem} | {heading}\n\n{clean(raw)}', metadata={'source':source,'heading':heading,'url':f'https://github.com/mkdocs/mkdocs/blob/{commit}/{source}','tokens':count_tokens(content),'commit':commit}))
        print(f'Processed {path.name}: {len(records)} total chunks',flush=True)
    if not records: raise RuntimeError('No Markdown chunks found.')
    db=client(); name=TEXT_COLLECTION if mode=='hybrid' else TEXT_COLLECTION+'_'+mode
    # Embed before replacing index so failures do not destroy the old collection.
    vectors=embed_batch([r['cleaned'] for r in records])
    if name in [c.name if hasattr(c,'name') else c for c in db.list_collections()]: db.delete_collection(name)
    col=db.create_collection(name,embedding_function=None,configuration={'hnsw':{'space':'cosine'}},metadata={'model':EMBED,'commit':commit,'mode':mode})
    for i in range(0,len(records),64):
        rs=records[i:i+64]
        col.add(ids=[r['id'] for r in rs],documents=[r['original'] for r in rs],embeddings=vectors[i:i+64],metadatas=[dict(r['metadata'],cleaned=r['cleaned']) for r in rs])
    EVIDENCE.mkdir(exist_ok=True)
    report={'commit':commit,'mode':mode,'chunks':len(records),'embedding_model':EMBED,'dimensions':len(vectors[0]),'max_tokens':max(r['metadata']['tokens'] for r in records),'over_400_tokens':sum(r['metadata']['tokens']>400 for r in records),'collection':name}
    (EVIDENCE/f'index_{mode}.json').write_text(json.dumps(report,indent=2),encoding='utf-8')
    print(json.dumps(report,indent=2))

if __name__=='__main__':
    p=argparse.ArgumentParser(); p.add_argument('--mode',choices=['hybrid','heading','fixed'],default='hybrid'); build(p.parse_args().mode)
