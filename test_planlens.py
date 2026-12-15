from planlens.document import open_document

pdf_path = "documents_pdf/26077-RDF-M3-A-5003.pdf"

with open_document(pdf_path) as doc:
    print("=== Types de pages ===")
    for row in doc.page_map():
        print(f"Page {row.page}: kind={row.kind}, label={row.label}")

    print("\n=== Recherche 'Office' ===")
    hits = doc.search("Office")
    for hit in hits:
        print(hit)

    print("\n=== Recherche 'm²' ===")
    hits2 = doc.search("m²")
    for hit in hits2:
        print(hit)

    print("\n=== Recherche 'Storage' ===")
    hits3 = doc.search("Storage")
    for hit in hits3:
        print(hit)