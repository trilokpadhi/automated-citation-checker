#!/usr/bin/env python3
"""
Automated Citation Verification using Multiple Academic APIs
Verifies citations against Semantic Scholar, CrossRef, arXiv, and DBLP
"""

import re
import time
import json
import requests
from typing import Dict, List, Optional, Tuple
from urllib.parse import quote
from difflib import SequenceMatcher


class CitationVerifier:
    def __init__(self, bib_file: str):
        self.bib_file = bib_file
        self.entries = []
        self.results = {
            'verified': [],
            'warnings': [],
            'suspicious': [],
            'errors': []
        }
        
        # API endpoints
        self.semantic_scholar_url = "https://api.semanticscholar.org/graph/v1/paper/search"
        self.crossref_url = "https://api.crossref.org/works"
        self.arxiv_url = "http://export.arxiv.org/api/query"
        self.dblp_url = "https://dblp.org/search/publ/api"
        
    def parse_bib_file(self) -> List[Dict]:
        """Parse .bib file and extract entries"""
        print(f"📖 Parsing {self.bib_file}...")
        
        with open(self.bib_file, 'r', encoding='utf-8') as f:
            content = f.read()
        
        # Parse bib entries
        entries_raw = []
        current_entry = []
        brace_count = 0
        in_entry = False
        
        for line in content.split('\n'):
            if line.strip().startswith('@'):
                if current_entry:
                    entries_raw.append('\n'.join(current_entry))
                current_entry = [line]
                in_entry = True
                brace_count = line.count('{') - line.count('}')
            elif in_entry:
                current_entry.append(line)
                brace_count += line.count('{') - line.count('}')
                if brace_count == 0:
                    entries_raw.append('\n'.join(current_entry))
                    current_entry = []
                    in_entry = False
        
        if current_entry:
            entries_raw.append('\n'.join(current_entry))
        
        # Parse each entry
        parsed_entries = []
        for entry_text in entries_raw:
            header_match = re.match(r'@(\w+)\s*\{\s*([^,\s]+)', entry_text)
            if not header_match:
                continue
                
            entry_type = header_match.group(1)
            cite_key = header_match.group(2)
            
            entry = {
                'type': entry_type,
                'key': cite_key,
                'fields': {},
                'raw': entry_text
            }
            
            # Extract fields
            field_pattern = r'(\w+)\s*=\s*\{([^}]*(?:\{[^}]*\}[^}]*)*)\}'
            fields_found = re.findall(field_pattern, entry_text)
            
            for field_name, field_value in fields_found:
                entry['fields'][field_name.lower()] = field_value.strip()
            
            parsed_entries.append(entry)
        
        self.entries = parsed_entries
        print(f"✓ Found {len(parsed_entries)} entries\n")
        return parsed_entries
    
    def clean_text(self, text: str) -> str:
        """Clean LaTeX formatting and normalize text"""
        if not text:
            return ""
        
        # Remove LaTeX commands
        text = re.sub(r'\\[a-zA-Z]+\{([^}]*)\}', r'\1', text)
        text = re.sub(r'\\[a-zA-Z]+', '', text)
        
        # Remove braces
        text = text.replace('{', '').replace('}', '')
        
        # Fix common LaTeX entities
        replacements = {
            '\\"a': 'ä', '\\"o': 'ö', '\\"u': 'ü',
            "\\'e": 'é', "\\`e": 'è', '\\^e': 'ê',
            '\\~n': 'ñ', '--': '-', '---': '-'
        }
        for old, new in replacements.items():
            text = text.replace(old, new)
        
        # Normalize whitespace
        text = ' '.join(text.split())
        
        return text.strip()
    
    def extract_authors(self, author_field: str) -> List[str]:
        """Extract author names from BibTeX author field"""
        if not author_field:
            return []
        
        # Split by 'and'
        authors = re.split(r'\s+and\s+', author_field, flags=re.IGNORECASE)
        
        cleaned_authors = []
        for author in authors:
            author = self.clean_text(author)
            
            # Handle "Last, First" format
            if ',' in author:
                parts = author.split(',')
                last_name = parts[0].strip()
            else:
                # Handle "First Last" format
                parts = author.split()
                last_name = parts[-1] if parts else ''
            
            if last_name:
                cleaned_authors.append(last_name.lower())
        
        return cleaned_authors
    
    def similarity(self, str1: str, str2: str) -> float:
        """Calculate similarity between two strings"""
        if not str1 or not str2:
            return 0.0
        return SequenceMatcher(None, str1.lower(), str2.lower()).ratio()
    
    def search_semantic_scholar(self, title: str, authors: List[str], year: str) -> Optional[Dict]:
        """Search Semantic Scholar API"""
        try:
            params = {
                'query': title,
                'limit': 5,
                'fields': 'title,authors,year,venue,publicationTypes'
            }
            
            headers = {
                'User-Agent': 'Citation-Verifier/1.0 (Academic Research)'
            }
            
            response = requests.get(self.semantic_scholar_url, params=params, headers=headers, timeout=10)
            
            if response.status_code == 200:
                data = response.json()
                if data.get('data'):
                    # Return best match
                    for paper in data['data']:
                        title_sim = self.similarity(title, paper.get('title', ''))
                        if title_sim >= 0.85:
                            return {
                                'title': paper.get('title'),
                                'authors': [a.get('name', '') for a in paper.get('authors', [])],
                                'year': paper.get('year'),
                                'venue': paper.get('venue'),
                                'similarity': title_sim
                            }
            
            return None
            
        except Exception as e:
            print(f"      Semantic Scholar error: {str(e)}")
            return None
    
    def search_crossref(self, title: str, authors: List[str], year: str) -> Optional[Dict]:
        """Search CrossRef API"""
        try:
            params = {
                'query.title': title,
                'rows': 5
            }
            
            response = requests.get(self.crossref_url, params=params, timeout=10)
            
            if response.status_code == 200:
                data = response.json()
                if data.get('message', {}).get('items'):
                    for item in data['message']['items']:
                        # Get title
                        item_title = item.get('title', [''])[0] if item.get('title') else ''
                        title_sim = self.similarity(title, item_title)
                        
                        if title_sim >= 0.85:
                            # Extract authors
                            item_authors = []
                            for author in item.get('author', []):
                                if 'family' in author:
                                    item_authors.append(author['family'])
                            
                            return {
                                'title': item_title,
                                'authors': item_authors,
                                'year': item.get('published', {}).get('date-parts', [[None]])[0][0],
                                'venue': item.get('container-title', [''])[0] if item.get('container-title') else '',
                                'similarity': title_sim
                            }
            
            return None
            
        except Exception as e:
            print(f"      CrossRef error: {str(e)}")
            return None
    
    def search_arxiv(self, title: str, authors: List[str], year: str) -> Optional[Dict]:
        """Search arXiv API"""
        try:
            # Search by title
            query = f'ti:"{title}"'
            params = {
                'search_query': query,
                'start': 0,
                'max_results': 5
            }
            
            response = requests.get(self.arxiv_url, params=params, timeout=10)
            
            if response.status_code == 200:
                # Parse XML response
                import xml.etree.ElementTree as ET
                root = ET.fromstring(response.content)
                
                # Namespace
                ns = {'atom': 'http://www.w3.org/2005/Atom'}
                
                for entry in root.findall('atom:entry', ns):
                    entry_title = entry.find('atom:title', ns)
                    if entry_title is not None:
                        entry_title_text = entry_title.text.strip().replace('\n', ' ')
                        title_sim = self.similarity(title, entry_title_text)
                        
                        if title_sim >= 0.85:
                            # Extract authors
                            entry_authors = []
                            for author in entry.findall('atom:author', ns):
                                name = author.find('atom:name', ns)
                                if name is not None:
                                    parts = name.text.split()
                                    if parts:
                                        entry_authors.append(parts[-1])
                            
                            # Extract year
                            published = entry.find('atom:published', ns)
                            entry_year = None
                            if published is not None:
                                entry_year = published.text[:4]
                            
                            return {
                                'title': entry_title_text,
                                'authors': entry_authors,
                                'year': entry_year,
                                'venue': 'arXiv',
                                'similarity': title_sim
                            }
            
            return None
            
        except Exception as e:
            print(f"      arXiv error: {str(e)}")
            return None
    
    def search_dblp(self, title: str, authors: List[str], year: str) -> Optional[Dict]:
        """Search DBLP API"""
        try:
            params = {
                'q': title,
                'format': 'json',
                'h': 5
            }
            
            response = requests.get(self.dblp_url, params=params, timeout=10)
            
            if response.status_code == 200:
                data = response.json()
                hits = data.get('result', {}).get('hits', {}).get('hit', [])
                
                for hit in hits:
                    info = hit.get('info', {})
                    entry_title = info.get('title', '')
                    title_sim = self.similarity(title, entry_title)
                    
                    if title_sim >= 0.85:
                        # Extract authors
                        entry_authors = []
                        authors_data = info.get('authors', {}).get('author', [])
                        if isinstance(authors_data, dict):
                            authors_data = [authors_data]
                        
                        for author in authors_data:
                            if isinstance(author, dict):
                                name = author.get('text', '')
                            else:
                                name = str(author)
                            
                            if name:
                                parts = name.split()
                                if parts:
                                    entry_authors.append(parts[-1])
                        
                        return {
                            'title': entry_title,
                            'authors': entry_authors,
                            'year': info.get('year'),
                            'venue': info.get('venue', ''),
                            'similarity': title_sim
                        }
            
            return None
            
        except Exception as e:
            print(f"      DBLP error: {str(e)}")
            return None
    
    def verify_citation(self, entry: Dict) -> Dict:
        """Verify a single citation using multiple APIs"""
        key = entry['key']
        title = self.clean_text(entry['fields'].get('title', ''))
        author_field = entry['fields'].get('author', '')
        year = entry['fields'].get('year', '')
        
        authors = self.extract_authors(author_field)
        
        print(f"🔍 Verifying: {key}")
        print(f"   Title: {title[:60]}...")
        
        # Try each API in order
        result = None
        source = None
        
        # Try Semantic Scholar
        print(f"   → Trying Semantic Scholar...")
        result = self.search_semantic_scholar(title, authors, year)
        if result:
            source = 'Semantic Scholar'
        
        # Try CrossRef
        if not result:
            print(f"   → Trying CrossRef...")
            time.sleep(0.5)
            result = self.search_crossref(title, authors, year)
            if result:
                source = 'CrossRef'
        
        # Try arXiv
        if not result:
            print(f"   → Trying arXiv...")
            time.sleep(0.5)
            result = self.search_arxiv(title, authors, year)
            if result:
                source = 'arXiv'
        
        # Try DBLP
        if not result:
            print(f"   → Trying DBLP...")
            time.sleep(0.5)
            result = self.search_dblp(title, authors, year)
            if result:
                source = 'DBLP'
        
        # Analyze result
        if not result:
            print(f"   ❌ NOT FOUND in any database\n")
            return {
                'key': key,
                'title': title,
                'authors': author_field,
                'year': year,
                'status': 'SUSPICIOUS',
                'source': None,
                'issues': ['Not found in any database (Semantic Scholar, CrossRef, arXiv, DBLP)'],
                'found_data': None
            }
        
        # Compare metadata
        issues = []
        
        # Check authors
        found_authors = [a.split()[-1].lower() if ' ' in a else a.lower() for a in result.get('authors', [])]
        
        if authors and found_authors:
            # Check if first author matches
            first_author_match = authors[0] in found_authors
            
            # Check overlap
            overlap = len(set(authors) & set(found_authors))
            overlap_ratio = overlap / max(len(authors), len(found_authors))
            
            if not first_author_match and overlap_ratio < 0.5:
                issues.append(f"Author mismatch (your: {', '.join(authors[:3])}... vs found: {', '.join(found_authors[:3])}...)")
        
        # Check year
        if year and result.get('year'):
            year_diff = abs(int(year) - int(result['year']))
            if year_diff > 1:
                issues.append(f"Year mismatch (your: {year} vs found: {result['year']})")
        
        # Determine status
        if not issues:
            status = 'VERIFIED'
            print(f"   ✅ VERIFIED via {source}\n")
        else:
            status = 'WARNING'
            print(f"   ⚠️  WARNING: Found via {source} but metadata differs\n")
        
        return {
            'key': key,
            'title': title,
            'authors': author_field,
            'year': year,
            'status': status,
            'source': source,
            'issues': issues,
            'found_data': result
        }
    
    def run_verification(self):
        """Run verification on all citations"""
        print("=" * 80)
        print("🔬 AUTOMATED CITATION VERIFICATION")
        print("=" * 80)
        print()
        
        # Parse file
        self.parse_bib_file()
        
        print("Starting verification (this may take a few minutes)...")
        print("=" * 80)
        print()
        
        # Verify each citation
        for i, entry in enumerate(self.entries, 1):
            print(f"[{i}/{len(self.entries)}]")
            result = self.verify_citation(entry)
            
            # Categorize result
            if result['status'] == 'VERIFIED':
                self.results['verified'].append(result)
            elif result['status'] == 'WARNING':
                self.results['warnings'].append(result)
            elif result['status'] == 'SUSPICIOUS':
                self.results['suspicious'].append(result)
            
            # Rate limiting
            time.sleep(1)
        
        # Print summary
        self.print_summary()
        
        # Save report
        self.save_report()
    
    def print_summary(self):
        """Print verification summary"""
        print("\n" + "=" * 80)
        print("📊 VERIFICATION SUMMARY")
        print("=" * 80)
        print()
        print(f"✅ VERIFIED:   {len(self.results['verified'])} citations")
        print(f"⚠️  WARNINGS:   {len(self.results['warnings'])} citations (found but metadata differs)")
        print(f"❌ SUSPICIOUS: {len(self.results['suspicious'])} citations (not found)")
        print()
        
        # Show warnings
        if self.results['warnings']:
            print("⚠️  WARNINGS (need review):")
            print("-" * 80)
            for r in self.results['warnings']:
                print(f"\n{r['key']}")
                print(f"  Source: {r['source']}")
                for issue in r['issues']:
                    print(f"  • {issue}")
            print()
        
        # Show suspicious
        if self.results['suspicious']:
            print("❌ SUSPICIOUS (likely hallucinated):")
            print("-" * 80)
            for r in self.results['suspicious']:
                print(f"\n{r['key']}")
                print(f"  Title: {r['title'][:70]}...")
                print(f"  Author: {r['authors'][:70]}...")
                print(f"  Year: {r['year']}")
                print(f"  → NOT FOUND in any database")
            print()
        
        print("=" * 80)
    
    def save_report(self):
        """Save detailed report to file"""
        with open('citation_verification_report.txt', 'w', encoding='utf-8') as f:
            f.write("AUTOMATED CITATION VERIFICATION REPORT\n")
            f.write("=" * 80 + "\n")
            f.write(f"Generated: {time.strftime('%Y-%m-%d %H:%M:%S')}\n")
            f.write(f"Total citations checked: {len(self.entries)}\n")
            f.write("=" * 80 + "\n\n")
            
            # Summary
            f.write("SUMMARY:\n")
            f.write("-" * 80 + "\n")
            f.write(f"✅ VERIFIED:   {len(self.results['verified'])} citations\n")
            f.write(f"⚠️  WARNINGS:   {len(self.results['warnings'])} citations\n")
            f.write(f"❌ SUSPICIOUS: {len(self.results['suspicious'])} citations\n\n")
            
            # Verified
            f.write("\n" + "=" * 80 + "\n")
            f.write("✅ VERIFIED CITATIONS\n")
            f.write("=" * 80 + "\n\n")
            for r in self.results['verified']:
                f.write(f"[{r['key']}]\n")
                f.write(f"  Title: {r['title']}\n")
                f.write(f"  Verified via: {r['source']}\n")
                f.write(f"  Title match: {r['found_data']['similarity']:.1%}\n\n")
            
            # Warnings
            if self.results['warnings']:
                f.write("\n" + "=" * 80 + "\n")
                f.write("⚠️  WARNINGS (Found but metadata differs)\n")
                f.write("=" * 80 + "\n\n")
                for r in self.results['warnings']:
                    f.write(f"[{r['key']}]\n")
                    f.write(f"  Your title: {r['title']}\n")
                    f.write(f"  Your authors: {r['authors']}\n")
                    f.write(f"  Your year: {r['year']}\n")
                    f.write(f"  \n")
                    f.write(f"  Found via: {r['source']}\n")
                    f.write(f"  Found title: {r['found_data']['title']}\n")
                    f.write(f"  Found authors: {', '.join(r['found_data']['authors'][:5])}\n")
                    f.write(f"  Found year: {r['found_data']['year']}\n")
                    f.write(f"  \n")
                    f.write(f"  Issues:\n")
                    for issue in r['issues']:
                        f.write(f"    • {issue}\n")
                    f.write(f"\n")
            
            # Suspicious
            if self.results['suspicious']:
                f.write("\n" + "=" * 80 + "\n")
                f.write("❌ SUSPICIOUS CITATIONS (NOT FOUND - Likely Hallucinated)\n")
                f.write("=" * 80 + "\n\n")
                for r in self.results['suspicious']:
                    f.write(f"[{r['key']}]\n")
                    f.write(f"  Title: {r['title']}\n")
                    f.write(f"  Authors: {r['authors']}\n")
                    f.write(f"  Year: {r['year']}\n")
                    f.write(f"  Status: NOT FOUND in any database\n")
                    f.write(f"  Google Scholar: https://scholar.google.com/scholar?q={quote(r['title'])}\n")
                    f.write(f"\n")
            
            f.write("\n" + "=" * 80 + "\n")
            f.write("RECOMMENDATION:\n")
            f.write("-" * 80 + "\n")
            f.write("1. Review SUSPICIOUS citations - likely hallucinated, should be removed\n")
            f.write("2. Check WARNINGS - verify metadata is correct\n")
            f.write("3. VERIFIED citations are good to go\n")
        
        print(f"📄 Detailed report saved to: citation_verification_report.txt")
        print("=" * 80)


def main():
    print()
    print("🔬 AUTOMATED CITATION VERIFICATION")
    print("=" * 80)
    print("This script will verify every citation using:")
    print("  1. Semantic Scholar API")
    print("  2. CrossRef API (DOI registry)")
    print("  3. arXiv API (preprints)")
    print("  4. DBLP API (computer science)")
    print()
    print(f"Verifying citations in: custom_clean.bib")
    print("=" * 80)
    print()
    
    input("Press Enter to start verification...")
    print()
    
    verifier = CitationVerifier('custom_clean.bib')
    verifier.run_verification()
    print()


if __name__ == "__main__":
    main()
