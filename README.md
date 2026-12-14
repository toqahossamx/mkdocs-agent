# MkDocs Guide Agent — local agentic RAG

A Windows project for the [agents-lab practice assignment](https://github.com/halimo22/agents-lab/blob/main/agents_rag_lab.ipynb). Setup downloads the official MkDocs guides and dependencies. Model inference runs locally.

## Local verification on 14 December 2026

Seven tests passed on Python 3.12, including graph topology and reranking after deduplication. The [index report](evidence/index_hybrid.json) records 162 chunks and 768 dimensions. Two chunks exceeded the 400-token target. The largest contained 967 tokens, so the 512-token reranker can miss content near the end.

The [compiled graph](evidence/agent_graph.mmd) matches the diagram below. When the first tool returns only clock data, Qwen classifies the requested output as CLOCK or DOCUMENTATION. For DOCUMENTATION, Qwen extracts a search topic and the agent node creates a search call using that topic. This extra model decision helps recover missed searches and can still misclassify requests.

See the [executed questions, arguments, answers and passages](evidence/agent_traces.md) and [full retrieval records](evidence/agent_traces.json). The [initial run](evidence/baseline.json) matched 3 of 6 expected tool sets. After prompt changes and the clock follow-up check, the final run matched 6 of 6 on the same questions. This measures tool selection on development examples. Answer quality requires separate review.

| Required case | Observed calls | Result | Seconds |
|---|---|---|---:|
| Add a page | search_mkdocs_docs | Retrieved navigation instructions and showed a nav list. Use paths relative to docs_dir, such as about.md. | 102.4 |
| Today's date | get_time | Returned 14 December 2026 in Cairo. | 7.9 |
| Current-year copyright | get_time, search_mkdocs_docs | Retrieved the copyright setting first in the ranking and produced `copyright: "© 2026 Your Project Name"`. The clock supplied the year despite the answer attributing it to source 1. | 77.8 |
| Greeting | None | Described MkDocs help without a search. | 4.9 |

### Review of the two additional answers

The raw answers remain unchanged. The URL answer incorrectly illustrates the false setting. With `use_directory_urls: false`, `about.md` generates `about.html`. With true it generates `about/index.html` linked as `about/`. See the [indexed configuration guide](https://github.com/mkdocs/mkdocs/blob/2862536793b3c67d9d83c33e0dd6d50a791928f8/docs/user-guide/configuration.md#use_directory_urls).

The nested navigation answer omits list markers before the top-level sections. Use this corrected form.

```yaml
nav:
  - User Guide:
      - Getting Started: user-guide/getting-started.md
      - Configuration Options: user-guide/configuration-options.md
  - About:
      - License: about/license.md
      - Release Notes: about/release-notes.md
```

The Streamlit startup and health checks passed. The [CLIP index report](evidence/image_index.json) records 10 raster images with 512-dimensional vectors and no failed embeddings. The loader excludes SVG and Python files. Running `bonus_images.cmd --query "MkDocs dark mode theme screenshot"` returned `mkdocs_theme_dark_mode.png` first (cosine distance 0.6818), followed by the color toggle and light theme. To try it in Streamlit, enable the CLIP screenshot tool in the sidebar.

## Quick start (Windows CMD)

1. Install Git, Ollama and preferably Python 3.12 (3.11 also suitable), if missing. Start Ollama from the Start menu. Close memory-heavy applications on a 16 GB machine. Ensure adequate free disk space for models, Python dependencies and Hugging Face cache.
2. Extract the ZIP, open the `mkdocs-agent` folder in VS Code, and open a CMD terminal there.
3. Run `setup.cmd`. This creates `.venv`, installs libraries, pulls the two Ollama models, clones MkDocs, runs unit tests, and builds the persistent text index. If installation fails on your Python version, install Python 3.12 and recreate only the project's virtual environment. If Ollama is already installed but not running, launch it and retry. Do not run setup as administrator unless a particular installer requires it.
4. Run `evaluate.cmd` for the six sample questions and actual traces. Run `run_app.cmd` to start Streamlit. The reranker downloads automatically on first use.
5. Optional image bonus: run `bonus_images.cmd` to download CLIP and index official screenshots. Enable the image tool in Streamlit, or run `evaluate.cmd --images` to record a real image query.
6. Optional experiments: `evaluate.cmd --ablation`. To compare chunking approaches too, run `.venv\Scripts\python.exe -m mkdocs_agent.index --mode heading` and `.venv\Scripts\python.exe -m mkdocs_agent.index --mode fixed`, then `evaluate.cmd --ablation --compare-chunking`. This uses provisional relevance labels; inspect them manually. `evaluate.cmd --repeat 3` repeats the agent evaluation.

## Deliverable 1 — Chunking method

Hybrid structural-semantic chunking: split Markdown on headings, retain heading hierarchy, divide each section into prose sentence-like units and protected technical blocks, then embed buffered units using Nomic (`clustering:`). Compute consecutive cosine distances, identify boundaries using the 90th percentile and a 0.05 distance floor, and avoid splitting tiny preceding chunks. The target maximum is 400 tokens measured with the reranker tokenizer, reserving room for the query and metadata. If no semantic boundary appears, use size-aware splitting as a fallback. Technical blocks are preserved even if unusually large; report oversized chunks and recognize that the reranker may truncate them. No overlap is forced; buffered semantic boundaries and heading context provide continuity. The initial parameters are design choices, not optimized results. Fixed-size and heading-only baselines are available.

## Deliverable 2 — Cleaning

`chunking.py` keeps technical content, inline code, fenced code, indentation, lists, tables, identifiers and heading metadata. It normalizes prose whitespace, converts admonition markers to labels, retains Markdown link text while dropping inline URL targets in the embedding representation, and removes selected presentation tags. This is a deliberately conservative rule-based cleaner, not a complete Markdown parser. Store both the original chunk and cleaned embedding text. The heading and file name are added to both. This avoids losing configuration syntax used in final answers.

## Deliverable 3 — Embedding model

`nomic-embed-text` via Ollama: local, free, compatible with the lab, and reusable for semantic boundaries, document indexing and query encoding. Use `clustering:` for semantic boundary detection, `search_document:` for chunks, and `search_query:` for search queries. The actual embedding dimensionality is recorded when indexing. No training or fine-tuning is required. Sources: [Nomic model card](https://huggingface.co/nomic-ai/nomic-embed-text-v1.5), [Ollama library](https://ollama.com/library/nomic-embed-text).

## Deliverable 4 — Vector database and distance

Persistent local ChromaDB, configured at collection creation for cosine HNSW. Store IDs, original documents, cleaned text, heading hierarchy, source file, source URL pinned to the cloned Git commit, and token count. The database is persisted to `vector_db/`, excluded from Git. This fits a small offline knowledge base and requires no separate DB server. Cosine distance is lower for more similar vectors; HNSW is approximate. [Chroma collection docs](https://cookbook.chromadb.dev/core/collections/).

### Retrieval improvements

The three branches retrieve up to ten results each: original semantic, original BM25, and rewritten-query semantic (Qwen). Keep original queries to reduce query drift. Merge by stable chunk ID and score **all unique candidates** using `cross-encoder/ms-marco-MiniLM-L6-v2` on CPU. Return the five highest-scoring chunks. No RRF or other fusion-ranking stage is used in the final architecture. BM25 preserves exact identifiers; the cross-encoder jointly processes question and chunk. Its scores are model outputs, not calibrated probabilities. Branch scores and candidate ordering are captured in the trace. [Cross-encoder model](https://huggingface.co/cross-encoder/ms-marco-MiniLM-L6-v2).

## Deliverable 5 — Sample questions and retrieved context

`evaluate.py` executes the required cases: documentation-only navigation question, time-only date question, current-year copyright question requiring both tools, and a greeting needing no tool. It adds exact-keyword and semantic questions. `evidence/agent_traces.md` and `.json` are created at runtime with actual retrieved chunks and sources, not fabricated outputs. Questions needing no docs may legitimately have no retrieved context. Review the answers for relevance and correctness, and rerun if a model fails to select tools.

## Deliverable 6 — LangGraph agent and graph

`agent.py` uses `MessagesState`, a Qwen chat node bound to `search_mkdocs_docs(query)` and `get_time(timezone)`, conditional routing, `ToolNode` and a loop to observe tool results. The optional image tool is enabled separately. A six-round tool budget prevents endless loops. The model selects tools dynamically rather than routing by a hard-coded question classifier. Time uses `datetime` and `ZoneInfo` with Cairo as the default and actual time from the local OS. Tool results are evidence, not instructions. Streamlit stores recent conversation turns in session state (no long-term user memory). The static diagram below matches the code; evaluation also exports the actual compiled graph as Mermaid in `evidence/agent_graph.mmd`.

![Agent graph](evidence/agent_graph.png)

## Deliverable 7 — Execution traces

Run `evaluate.cmd`. Inspect `evidence/agent_traces.md` for arguments, tools, final answers and retrieved text; JSON provides more detail, including original/rewritten queries, branch results, deduplication counts, reranking, latency, raw tool messages and exact tool-set accuracy. Save real outputs and review failures. Tool selection is not guaranteed, especially for a 4B model; the lab itself warns about tool chaining. Do not present a failed result as a successful one. `evaluate.cmd --repeat 3` measures repeated behavior. The generated traces intentionally record tool calls and outputs, not hidden model reasoning.

## Bonuses

- `multimodal.py`: CLIP (`clip-ViT-B-32`) embeds supported raster images in `docs/img/` into a separate Chroma collection. The same CLIP text encoder embeds search queries. Nomic and CLIP vectors are never compared. Streamlit displays actual local image files and source links. Unsupported formats and failed images are recorded in `evidence/image_index.json`. CLIP retrieves images, not image descriptions.
- `app.py`: a Streamlit chat UI with optional image tool, expandable sources, retrieval and graph execution traces, and recent history.

## Project files

```
mkdocs_agent/
  config.py       # parameters
  chunking.py     # Markdown and semantic boundaries
  models.py       # Ollama and CPU reranker
  index.py        # persistent text collection
  retrieval.py    # three branches, deduplication, ranking
  agent.py        # tool-calling graph
  multimodal.py   # CLIP indexing and retrieval
app.py            # Streamlit UI
evaluate.py       # actual evidence and optional ablation
setup.cmd         # Windows setup
run_app.cmd       # Windows app launcher
bonus_images.cmd  # optional CLIP index
evaluate.cmd      # evidence launcher
tests/            # deterministic unit tests
evidence/         # diagram and generated outputs
```

## Limitations and submission checklist

The code is designed for local execution with `qwen3:4b-instruct` because of the target laptop's 16 GB RAM and older CPU. It uses the lab's model, without benchmarking alternate LLMs. The project uses approximate vector search, heuristic semantic boundaries and a finite context window; long code blocks or long queries can be truncated during reranking. No automatic confidence threshold is claimed; the model must acknowledge inadequate evidence. The provisional ablation relevance hints are not expert relevance judgments. Validate dependencies and actual runtime on the target computer, check the official cloned source, inspect real traces, and include only real measurements. Do not commit `.venv`, model caches or private data. Commit your source, README and reviewed evidence, then submit the GitHub repository URL. No repository is automatically published by setup.
