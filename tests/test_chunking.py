from mkdocs_agent.chunking import split_headings, units, clean, semantic_chunks, Section, split_large, Unit

def test_headings_ignore_fenced_code():
    doc='# Main\nintro\n## Nav\n```yaml\n# not a heading\nnav:\n  - Home: index.md\n```\n## Theme\ntext'
    sections=split_headings(doc)
    assert [s.heading for s in sections]==['Main','Main > Nav','Main > Theme']
    assert '# not a heading' in sections[1].text
    assert units(sections[1].text)[0].protected

def test_clean_preserves_code_and_identifiers():
    raw='Read [guide](https://example.com) and `use_directory_urls`.\n\n```yaml\nnav:\n  - Home: index.md\n```'
    c=clean(raw)
    assert 'https://example.com' not in c and 'guide' in c
    assert '`use_directory_urls`' in c and '  - Home: index.md' in c

def test_semantic_split_with_mock_embeddings():
    # Separate sufficiently long prose units, with a synthetic semantic shift.
    s=Section('Topic','First '+('word '*65)+'.\n\nSecond '+('word '*65)+'.\n\nThird '+('word '*65)+'.')
    chunks=semantic_chunks(s,lambda texts:[[1,0],[1,0],[0,1]],lambda t:len(t.split()))
    assert len(chunks)==2 and 'Third' in chunks[1]

def test_fallback_long_word():
    out=split_large(Unit('x'*80),len,15)
    assert ''.join(u.text for u in out)=='x'*80 and max(map(lambda u:len(u.text),out))<=15

def test_protected_code_kept():
    text='```yaml\n'+('  x: y\n'*500)+'```'
    result=semantic_chunks(Section('Config',text),lambda _:[],lambda t:len(t.split()))
    assert result==[text]
