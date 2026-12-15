from planlens.document import open_document

with open_document("documents_pdf/26077-RDF-M3-A-5003.pdf") as doc:
    hits = doc.search("Office", fuzzy=True)
    print(f"n_hits: {hits.n_hits}")
    print(f"pages_with_hits: {hits.pages_with_hits}")
    for hit in hits.hits[:10]:
        print(hit)
    
    hits2 = doc.search("m²", fuzzy=True)
    print(f"\nn_hits m²: {hits2.n_hits}")
    for hit in hits2.hits[:10]:
        print(hit)