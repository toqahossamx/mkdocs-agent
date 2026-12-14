import streamlit as st
from langchain_core.messages import HumanMessage, AIMessage
from mkdocs_agent.config import REPO, LLM
from mkdocs_agent.agent import run_agent

st.set_page_config(page_title='MkDocs Guide Agent',page_icon='📘',layout='wide')
st.title('MkDocs Guide Agent')
st.caption('Local agentic RAG · heading + semantic chunks · three retrieval branches · cross-encoder')
with st.sidebar:
    st.write('LLM: '+LLM)
    images=st.checkbox('Enable CLIP screenshot tool (requires image index)',value=False)
    traces=st.checkbox('Show retrieval and agent traces',value=True)
    if st.button('Clear conversation'):
        st.session_state.turns=[]; st.rerun()
    st.markdown('**Try:** How do I add a page to the navigation?\n\nWhat is today’s date?\n\nGive me the copyright line for my mkdocs.yml with the current year.')
if 'turns' not in st.session_state: st.session_state.turns=[]
def display(result):
    with st.chat_message('user'): st.markdown(result['question'])
    with st.chat_message('assistant'):
        st.markdown(result['answer'])
        for step in result['trace']:
            if step.get('name') == 'search_mkdocs_images' and step.get('status') == 'error':
                st.error('Screenshot search failed. '+step['content'])
        for img in result['images']:
            path=REPO/img['path']
            if path.is_file(): st.image(str(path),caption=img['path'],width=500)
            st.markdown(f"[Original screenshot]({img['url']})")
        st.caption(f"Response time: {result['seconds']} s")
        for ret in result['retrieval']:
            with st.expander('Retrieved sources and context'):
                for d in ret['final_chunks']:
                    st.markdown(f"**{d['metadata']['heading']}** · [source]({d['metadata']['url']})")
                    st.code(d['text'],language='markdown')
            if traces:
                with st.expander('Retrieval trace: query, branch results, duplicates and reranking'):
                    st.json({k:v for k,v in ret.items() if k!='final_chunks'})
        if traces:
            with st.expander('LangGraph execution trace'): st.json(result['trace'])
for turn in st.session_state.turns: display(turn)
if q:=st.chat_input('Ask about MkDocs…'):
    history=[]
    # Keep only recent human/final-answer pairs; no dangling historical tool calls.
    for turn in st.session_state.turns[-2:]: history.extend([HumanMessage(content=turn['question']),AIMessage(content=str(turn['answer'])[:1500])])
    try:
        with st.spinner('Running local agent and tools…'):
            result=run_agent(q,history,images)
        result.pop('messages',None); st.session_state.turns.append(result); display(result)
    except Exception as exc:
        st.error(f'{type(exc).__name__}: {exc}'); st.info('Check Ollama is running and text index exists. See README for setup.')
