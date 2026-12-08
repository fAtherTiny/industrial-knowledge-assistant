"""Document extraction, clean chunking, lexical retrieval, and evidence-based answers."""
from collections import Counter
import hashlib
import math
import os
import re
import unicodedata
from pathlib import Path

ALLOWED_EXTENSIONS = {".txt", ".md", ".csv", ".pdf", ".docx"}

STOPWORDS = set("""
a an the and or but if then than so to of in on at by for from with without about into over under
is are was were be been being do does did can could should would may might must will what which who
whom whose when where why how this that these those it its they them their you your we our i me my
as not no yes please tell explain describe give show find get use used using related regarding
""".split())
BOILERPLATE_TERMS = (
    "thank you for downloading", "personal enjoyment only", "may not be re-sold",
    "purchase an additional copy", "www.engbookspdf.com", "all rights reserved",
)


def _clean_text(text):
    """Normalize extractor artifacts while preserving paragraph boundaries."""
    text = unicodedata.normalize("NFKC", text or "")
    text = text.replace("\u00ad", "").replace("\r\n", "\n").replace("\r", "\n")
    # Join words split by a PDF line-wrap hyphen: "pow-\nershell" -> "powershell".
    text = re.sub(r"(?<=[A-Za-z])-[ \t]*\n[ \t]*(?=[a-z])", "", text)
    # PDF extraction often inserts one newline per printed line. Preserve blank
    # lines as paragraph boundaries, but turn ordinary line wraps into spaces.
    text = re.sub(r"[ \t]*\n[ \t]*\n(?:[ \t]*\n)*", "\n\n", text)
    text = re.sub(r"(?<!\n)\n(?!\n)", " ", text)
    text = re.sub(r"[ \t]+", " ", text)
    text = re.sub(r" *\n\n *", "\n\n", text)
    return text.strip()


def extract_pages(path):
    """Extract readable page text; prefer PyMuPDF for better PDF text layout."""
    path = Path(path)
    ext = path.suffix.lower()
    if ext in {".txt", ".md", ".csv"}:
        text = path.read_text(encoding="utf-8", errors="replace")
        parts = re.split(r"\f", text)
        return [(i + 1, _clean_text(part)) for i, part in enumerate(parts) if part.strip()] or [(1, "")]
    if ext == ".pdf":
        try:
            import fitz  # PyMuPDF
            with fitz.open(path) as pdf:
                pages = [(i + 1, _clean_text(page.get_text("text", sort=True)))
                         for i, page in enumerate(pdf)]
            if any(text for _, text in pages):
                return pages
        except ImportError:
            pass
        except Exception:
            # Fall through to pypdf for malformed files PyMuPDF cannot read.
            pass
        try:
            from pypdf import PdfReader
        except ImportError as exc:
            raise RuntimeError("PDF support requires PyMuPDF or pypdf; install project dependencies.") from exc
        reader = PdfReader(str(path))
        return [(i + 1, _clean_text(page.extract_text() or "")) for i, page in enumerate(reader.pages)]
    if ext == ".docx":
        try:
            from docx import Document as DocxDocument
        except ImportError as exc:
            raise RuntimeError("DOCX support requires python-docx; install project dependencies.") from exc
        doc = DocxDocument(str(path))
        paragraphs = [p.text.strip() for p in doc.paragraphs if p.text.strip()]
        return [(1, _clean_text("\n\n".join(paragraphs)))]
    raise ValueError("Unsupported document format.")


def render_pdf_page(path, page_number, scale=1.25):
    """Render one PDF page to PNG bytes for the website's own document reader."""
    try:
        import fitz  # PyMuPDF
    except ImportError as exc:
        raise RuntimeError("PDF page rendering requires PyMuPDF. Install project dependencies.") from exc

    scale = max(0.75, min(float(scale), 2.5))
    with fitz.open(Path(path)) as pdf:
        if page_number < 1 or page_number > len(pdf):
            raise IndexError("PDF page number is outside the document.")
        page = pdf[page_number - 1]
        pixmap = page.get_pixmap(matrix=fitz.Matrix(scale, scale), alpha=False)
        return pixmap.tobytes("png")


def _split_long_text(text, chunk_size, overlap):
    """Split a single long paragraph near sentence/word boundaries."""
    chunks = []
    start = 0
    while start < len(text):
        end = min(start + chunk_size, len(text))
        if end < len(text):
            boundary = max(text.rfind(". ", start, end), text.rfind("? ", start, end),
                           text.rfind("! ", start, end), text.rfind(" ", start, end))
            if boundary > start + int(chunk_size * 0.6):
                end = boundary + (1 if text[boundary] in ".?!" else 0)
        segment = text[start:end].strip()
        if segment:
            chunks.append(segment)
        if end >= len(text):
            break
        start = max(end - overlap, start + 1)
    return chunks


