"""Generate genuine assignment evidence by executing the agent and retrieval."""
import argparse, json, time
from pathlib import Path
from mkdocs_agent.config import EVIDENCE
from mkdocs_agent.agent import run_agent, export_graph
from mkdocs_agent.retrieval import retriever

CASES=[
    {'question':'How do I add a page to the navigation?','tools':['search_mkdocs_docs']},
    {'question':"What's today's date?",'tools':['get_time']},
    {'question':'Give me the copyright line for my mkdocs.yml with the current year.','tools':['search_mkdocs_docs','get_time']},
    {'question':'Hi, what can you help me with?','tools':[]},
    {'question':'What does use_directory_urls do in mkdocs.yml?','tools':['search_mkdocs_docs']},
    {'question':'How can I organize pages into nested categories?','tools':['search_mkdocs_docs']},
]
# Initial relevance labels: human-reviewable file/heading hints, not established ground truth.
RELEVANCE=[('How do I add a page to the navigation?', ['writing-your-docs','configuration'], ['nav','navigation']),('What does use_directory_urls do?', ['configuration'], ['use_directory_urls']),('How do I preview the website locally?', ['cli','getting-started'], ['serve']),('How do I change the theme?', ['choosing-your-theme','configuration'], ['theme']),('How do I add a copyright notice?', ['configuration'], ['copyright']),('How do I configure a plugin?', ['configuration','plugins'], ['plugins']),('How can I configure Markdown extensions?', ['configuration'], ['markdown_extensions','markdown extensions'])]

def save_json(path,data):
    path.write_text(json.dumps(data,indent=2,ensure_ascii=False,default=str),encoding='utf-8')

def run_cases(images=False,repeat=1):
    EVIDENCE.mkdir(exist_ok=True); export_graph(); results=[]
    cases=CASES+([{'question':'Show me a screenshot of an MkDocs theme.','tools':['search_mkdocs_images']}] if images else [])
    for rep in range(repeat):
        for case in cases:
            q=case['question']; print(f'Run {rep+1}: {q}',flush=True)
            try:
                r=run_agent(q,enable_images=images); r.pop('messages',None)
                called=[c['name'] for m in r['trace'] for c in m.get('tool_calls',[])]
                r['tool_errors']=[m['content'] for m in r['trace'] if m.get('status')=='error']
                r.update(expected_tools=case['tools'],called_tools=called,tool_selection_correct=set(called)==set(case['tools']),repeat=rep+1)
            except Exception as exc:
                r={'question':q,'expected_tools':case['tools'],'error':repr(exc),'tool_selection_correct':False,'repeat':rep+1}
            results.append(r); save_json(EVIDENCE/'agent_traces.json',results)
    lines=['# Executed agent traces','', 'These are actual runtime outputs; correctness of the answer and relevance of sources still require manual review.','']
    for r in results:
        lines += [f"## {r['question']}",f"- Expected tools: {r['expected_tools']}",f"- Actual tools: {r.get('called_tools',[])}",f"- Tool selection correct: {r['tool_selection_correct']}"]
        if 'error' in r: lines += [f"- ERROR: {r['error']}",'']; continue
        for error in r['tool_errors']:
            lines.append(f"- Tool execution failed: {error}")
        for m in r['trace']:
            for c in m.get('tool_calls',[]): lines += [f"- Tool call: `{c['name']}` arguments: `{json.dumps(c['args'],ensure_ascii=False)}`"]
        lines += ['',f"**Final answer:** {r['answer']}",'']
        for trace in r['retrieval']:
            lines += [f"**Retrieval query:** {trace['query']}",f"**Rewritten query:** {trace['rewritten_query']}",f"**Candidates:** {trace['raw_candidates']} → {trace['unique_candidates']} unique",'']
            for chunk in trace['final_chunks']:
                lines += [f"### {chunk['metadata']['heading']}",chunk['metadata']['url'],'',chunk['text'],'']
        if not r['retrieval']: lines += ['No text retrieval results were recorded.','']
        for img in r['images']: lines += [f"- Image: {img['url']} (distance {img['cosine_distance']:.4f})"]
        lines += ['---','']
    accuracy=sum(r['tool_selection_correct'] for r in results)/len(results)
    lines.insert(3,f'Tool-selection accuracy (exact set match): {accuracy:.1%} over {len(results)} runs.')
    (EVIDENCE/'agent_traces.md').write_text('\n'.join(lines),encoding='utf-8'); print(f'Tool selection accuracy: {accuracy:.1%}')
    if any('error' in r or r['tool_errors'] or not r['answer'].strip() for r in results):
        raise SystemExit('Execution errors or empty answers. Inspect evidence/agent_traces.md.')

def ablation(modes):
    EVIDENCE.mkdir(exist_ok=True); results=[]
    for mode in modes:
        ret=retriever(mode)
        for strategy in (['semantic','hybrid','rewritten','full'] if mode=='hybrid' else ['semantic']):
            for question,files,terms in RELEVANCE:
                print(f'{mode}/{strategy}: {question}',flush=True)
                try:
                    trace=ret.search(question,strategy)
                    # File + heading/text hint is a proxy; replace with manually judged labels for rigorous evaluation.
                    ranks=[i for i,d in enumerate(trace['final_chunks'],1) if any(f in d['metadata']['source'] for f in files) and any(t.lower() in (d['metadata']['heading']+' '+d['text']).lower() for t in terms)]
                    results.append({'mode':mode,'strategy':strategy,'question':question,'hit_at_5':int(bool(ranks)),'precision_at_5':len(ranks)/5,'rr':1/ranks[0] if ranks else 0,'seconds':trace['seconds'],'trace':trace})
                except Exception as exc: results.append({'mode':mode,'strategy':strategy,'question':question,'error':repr(exc)})
                save_json(EVIDENCE/'retrieval_ablation.json',results)
    lines=['# Retrieval ablation','', 'Relevance uses provisional file and term heuristics (proxy metrics), not expert annotations. Review individual chunks before claiming quality improvement. Non-reranked hybrid baselines use round-robin, never RRF.','', '| Chunking | Retrieval | Successful runs | Hit@5 | Precision@5 | MRR | Mean seconds |','|---|---|---:|---:|---:|---:|---:|']
    for mode,strategy in sorted(set((r['mode'],r['strategy']) for r in results)):
        group=[r for r in results if r['mode']==mode and r['strategy']==strategy and 'error' not in r]
        if group:
            avg=lambda key:sum(r[key] for r in group)/len(group)
            lines.append(f"| {mode} | {strategy} | {len(group)} | {avg('hit_at_5'):.3f} | {avg('precision_at_5'):.3f} | {avg('rr'):.3f} | {avg('seconds'):.2f} |")
    (EVIDENCE/'retrieval_ablation.md').write_text('\n'.join(lines),encoding='utf-8')

if __name__=='__main__':
    p=argparse.ArgumentParser(); p.add_argument('--images',action='store_true'); p.add_argument('--repeat',type=int,default=1); p.add_argument('--ablation',action='store_true'); p.add_argument('--compare-chunking',action='store_true'); a=p.parse_args()
    if a.ablation: ablation(['hybrid','heading','fixed'] if a.compare_chunking else ['hybrid'])
    else: run_cases(a.images,a.repeat)
