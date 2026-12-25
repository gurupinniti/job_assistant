"""Reads a resume PDF into structured fields."""
import json
import re

import llm


class ResumeParser:
    # ------------------------------------------------------------------
    # Text extraction — tries multiple libraries
    # ------------------------------------------------------------------

    def _extract_text_pdfplumber(self, path: str) -> str:
        import pdfplumber
        with pdfplumber.open(path) as pdf:
            pages = [page.extract_text() or "" for page in pdf.pages]
        return "\n".join(pages)

    def _extract_text_pypdf(self, path: str) -> str:
        import pypdf
        reader = pypdf.PdfReader(path)
        return "\n".join(page.extract_text() or "" for page in reader.pages)

    def _extract_text_pymupdf(self, path: str) -> str:
        import pymupdf as fitz
        doc = fitz.open(path)
        return "\n".join(page.get_text() for page in doc)

    def _extract_text(self, path: str) -> str:
        errors = []
        for fn in [self._extract_text_pdfplumber, self._extract_text_pypdf, self._extract_text_pymupdf]:
            try:
                text = fn(path)
                if text.strip():
                    print(f"  [ResumeParser] Extracted text via {fn.__name__} ({len(text)} chars)")
                    return text
            except ImportError as e:
                errors.append(f"{fn.__name__}: not installed ({e})")
            except Exception as e:
                errors.append(f"{fn.__name__}: {e}")

        print(f"  [ResumeParser] All extractors failed: {errors}")
        return ""

    # ------------------------------------------------------------------
    # LLM parsing
    # ------------------------------------------------------------------

    def _parse_with_llm(self, raw_text: str) -> dict:
        prompt = (
            "Extract structured information from this resume text.\n"
            "Return ONLY valid JSON — no markdown, no explanation, no code fences.\n\n"
            "Required JSON structure:\n"
            "{\n"
            '  "name": "full name",\n'
            '  "email": "email address",\n'
            '  "phone": "phone number",\n'
            '  "location": "city, country",\n'
            '  "linkedin": "linkedin url or empty string",\n'
            '  "summary": "professional summary in 2-3 sentences",\n'
            '  "skills": ["skill1", "skill2"],\n'
            '  "experience": [\n'
            '    {"title": "job title", "company": "company", "duration": "start-end", "description": "achievements"}\n'
            '  ],\n'
            '  "education": [\n'
            '    {"degree": "degree", "institution": "university", "year": "year"}\n'
            '  ],\n'
            '  "certifications": ["cert1"],\n'
            '  "languages": ["English"],\n'
            '  "total_experience_years": 0\n'
            "}\n\n"
            f"Resume text:\n{raw_text[:12000]}"
        )
        parsed = llm.ask_json(
            "You are a resume parsing expert. Never guess missing fields; leave them empty.", prompt)
        parsed["_parse_method"] = "ai"
        return parsed

    # ------------------------------------------------------------------
    # Fallback: build minimal dict from raw text if LLM fails
    # ------------------------------------------------------------------

    def _extract_minimal(self, raw_text: str) -> dict:
        """Best-effort extraction without LLM."""
        lines  = [l.strip() for l in raw_text.splitlines() if l.strip()]
        emails = re.findall(r'[\w.+-]+@[\w-]+\.[a-zA-Z]+', raw_text)
        phones = re.findall(r'\+?\(?\d[\d \-()]{7,16}\d', raw_text)

        return {
            "name":                   lines[0] if lines else "Unknown",
            "email":                  emails[0] if emails else "",
            "phone":                  phones[0].strip() if phones else "",
            "location":               "",
            "linkedin":               "",
            "summary":                " ".join(lines[1:4]),
            "skills":                 [],
            "experience":             [],
            "education":              [],
            "certifications":         [],
            "languages":              [],
            "total_experience_years": 0,
        }

    # ------------------------------------------------------------------
    # Run
    # ------------------------------------------------------------------

    def _run_regex_only(self, file_path: str) -> str:
        """
        Parse resume using only regex — zero LLM tokens.
        Called when all LLMs are rate-limited.
        Returns best-effort structured JSON from text patterns.
        """
        print(f"  [ResumeParser] Regex-only parse (LLM unavailable): {file_path}")
        raw_text = self._extract_text(file_path)
        if not raw_text.strip():
            return json.dumps({
                "name": "Candidate", "email": "", "phone": "", "location": "",
                "linkedin": "", "summary": "", "skills": [], "experience": [],
                "education": [], "certifications": [], "languages": [],
                "total_experience_years": 0,
                "_parse_method": "regex_fallback_empty"
            })
        result = self._extract_minimal(raw_text)
        result["_parse_method"] = "regex_fallback"

        # Enhanced regex extraction
        # Email
        emails = re.findall(r'[\w.+-]+@[\w-]+\.[a-zA-Z]+', raw_text)
        if emails: result["email"] = emails[0]

        # Phone
        phones = re.findall(r'\+?\(?\d[\d \-()]{7,16}\d', raw_text)
        if phones: result["phone"] = phones[0].strip()

        # LinkedIn
        linkedin = re.findall(r'linkedin\.com/in/[\w\-]+', raw_text, re.IGNORECASE)
        if linkedin: result["linkedin"] = "https://" + linkedin[0]

        # Skills — look for common tech keywords
        common_skills = [
            "Python","Java","JavaScript","TypeScript","React","Node","SQL","AWS","Azure","GCP",
            "Docker","Kubernetes","Git","TensorFlow","PyTorch","Spark","Hadoop","Kafka",
            "FastAPI","Django","Flask","Spring","Machine Learning","Deep Learning","NLP",
            "Data Science","MLOps","DevOps","CI/CD","Agile","Scrum","Power BI","Tableau",
            "Excel","R","Scala","Go","Rust","C++","C#",".NET","MongoDB","PostgreSQL",
            "MySQL","Redis","Elasticsearch","Airflow","dbt","Databricks","Snowflake"
        ]
        found_skills = [s for s in common_skills if s.lower() in raw_text.lower()]
        if found_skills: result["skills"] = found_skills

        # Experience years — look for patterns like "8 years", "8+ years"
        years_match = re.search(r'(\d+)\+?\s*years?\s+(?:of\s+)?experience', raw_text, re.IGNORECASE)
        if years_match:
            result["total_experience_years"] = int(years_match.group(1))

        print(f"  [ResumeParser] Regex fallback: {result.get('name')} | {len(result.get('skills',[]))} skills")
        return json.dumps(result, indent=2)

    def parse(self, file_path: str) -> dict:
        raw_text = self._extract_text(file_path)
        if not raw_text.strip():
            raise ValueError("No text found in this PDF. If it is a scan, export a text PDF and try again.")
        try:
            result = self._parse_with_llm(raw_text)
        except llm.LLMError as e:
            result = json.loads(self._run_regex_only(file_path))
            result["_parse_error"] = str(e)
        result["_raw_text"] = raw_text
        return result
