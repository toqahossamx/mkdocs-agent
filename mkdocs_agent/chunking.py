"""Markdown-aware structural + semantic chunking. Original text is retained."""
import re
from dataclasses import dataclass
import numpy as np
from .config import MAX_TOKENS, MIN_TOKENS, PERCENTILE

FENCE = re.compile(r'^\s{0,3}(`{3,}|~{3,})')
HEADING = re.compile(r'^\s{0,3}(#{1,6})\s+(.+?)\s*#*\s*$')

@dataclass
class Section:
    heading: str
    text: str

@dataclass
class Unit:
    text: str
    protected: bool = False

def split_headings(text):
    """Keep heading hierarchy; never interpret a fenced code line as a heading."""
    headings, sections, body = [], [], []
    fence = None
    def flush():
        if ''.join(body).strip():
            sections.append(Section(' > '.join(h for _, h in headings) or 'Introduction', ''.join(body).strip('\n')))
        body.clear()
    for line in text.splitlines(keepends=True):
        m = FENCE.match(line)
        if m:
            marker = m.group(1)
            if fence is None:
                fence = marker
            elif marker[0] == fence[0] and len(marker) >= len(fence) and not line[m.end():].strip():
                fence = None
            body.append(line)
            continue
        h = HEADING.match(line.rstrip('\r\n')) if fence is None else None
        if h:
            flush()
            level = len(h.group(1))
            headings = [(n, s) for n, s in headings if n < level] + [(level, h.group(2))]
        else:
            body.append(line)
    flush()
    return sections

def units(text):
    """Split prose into sentence-like units; keep fenced blocks, indented blocks,
    list blocks and tables together. Technical blocks are atomic where possible."""
    result, prose, block = [], [], []
    fence = None
    kind = None
    def flush_prose():
        raw = ''.join(prose).strip('\n')
        if raw.strip():
            for s in re.split(r'(?<=[.!?])\s+(?=[A-Z])|\n\s*\n', raw):
                if s.strip(): result.append(Unit(s.strip()))
        prose.clear()
    def flush_block():
        if block: result.append(Unit(''.join(block).strip('\n'), True))
        block.clear()
    for line in text.splitlines(keepends=True):
        m = FENCE.match(line)
        if fence is not None:
            block.append(line)
            if m and m.group(1)[0] == fence[0] and len(m.group(1)) >= len(fence) and not line[m.end():].strip():
                fence = None
                flush_block()
            continue
        if m:
            flush_prose(); flush_block(); kind = None
            fence = m.group(1); block.append(line); continue
        special = ('indent' if line.startswith(('    ', '\t')) else 'table' if line.lstrip().startswith('|') else 'list' if re.match(r'^\s*(?:[-*+]\s|\d+\.\s)', line) else None)
        if special or (kind and not line.strip()):
            flush_prose()
            if kind and special and special != kind and {kind, special} != {'list', 'indent'}:
                flush_block()
            kind = special or kind; block.append(line); continue
        if block: flush_block()
        kind = None
        prose.append(line)
    flush_block(); flush_prose()
    return result

def clean(text):
    """Normalize prose only. Never strip code, inline code, or technical symbols."""
    out = []
    for unit in units(text):
        if unit.protected:
            out.append(unit.text)
            continue
        # Preserve inline code by cleaning only text outside backticks.
        parts = re.split(r'(`+[^`\n]+`+)', unit.text)
        for i in range(0, len(parts), 2):
            p = parts[i]
            p = re.sub(r'!?\[([^\]]*)\]\([^\n)]*\)', r'\1', p)
            p = re.sub(r'^\s*\[([^\]]+)\]:\s*\S+.*$', r'\1', p, flags=re.M)
            p = re.sub(r'^\s*!!!\s+(\w+)\s*(.*)$', r'\1: \2', p, flags=re.M)
            p = re.sub(r'</?(?:div|span|p|br|a|em|strong|img)\b[^>]*>', '', p, flags=re.I)
            parts[i] = re.sub(r'[ \t]+', ' ', p)
        out.append(''.join(parts).strip())
    return '\n\n'.join(out)

def split_large(unit, count, limit):
    """Size fallback for long prose; preserve unusually large technical blocks
    as one original chunk and flag their potential reranker truncation."""
    if count(unit.text) <= limit or unit.protected: return [unit]
    for sep in ('\n\n', '\n', ' '):
        if sep in unit.text:
            pieces = unit.text.split(sep)
            if len(pieces) > 1:
                result, buf = [], ''
                for p in pieces:
                    if not p: continue
                    cand = (buf + sep + p) if buf else p
                    if count(cand) > limit and buf:
                        result.extend(split_large(Unit(buf), count, limit)); buf = p
                    else: buf = cand
                if buf: result.extend(split_large(Unit(buf), count, limit) if count(buf)>limit and buf!=unit.text else [Unit(buf)])
                return result
    # Unusually long unbroken text: split at character boundaries, without losing text.
    text, out = unit.text, []
    while text:
        lo, hi = 1, len(text)
        while lo < hi:
            mid = (lo+hi+1)//2
            if count(text[:mid]) <= limit: lo=mid
            else: hi=mid-1
        out.append(Unit(text[:lo])); text=text[lo:]
    return out

def semantic_chunks(section, embed, count, mode='hybrid'):
    """embed accepts list[str] and returns vectors; count is tokenizer length."""
    if mode == 'heading': return [section.text]
    us = units(section.text)
    if not us: return []
    # Neighboring units, contextualized by a one-unit buffer on both sides.
    distances = []
    if len(us)>1 and mode=='hybrid':
        windows = ['\n'.join(u.text for u in us[max(0,i-1):i+2]) for i in range(len(us))]
        vectors = np.asarray(embed(windows), dtype=float)
        norms = np.maximum(np.linalg.norm(vectors, axis=1, keepdims=True), 1e-12)
        vectors /= norms
        distances = np.clip(1 - np.sum(vectors[:-1]*vectors[1:], axis=1), 0, 2)
    threshold = float(np.percentile(distances, PERCENTILE)) if len(distances) else float('inf')
    # Avoid forcing a split for short, nearly identical sections.
    boundary = lambda i: bool(i and len(distances) and distances[i-1] >= max(threshold, 0.05))
    chunks, buf = [], []
    limit = max(100, MAX_TOKENS - count(section.heading) - 8)
    def flush():
        if buf: chunks.append('\n\n'.join(buf)); buf.clear()
    for i, u in enumerate(us):
        if mode=='hybrid' and boundary(i) and count('\n\n'.join(buf))>=MIN_TOKENS: flush()
        for part in split_large(u, count, limit):
            candidate = '\n\n'.join(buf+[part.text])
            if buf and count(candidate)>limit: flush()
            buf.append(part.text)
            if count(part.text)>limit: flush()
    flush()
    return chunks
