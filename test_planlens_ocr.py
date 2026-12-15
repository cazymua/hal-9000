from planlens.document import open_document

pdf_path = "documents_pdf/26077-RDF-M3-A-5003.pdf"

with open_document(pdf_path) as doc:
    # Forcer l'OCR sur les pages
    hits = doc.search("Office", fuzzy=True)
    print("=== Recherche 'Office' (fuzzy) ===")
    print(f"n_hits: {hits.n_hits}")
    print(f"pages_with_hits: {hits.pages_with_hits}")
    for hit in hits.hits[:10]:
        print(hit)
    
    hits2 = doc.search("m²", fuzzy=True)
    print("\n=== Recherche 'm²' (fuzzy) ===")
    print(f"n_hits: {hits2.n_hits}")
    for hit in hits2.hits[:10]:
        print(hit)