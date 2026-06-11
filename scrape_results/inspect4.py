#!/usr/bin/env python3
"""Quick check of Q1 2025 and FY 2023 P&L pages."""
import fitz
import os

PDF_DIR = "/financial-dashboard/scrape_results/SAFE_pdfs"

def show_pages(filepath, keyword=None):
    doc = fitz.open(filepath)
    print(f"\nFILE: {os.path.basename(filepath)}")
    for pn in range(1, len(doc) + 1):
        text = doc[pn-1].get_text()
        if keyword is None or keyword.lower() in text.lower():
            print(f"\n--- PAGE {pn} ---")
            print(text[:2000])
    doc.close()

# Q1 2025
show_pages(os.path.join(PDF_DIR, "SAFE-Q1-2025.pdf"), keyword="consolidated profit and loss")

# Also check Q3 2025
show_pages(os.path.join(PDF_DIR, "SAFE-Q3-2025.pdf"), keyword="consolidated profit and loss")
