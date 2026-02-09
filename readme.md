This repository contains the code for the automated citations verifier, which is designed to check the validity of citations in a .bib file against external databases like CrossRef and Semantic Scholar. The verifier categorizes citations into three categories: VERIFIED, WARNINGS, and SUSPICIOUS, based on the results of the verification process.

## How to use the automated citations verifier

1. **Install dependencies**: Make sure you have Python installed. You may also need to install any required libraries, such as `bibtexparser` for parsing .bib files.
2. **Prepare your .bib file**: Ensure that you have a .bib file (e.g., `custom_clean.bib`) that contains the citations you want to verify.
3. **Run the verifier**: Execute the `verify_citations_api.py` script.


### Example usage

```bash 
python verify_citations_api.py
```

### Example output

```bash
AUTOMATED CITATION VERIFICATION REPORT
================================================================================
Generated: 2026-02-08 20:31:58
Total citations checked: 60
================================================================================

SUMMARY:
--------------------------------------------------------------------------------
✅ VERIFIED:   41 citations
⚠️  WARNINGS:   2 citations
❌ SUSPICIOUS: 17 citations


================================================================================
✅ VERIFIED CITATIONS
================================================================================

[10.1145/3465336.3475111]
  Title: "A Virus Has No Religion": Analyzing Islamophobia on Twitter During the COVID-19 Outbreak
  Verified via: CrossRef
  Title match: 100.0%

```