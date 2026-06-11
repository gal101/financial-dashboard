#!/usr/bin/env python3
"""Extract P&L pages from FY 2025 and FY 2024."""
import fitz
import os

PDF_DIR = "/financial-dashboard/scrape_results/SAFE_pdfs"

def show_pages(filepath, start_page=1, end_page=None, keyword=None):
    doc = fitz.open(filepath)
    if end_page is None:
        end_page = len(doc)
    print(f"\nFILE: {os.path.basename(filepath)}")
    for pn in range(start_page, min(end_page + 1, len(doc) + 1)):
        page = doc[pn-1]
        text = page.get_text()
        if keyword is None or keyword.lower() in text.lower():
            print(f"\n--- PAGE {pn} ---")
            print(text)
    doc.close()

# FY 2025: Search for "PROFIT AND LOSS" or "Turnover" with exact numbers
show_pages(os.path.join(PDF_DIR, "SAFE-FY-2025.pdf"), keyword="PROFIT AND LOSS")