def chunk_pages(pages, chunk_size=900, overlap=120):
    """Create readable chunks, respecting paragraphs where possible."""
    chunks = []
    for page, raw_text in pages:
        text = _clean_text(raw_text)
        if not text:
            continue
        paragraphs = [p.strip() for p in re.split(r"\n\s*\n", text) if p.strip()]
        page_chunks = []
        current = ""
        for paragraph in paragraphs:
            if len(paragraph) > chunk_size:
                if current:
                    page_chunks.append(current)
                    current = ""
                page_chunks.extend(_split_long_text(paragraph, chunk_size, overlap))
                continue
            candidate = f"{current}\n\n{paragraph}" if current else paragraph
            if len(candidate) <= chunk_size:
                current = candidate
            else:
                if current:
                    page_chunks.append(current)
                current = paragraph
        if current:
            page_chunks.append(current)
        for segment in page_chunks:
            segment = segment.strip()
            if not segment:
                continue
            chunks.append({
                "page_number": page,
                "content": segment,
                "content_hash": hashlib.sha256(segment.encode("utf-8")).hexdigest(),
            })
    return chunks


def tokenize(text):
    tokens = []
    for token in re.findall(r"[a-zA-Z][a-zA-Z0-9_'-]{1,}|\d+", text.lower()):
        if token in STOPWORDS:
            continue
        # Lightweight normalization helps match question singulars to document plurals.
        if len(token) > 5 and token.endswith("ies"):
            token = token[:-3] + "y"
        elif len(token) > 4 and token.endswith("s") and not token.endswith(("ss", "us", "is")):
            token = token[:-1]
        tokens.append(token)
    return tokens


def retrieve(query, documents, limit=6):
    """Rank passages using IDF-weighted term coverage, phrase matches, and diversity."""
    query_terms = tokenize(query)
    if not query_terms:
        return []
    query_counts = Counter(query_terms)
    unique_query = set(query_terms)
    corpus = []
    for doc in documents:
        for chunk in doc.chunks:
            terms = tokenize(chunk.content)
            if terms:
                corpus.append((doc, chunk, terms, Counter(terms)))
    if not corpus:
        return []
    n_docs = len(corpus)
    df = Counter(term for _, _, terms, _ in corpus for term in set(terms))
    idf = {term: math.log(1 + (n_docs - df[term] + 0.5) / (df[term] + 0.5)) for term in unique_query}
    ranked = []
    for doc, chunk, terms, counts in corpus:
        present = unique_query.intersection(counts)
        if not present:
            continue
        coverage = len(present) / max(1, len(unique_query))
        weighted = sum(idf[t] * min(counts[t], 3) for t in present)
        normalized = weighted / (1 + math.log1p(len(terms)))
        lowered = chunk.content.lower()
        phrase_bonus = 0.8 if len(query.strip()) > 3 and query.strip().lower() in lowered else 0
        boilerplate_penalty = 0.55 if any(term in lowered for term in BOILERPLATE_TERMS) else 0
        toc_penalty = 0.25 if "contents" in lowered[:100] and re.search(r"\.{3,}|\s\d{1,3}\s*$", lowered) else 0
        score = normalized + coverage * 1.5 + phrase_bonus - boilerplate_penalty - toc_penalty
        ranked.append((score, doc, chunk, coverage))
    ranked.sort(key=lambda row: (-row[0], row[1].id, row[2].ordinal))
    selected = []
    selected_terms = []
    per_doc = Counter()
    for score, doc, chunk, coverage in ranked:
        if score <= 0 or per_doc[doc.id] >= 3:
            continue
        terms = set(tokenize(chunk.content))
        # Avoid returning adjacent/overlapping passages that repeat the same evidence.
        if any(len(terms & old) / max(1, len(terms | old)) > 0.72 for old in selected_terms):
            continue
        selected.append((score, doc, chunk))
        selected_terms.append(terms)
        per_doc[doc.id] += 1
        if len(selected) >= limit:
            break
    return selected


def _sentences(text):
    text = re.sub(r"\s+", " ", text).strip()
    if not text:
        return []
    return [s.strip() for s in re.split(r"(?<=[.!?])\s+(?=[A-Z0-9\"'“‘])", text) if s.strip()]


