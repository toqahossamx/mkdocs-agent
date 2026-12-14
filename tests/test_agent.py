"""Offline checks for the diagram and retrieval pipeline."""
from mkdocs_agent import retrieval
from mkdocs_agent.agent import make_graph


def test_compiled_graph_matches_diagram():
    edges = make_graph().get_graph().edges
    assert {(e.source, e.target) for e in edges} == {
        ('__start__', 'agent'), ('agent', 'tools'), ('tools', 'agent'),
        ('agent', '__end__'), ('agent', 'finalize'), ('finalize', '__end__')
    }


def test_rerank_every_unique_candidate(monkeypatch):
    searcher = object.__new__(retrieval.Retriever)
    searcher.records = {i: {'id': i, 'text': i} for i in 'abcd'}
    searcher.semantic = lambda q: [{'id': i} for i in ('ab' if q == 'original' else 'cd')]
    searcher.keyword = lambda q: [{'id': 'b'}, {'id': 'c'}]
    monkeypatch.setattr(retrieval, 'rewrite', lambda q: 'rewrite')

    class Scorer:
        def predict(self, pairs, **kwargs):
            assert pairs == [('original', i) for i in 'abcd']
            return [1, 3, 2, 4]

    monkeypatch.setattr(retrieval, 'reranker', Scorer)
    result = searcher.search('original', k=2)
    assert result['duplicates_removed'] == 2
    assert [d['id'] for d in result['final_chunks']] == ['d', 'b']
