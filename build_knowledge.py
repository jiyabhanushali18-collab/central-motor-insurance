"""One-shot pipeline: PDF -> raw text -> cleaned text -> chunks JSON."""
from backend import config, pdf_reader, text_cleaner, chunker

def main():
    pages = pdf_reader.extract_pages()
    pdf_reader.write_raw_text(pages)
    bad = pdf_reader.problem_pages(pages)
    print(f"Extracted {len(pages)} pages; {len(bad)} with little/no text: {bad[:30]}")
    cleaned = text_cleaner.clean_pages(pages)
    config.CLEAN_TEXT_PATH.write_text(
        "\n".join(f"[[PAGE {p['page']}]]\n{p['text']}" for p in cleaned), encoding="utf-8")
    chunks = chunker.build_chunks(cleaned)
    chunker.save_chunks(chunks)
    rules = {c["rule"] for c in chunks if c["rule"]}
    print(f"Built {len(chunks)} chunks covering {len(rules)} rules -> {config.CHUNKS_PATH}")

if __name__ == "__main__":
    main()