def _extractive_answer(query, hits, citations):
    query_terms = set(tokenize(query))
    if not query_terms:
        return ("Please include a specific topic or technical term in your question."), []
    sentence_rows = []
    all_sentences = []
    for hit_index, (score, doc, chunk) in enumerate(hits):
        for sentence in _sentences(chunk.content):
            terms = set(tokenize(sentence))
            if terms:
                all_sentences.append((hit_index, score, sentence, terms))
    # Terms that occur in fewer retrieved sentences are more discriminative.
    df = Counter(term for _, _, _, terms in all_sentences for term in terms)
    matching_query_terms = query_terms.intersection(df)
    weights = {term: math.log(1 + (len(all_sentences) + 1) / (df[term] + 0.5))
               for term in matching_query_terms}
    total_query_weight = sum(weights.values()) or 1.0
    max_weight = max(weights.values(), default=0.0)
    discriminative_terms = {term for term, weight in weights.items() if weight >= max_weight * 0.95}
    for hit_index, score, sentence, terms in all_sentences:
        overlap = terms & query_terms
        if not overlap or (discriminative_terms and not (overlap & discriminative_terms)):
            continue
        weighted_coverage = sum(weights[t] for t in overlap) / total_query_weight
        density = len(overlap) / max(1, len(terms))
        rank = weighted_coverage * 2.4 + density * 0.5 + score * 0.08
        if any(term in sentence.lower() for term in BOILERPLATE_TERMS):
            rank -= 1.0
        sentence_rows.append((rank, hit_index, sentence, terms))
    sentence_rows.sort(key=lambda row: -row[0])
    chosen = []
    chosen_terms = []
    for rank, hit_index, sentence, terms in sentence_rows:
        if rank <= 0.1:
            continue
        if any(len(terms & prior) / max(1, len(terms | prior)) > 0.65 for prior in chosen_terms):
            continue
        chosen.append((hit_index, sentence))
        chosen_terms.append(terms)
        if len(chosen) >= 4:
            break
    if not chosen:
        return ("I found related passages, but not enough specific evidence to answer confidently. "
                "Try asking with a key term or a more specific question."), []
    used = []
    lines = ["Based on the indexed documents:"]
    for hit_index, sentence in chosen:
        citation = citations[hit_index]
        if citation not in used:
            used.append(citation)
        lines.append(f"{sentence} {citation['ref']}")
    return "\n\n".join(lines), used


def answer_question(query, hits, provider="deterministic"):
    if not hits:
        return ("I found insufficient evidence in the indexed documents to answer that question. "
                "Try different terms or upload a relevant technical document."), []
    citations = []
    evidence = []
    for score, doc, chunk in hits:
        ref = f"[{len(citations)+1}]"
        citations.append({"ref": ref, "document_id": doc.id, "document": doc.original_name,
                          "page": chunk.page_number, "chunk_id": chunk.id, "score": round(score, 4)})
        evidence.append(f"{ref} {doc.original_name}, page {chunk.page_number}: {chunk.content}")
    if provider in {"deterministic", "extractive", "local"}:
        return _extractive_answer(query, hits, citations)
    if provider == "openai":
        import requests
        key = os.getenv("OPENAI_API_KEY", "")
        model = os.getenv("OPENAI_MODEL", "gpt-4o-mini")
        if not key:
            raise RuntimeError("OPENAI_API_KEY is not configured.")
        prompt = ("Answer the question directly and concisely using only the evidence below. "
                  "Separate facts from uncertainty. Cite every factual claim with the supplied [n] references. "
                  "If evidence is insufficient, say so; never invent facts.\n\n"
                  f"Question: {query}\n\nEvidence:\n" + "\n\n".join(evidence))
        response = requests.post("https://api.openai.com/v1/chat/completions",
            headers={"Authorization": f"Bearer {key}", "Content-Type": "application/json"},
            json={"model": model, "messages":[{"role":"system","content":"You are a careful, evidence-grounded technical knowledge assistant. Do not repeat irrelevant excerpts."},
                                                {"role":"user","content":prompt}], "temperature":0},
            timeout=45)
        response.raise_for_status()
        result = response.json()["choices"][0]["message"]["content"]
        allowed = {c["ref"] for c in citations}
        found = set(re.findall(r"\[(\d+)\]", result))
        if any(f"[{n}]" not in allowed for n in found):
            result += "\n\nNote: Review citations carefully; the provider emitted a reference not present in the retrieved evidence."
        return result, citations
    raise ValueError("Unknown answer provider.")
