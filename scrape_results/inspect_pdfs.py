#!/usr/bin/env python3
"""Inspect PDF text to understand layout."""
import fitz
import os

PDF_DIR = "/financial-dashboard/scrape_results/SAFE_pdfs"

def inspect_pdf(filepath, max_pages=5):
    doc = fitz.open(filepath)
    print(f"\n{'='*80}")
    print(f"FILE: {os.path.basename(filepath)} ({len(doc)} pages)")
    print(f"{'='*80}")
    for page_num in range(min(max_pages, len(doc))):
        page = doc[page_num]
        text = page.get_text()
        print(f"\n--- PAGE {page_num+1} ---")
        print(text[:3000])
    doc.close()

# Inspect Q1 2026 and FY 2025 first
inspect_pdf(os.path.join(PDF_DIR, "SAFE-Q1-2026.pdf"))
inspect_pdf(os.path.join(PDF_DIR, "SAFE-FY-2025.pdf"))
