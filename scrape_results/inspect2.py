#!/usr/bin/env python3
"""Detailed inspection of specific pages for P&L tables."""
import fitz
import os

PDF_DIR = "/financial-dashboard/scrape_results/SAFE_pdfs"

def show_pages(filepath, pages_to_show):
    doc = fitz.open(filepath)
    print(f"\nFILE: {os.path.basename(filepath)}")
    for pn in pages_to_show:
        if pn <= len(doc):
            page = doc[pn-1]
            text = page.get_text()
            print(f"\n--- PAGE {pn} ---")
            print(text[:4000])
    doc.close()

# Q1 2026: P&L analysis on page 11, consolidated P&L on page 15
show_pages(os.path.join(PDF_DIR, "SAFE-Q1-2026.pdf"), [11, 12, 15, 18])

# FY 2025: let me search for the P&L pages
doc = fitz.open(os.path.join(PDF_DIR, "SAFE-FY-2025.pdf"))
print(f"\n{'='*60}")
print("FY 2025 - Table of Contents:")
for pn in range(min(10, len(doc))):
    text = doc[pn].get_text()
    if "profit" in text.lower() or "income" in text.lower() or "content" in text.lower():
        print(f"--- PAGE {pn+1} ---")
        print(text[:1000])
doc.close()
