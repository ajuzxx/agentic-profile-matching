"""Generate 100 synthetic resumes (PDF, DOCX, TXT) and ground truth datasets.

Usage:
    uv run python scripts/generate_resumes.py

Outputs:
    data/resumes/C001.<ext> ... C100.<ext>
    data/ground_truth/candidates.json
    data/ground_truth/test_queries.json

Deterministic seed: 42. No external API calls.
"""

from __future__ import annotations

import json
import random
import re
import unicodedata
from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any
from xml.sax.saxutils import escape as xml_escape

from docx import Document
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement, parse_xml
from docx.oxml.ns import nsdecls, qn
from docx.shared import Inches, Pt, RGBColor
from faker import Faker
from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER, TA_LEFT, TA_RIGHT
from reportlab.lib.pagesizes import LETTER
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import inch
from reportlab.platypus import (
    HRFlowable,
    KeepTogether,
    Paragraph,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
)

# ---------------------------------------------------------------------------
# Constants & Configuration
# ---------------------------------------------------------------------------

SEED = 42
REFERENCE_YEAR = 2026
REFERENCE_MONTH = 12  # December 2026

PROJECT_ROOT = Path(__file__).resolve().parent.parent
RESUMES_DIR = PROJECT_ROOT / "data" / "resumes"
GROUND_TRUTH_DIR = PROJECT_ROOT / "data" / "ground_truth"
CANDIDATES_PATH = GROUND_TRUTH_DIR / "candidates.json"
TEST_QUERIES_PATH = GROUND_TRUTH_DIR / "test_queries.json"

MONTH_ABBR = [
    "",
    "Jan",
    "Feb",
    "Mar",
    "Apr",
    "May",
    "Jun",
    "Jul",
    "Aug",
    "Sep",
    "Oct",
    "Nov",
    "Dec",
]

ROLE_DISTRIBUTION: dict[str, int] = {
    "Python Backend Developer": 20,
    "Java Backend Developer": 15,
    "Frontend Developer": 15,
    "Full Stack Developer": 15,
    "Data Scientist": 10,
    "ML Engineer": 10,
    "DevOps Engineer": 10,
    "QA Engineer": 5,
}

EXPERIENCE_DISTRIBUTION: dict[str, int] = {
    "0 years": 15,
    "1-2 years": 25,
    "3-5 years": 35,
    "6-8 years": 15,
    "9-12 years": 10,
}

EXPERIENCE_RANGES: dict[str, tuple[int, int]] = {
    "0 years": (0, 0),
    "1-2 years": (1, 2),
    "3-5 years": (3, 5),
    "6-8 years": (6, 8),
    "9-12 years": (9, 12),
}

FILE_DISTRIBUTION: dict[str, int] = {
    "pdf": 50,
    "docx": 30,
    "txt": 20,
}

LAYOUT_VARIANTS = [
    "classic_single_column",
    "modern_two_column",
    "executive_banner",
    "compact_skills_first",
    "academic_technical",
    "minimalist_bold_headings",
]

TXT_LAYOUT_VARIANTS = [
    "classic_ruled",
    "markdown_sections",
    "uppercase_minimalist",
    "boxed_header",
    "compact_technical",
]

HEADING_VARIANTS: dict[str, list[str]] = {
    "summary": [
        "Professional Summary",
        "Summary",
        "Profile",
        "Career Overview",
        "About Me",
        "Executive Summary",
    ],
    "skills": [
        "Technical Skills",
        "Skills",
        "Technical Expertise",
        "Core Competencies",
        "Tech Stack",
        "Skills & Tools",
    ],
    "experience": [
        "Professional Experience",
        "Experience",
        "Employment History",
        "Work Experience",
        "Career History",
    ],
    "internships": [
        "Internships",
        "Internship Experience",
        "Relevant Experience",
        "Practical Experience",
    ],
    "projects": [
        "Projects",
        "Key Projects",
        "Selected Projects",
        "Technical Projects",
        "Notable Projects",
    ],
    "education": [
        "Education",
        "Academic Background",
        "Academic Qualifications",
        "Educational Credentials",
    ],
    "certifications": [
        "Certifications",
        "Licenses & Certifications",
        "Professional Certifications",
        "Credentials",
    ],
}

SKILL_SYNONYMS: dict[str, list[str]] = {
    "JavaScript": ["JS", "JavaScript (ES6+)"],
    "TypeScript": ["TS", "TypeScript"],
    "Kubernetes": ["K8s", "Kubernetes (K8s)"],
    "PostgreSQL": ["Postgres", "PostgreSQL"],
    "React": ["React.js", "ReactJS"],
    "Next.js": ["NextJS", "Next.js"],
    "Node.js": ["NodeJS", "Node.js"],
    "Express.js": ["ExpressJS", "Express"],
    "Tailwind CSS": ["Tailwind", "TailwindCSS"],
    "TensorFlow": ["TF", "TensorFlow"],
    "Scikit-learn": ["sklearn", "scikit-learn"],
    "GCP": ["Google Cloud", "Google Cloud Platform"],
    "AWS": ["Amazon Web Services", "AWS Cloud"],
    "Machine Learning": ["ML", "Machine Learning"],
    "Natural Language Processing": ["NLP", "Natural Language Processing"],
    "REST APIs": ["RESTful APIs", "REST APIs"],
    "CI/CD": ["CI-CD", "CI/CD Pipelines"],
    "Spring Boot": ["SpringBoot", "Spring Boot"],
    "HTML": ["HTML5", "HTML"],
    "CSS": ["CSS3", "CSS"],
    "MongoDB": ["Mongo", "MongoDB"],
    "Apache Spark": ["Spark", "PySpark"],
    "Apache Airflow": ["Airflow", "Apache Airflow"],
    "Go": ["Golang", "Go"],
    "Sass": ["SCSS", "Sass"],
    "React Testing Library": ["RTL", "React Testing Library"],
    "Google BigQuery": ["BigQuery"],
    "Weights & Biases": ["W&B", "Weights & Biases"],
}

SKILL_CATEGORIES: dict[str, str] = {
    # Languages
    "Python": "Languages",
    "Java": "Languages",
    "JavaScript": "Languages",
    "TypeScript": "Languages",
    "SQL": "Languages",
    "R": "Languages",
    "Go": "Languages",
    "Bash": "Languages",
    "HTML": "Languages",
    "CSS": "Languages",
    "Sass": "Languages",
    # Frameworks & Libraries
    "Django": "Frameworks & Libraries",
    "FastAPI": "Frameworks & Libraries",
    "Flask": "Frameworks & Libraries",
    "SQLAlchemy": "Frameworks & Libraries",
    "Alembic": "Frameworks & Libraries",
    "Celery": "Frameworks & Libraries",
    "Spring Boot": "Frameworks & Libraries",
    "Spring MVC": "Frameworks & Libraries",
    "Spring Security": "Frameworks & Libraries",
    "Spring Data JPA": "Frameworks & Libraries",
    "Hibernate": "Frameworks & Libraries",
    "React": "Frameworks & Libraries",
    "Angular": "Frameworks & Libraries",
    "AngularJS": "Frameworks & Libraries",
    "jQuery": "Frameworks & Libraries",
    "Vue.js": "Frameworks & Libraries",
    "Next.js": "Frameworks & Libraries",
    "Tailwind CSS": "Frameworks & Libraries",
    "Redux": "Frameworks & Libraries",
    "Zustand": "Frameworks & Libraries",
    "Node.js": "Frameworks & Libraries",
    "Express.js": "Frameworks & Libraries",
    "GraphQL": "Frameworks & Libraries",
    "REST APIs": "Frameworks & Libraries",
    "Gunicorn": "Frameworks & Libraries",
    # Data & ML
    "Pandas": "Data & ML",
    "NumPy": "Data & ML",
    "Scikit-learn": "Data & ML",
    "SciPy": "Data & ML",
    "Statsmodels": "Data & ML",
    "XGBoost": "Data & ML",
    "LightGBM": "Data & ML",
    "Matplotlib": "Data & ML",
    "Seaborn": "Data & ML",
    "Plotly": "Data & ML",
    "PyTorch": "Data & ML",
    "TensorFlow": "Data & ML",
    "Hugging Face": "Data & ML",
    "Transformers": "Data & ML",
    "Machine Learning": "Data & ML",
    "Natural Language Processing": "Data & ML",
    "Time Series": "Data & ML",
    "Feature Engineering": "Data & ML",
    "A/B Testing": "Data & ML",
    "Apache Spark": "Data & ML",
    "Apache Airflow": "Data & ML",
    "MLflow": "Data & ML",
    "Weights & Biases": "Data & ML",
    "Kubeflow": "Data & ML",
    "TorchServe": "Data & ML",
    "ONNX": "Data & ML",
    "Triton": "Data & ML",
    "MLOps": "Data & ML",
    "Model Deployment": "Data & ML",
    "CUDA": "Data & ML",
    "Jupyter": "Data & ML",
    "Tableau": "Data & ML",
    "Power BI": "Data & ML",
    "AWS SageMaker": "Data & ML",
    # Databases & Messaging
    "PostgreSQL": "Databases & Messaging",
    "MySQL": "Databases & Messaging",
    "Oracle": "Databases & Messaging",
    "MongoDB": "Databases & Messaging",
    "Redis": "Databases & Messaging",
    "RabbitMQ": "Databases & Messaging",
    "Kafka": "Databases & Messaging",
    "Snowflake": "Databases & Messaging",
    "Google BigQuery": "Databases & Messaging",
    # Cloud & DevOps
    "Docker": "Cloud & DevOps",
    "Kubernetes": "Cloud & DevOps",
    "Terraform": "Cloud & DevOps",
    "Ansible": "Cloud & DevOps",
    "Helm": "Cloud & DevOps",
    "AWS": "Cloud & DevOps",
    "Azure": "Cloud & DevOps",
    "GCP": "Cloud & DevOps",
    "Linux": "Cloud & DevOps",
    "Nginx": "Cloud & DevOps",
    "Apache HTTP Server": "Cloud & DevOps",
    "Vault": "Cloud & DevOps",
    "ArgoCD": "Cloud & DevOps",
    "Jenkins": "Cloud & DevOps",
    "GitHub Actions": "Cloud & DevOps",
    "GitLab CI": "Cloud & DevOps",
    "CI/CD": "Cloud & DevOps",
    "Prometheus": "Cloud & DevOps",
    "Grafana": "Cloud & DevOps",
    "ELK Stack": "Cloud & DevOps",
    "Datadog": "Cloud & DevOps",
    "Networking": "Cloud & DevOps",
    "Microservices": "Cloud & DevOps",
    "Serverless": "Cloud & DevOps",
    "Site Reliability Engineering": "Cloud & DevOps",
    # Testing & Tooling
    "Pytest": "Testing & Tooling",
    "JUnit": "Testing & Tooling",
    "Mockito": "Testing & Tooling",
    "TestNG": "Testing & Tooling",
    "Selenium": "Testing & Tooling",
    "Playwright": "Testing & Tooling",
    "Cypress": "Testing & Tooling",
    "Appium": "Testing & Tooling",
    "Postman": "Testing & Tooling",
    "REST Assured": "Testing & Tooling",
    "Cucumber": "Testing & Tooling",
    "BDD": "Testing & Tooling",
    "JMeter": "Testing & Tooling",
    "k6": "Testing & Tooling",
    "Jest": "Testing & Tooling",
    "React Testing Library": "Testing & Tooling",
    "API Testing": "Testing & Tooling",
    "Regression Testing": "Testing & Tooling",
    "Performance Testing": "Testing & Tooling",
    "Maven": "Testing & Tooling",
    "Gradle": "Testing & Tooling",
    "Webpack": "Testing & Tooling",
    "Vite": "Testing & Tooling",
    "Jira": "Testing & Tooling",
    "TestRail": "Testing & Tooling",
    "Git": "Testing & Tooling",
    "Figma": "Testing & Tooling",
    "Responsive Design": "Testing & Tooling",
    "Accessibility": "Testing & Tooling",
    "SVN": "Testing & Tooling",
    "SOAP APIs": "Testing & Tooling",
    "SAS": "Data & ML",
    "Excel": "Data & ML",
}

ROLE_SPECS: dict[str, dict[str, Any]] = {
    "Python Backend Developer": {
        "core_skills": ["Python", "PostgreSQL", "REST APIs", "Git", "Linux"],
        "modern_skills": ["Django", "FastAPI", "Redis", "Celery", "Docker", "AWS", "Pytest", "SQLAlchemy", "Microservices", "CI/CD", "Kubernetes", "RabbitMQ", "Kafka", "GraphQL", "Alembic", "Gunicorn", "Nginx", "GCP", "Flask", "MySQL", "MongoDB"],
        "legacy_skills": ["Python", "Flask", "Django", "MySQL", "Apache HTTP Server", "Linux", "Git", "REST APIs", "SOAP APIs", "SVN", "Gunicorn", "Celery"],
        "legacy_exclude": ["FastAPI", "Kubernetes", "Docker", "AWS", "GCP", "GraphQL"],
        "transferable_pool": ["React", "Pandas", "Docker", "Terraform", "SQL", "JavaScript", "Prometheus"],
        "titles_by_level": {
            "intern": ["Python Backend Intern", "Software Engineering Intern", "Backend Engineering Intern"],
            "junior": ["Junior Python Developer", "Associate Backend Engineer", "Python Developer"],
            "mid": ["Python Backend Developer", "Backend Software Engineer", "Senior Python Developer"],
            "senior": ["Senior Backend Engineer", "Lead Python Developer", "Staff Python Engineer"],
            "principal": ["Principal Backend Engineer", "Lead Software Architect", "Staff Backend Engineer"],
        },
        "certifications": [
            "AWS Certified Developer - Associate",
            "AWS Certified Solutions Architect - Associate",
            "PCAP - Certified Associate in Python Programming",
            "HashiCorp Certified: Terraform Associate",
            "Google Cloud Associate Cloud Engineer",
        ],
        "degrees": [
            "B.Tech Computer Science",
            "B.S. Computer Science",
            "B.E. Information Technology",
            "M.S. Software Engineering",
            "MCA",
            "B.S. Software Engineering",
        ],
    },
    "Java Backend Developer": {
        "core_skills": ["Java", "REST APIs", "Git", "SQL", "Maven"],
        "modern_skills": ["Spring Boot", "Spring Security", "Spring Data JPA", "Hibernate", "PostgreSQL", "MySQL", "Redis", "Kafka", "RabbitMQ", "Docker", "Kubernetes", "AWS", "Microservices", "JUnit", "Mockito", "Jenkins", "Gradle", "Linux", "CI/CD", "Oracle"],
        "legacy_skills": ["Java", "Spring MVC", "Hibernate", "Oracle", "MySQL", "SOAP APIs", "Maven", "JUnit", "Jenkins", "SVN", "Linux", "SQL", "Apache HTTP Server"],
        "legacy_exclude": ["Spring Boot", "Kubernetes", "Docker", "AWS", "Kafka", "Microservices"],
        "transferable_pool": ["Python", "React", "Terraform", "Prometheus", "Grafana", "JavaScript", "Elasticsearch"],
        "titles_by_level": {
            "intern": ["Java Developer Intern", "Software Engineering Intern", "Backend Intern"],
            "junior": ["Junior Java Developer", "Associate Java Engineer", "Java Software Engineer"],
            "mid": ["Java Backend Developer", "Software Engineer - Java", "Senior Java Developer"],
            "senior": ["Senior Java Backend Engineer", "Tech Lead - Java Platform", "Lead Backend Engineer"],
            "principal": ["Principal Java Architect", "Staff Backend Engineer", "Principal Software Engineer"],
        },
        "certifications": [
            "Oracle Certified Professional: Java SE 17 Developer",
            "Oracle Certified Associate: Java SE Developer",
            "AWS Certified Solutions Architect - Associate",
            "VMware Spring Certified Professional",
            "Certified Kubernetes Application Developer (CKAD)",
        ],
        "degrees": [
            "B.Tech Computer Science",
            "B.E. Computer Engineering",
            "B.S. Computer Science",
            "M.Tech Software Systems",
            "MCA",
            "M.S. Computer Science",
        ],
    },
    "Frontend Developer": {
        "core_skills": ["JavaScript", "HTML", "CSS", "Git"],
        "modern_skills": ["React", "TypeScript", "Next.js", "Tailwind CSS", "Redux", "Zustand", "Angular", "Vue.js", "Sass", "REST APIs", "GraphQL", "Jest", "React Testing Library", "Cypress", "Webpack", "Vite", "Responsive Design", "Accessibility", "Figma", "Node.js"],
        "legacy_skills": ["JavaScript", "HTML", "CSS", "jQuery", "AngularJS", "Sass", "Webpack", "REST APIs", "Git", "SVN", "Responsive Design", "Figma"],
        "legacy_exclude": ["React", "TypeScript", "Next.js", "Tailwind CSS", "Vite", "Zustand"],
        "transferable_pool": ["Node.js", "Express.js", "Python", "Docker", "Playwright", "CI/CD", "AWS"],
        "titles_by_level": {
            "intern": ["Frontend Engineering Intern", "Web Development Intern", "UI Engineering Intern"],
            "junior": ["Junior Frontend Developer", "Associate UI Engineer", "Frontend Developer"],
            "mid": ["Frontend Developer", "UI Software Engineer", "Senior Frontend Developer"],
            "senior": ["Senior Frontend Engineer", "Lead UI Engineer", "Staff Frontend Developer"],
            "principal": ["Principal Frontend Architect", "Staff UI Engineer", "Frontend Tech Lead"],
        },
        "certifications": [
            "Meta Front-End Developer Professional Certificate",
            "AWS Certified Cloud Practitioner",
            "W3Cx Web Accessibility Specialist Certificate",
            "Google UX Design Professional Certificate",
        ],
        "degrees": [
            "B.S. Computer Science",
            "B.Tech Information Technology",
            "B.S. Human-Computer Interaction",
            "B.Des Interaction Design",
            "B.S. Software Engineering",
            "B.Sc. Computer Science",
        ],
    },
    "Full Stack Developer": {
        "core_skills": ["JavaScript", "HTML", "CSS", "Git", "REST APIs"],
        "modern_skills": ["React", "TypeScript", "Next.js", "Node.js", "Express.js", "Python", "Django", "FastAPI", "Flask", "Java", "Spring Boot", "PostgreSQL", "MongoDB", "MySQL", "Redis", "Docker", "AWS", "GraphQL", "Tailwind CSS", "CI/CD", "Angular", "Vue.js", "Redux", "Jest", "Pytest"],
        "legacy_skills": ["JavaScript", "HTML", "CSS", "jQuery", "Python", "Django", "MySQL", "Git", "REST APIs", "Apache HTTP Server", "Linux", "SVN"],
        "legacy_exclude": ["TypeScript", "Next.js", "Docker", "AWS", "FastAPI", "Tailwind CSS"],
        "transferable_pool": ["Kubernetes", "Terraform", "Kafka", "Playwright", "Prometheus", "Nginx", "GCP"],
        "titles_by_level": {
            "intern": ["Full Stack Intern", "Web Engineering Intern", "Software Engineering Intern"],
            "junior": ["Junior Full Stack Developer", "Associate Software Engineer", "Full Stack Engineer"],
            "mid": ["Full Stack Developer", "Software Engineer - Full Stack", "Product Engineer"],
            "senior": ["Senior Full Stack Engineer", "Lead Product Engineer", "Tech Lead - Web Platform"],
            "principal": ["Principal Full Stack Engineer", "Staff Software Engineer", "Engineering Tech Lead"],
        },
        "certifications": [
            "AWS Certified Developer - Associate",
            "AWS Certified Solutions Architect - Associate",
            "MongoDB Certified Developer Associate",
            "Meta Full-Stack Engineer Certificate",
            "Google Cloud Associate Cloud Engineer",
        ],
        "degrees": [
            "B.Tech Computer Science",
            "B.S. Computer Science",
            "B.S. Software Engineering",
            "M.S. Computer Science",
            "B.E. Information Technology",
            "MCA",
        ],
    },
    "Data Scientist": {
        "core_skills": ["Python", "SQL", "Pandas", "NumPy"],
        "modern_skills": ["Scikit-learn", "SciPy", "Statsmodels", "XGBoost", "LightGBM", "Matplotlib", "Seaborn", "Plotly", "Jupyter", "A/B Testing", "Feature Engineering", "Time Series", "Machine Learning", "Natural Language Processing", "PostgreSQL", "Snowflake", "Google BigQuery", "Tableau", "Power BI", "Apache Spark", "Apache Airflow", "PyTorch", "TensorFlow", "R", "AWS", "Git", "Docker"],
        "legacy_skills": ["R", "SQL", "SAS", "Excel", "Statsmodels", "Tableau", "MySQL", "Time Series", "A/B Testing", "Matplotlib", "Jupyter"],
        "legacy_exclude": ["PyTorch", "TensorFlow", "Docker", "AWS", "Apache Spark", "Hugging Face"],
        "transferable_pool": ["FastAPI", "Docker", "AWS", "MLflow", "dbt", "Kubernetes", "Redis"],
        "titles_by_level": {
            "intern": ["Data Science Intern", "Analytics Intern", "Applied Science Intern"],
            "junior": ["Junior Data Scientist", "Associate Data Scientist", "Data Analyst"],
            "mid": ["Data Scientist", "Applied Data Scientist", "Senior Data Analyst"],
            "senior": ["Senior Data Scientist", "Lead Data Scientist", "Staff Data Scientist"],
            "principal": ["Principal Data Scientist", "Lead Applied Scientist", "Head of Decision Science"],
        },
        "certifications": [
            "AWS Certified Machine Learning - Specialty",
            "Google Professional Data Engineer",
            "Databricks Certified Associate Developer",
            "Microsoft Certified: Azure Data Scientist Associate",
            "IBM Data Science Professional Certificate",
        ],
        "degrees": [
            "M.S. Data Science",
            "M.S. Statistics",
            "B.S. Data Science",
            "B.Tech Computer Science",
            "M.S. Applied Mathematics",
            "B.S. Physics",
            "M.Tech Data Analytics",
        ],
    },
    "ML Engineer": {
        "core_skills": ["Python", "Machine Learning", "Git", "Linux"],
        "modern_skills": ["PyTorch", "TensorFlow", "Scikit-learn", "Hugging Face", "Transformers", "MLflow", "Weights & Biases", "Docker", "Kubernetes", "AWS", "GCP", "AWS SageMaker", "FastAPI", "TorchServe", "ONNX", "Triton", "Apache Airflow", "Kubeflow", "Redis", "PostgreSQL", "SQL", "Pandas", "NumPy", "CUDA", "CI/CD", "Model Deployment", "MLOps", "Natural Language Processing"],
        "legacy_skills": ["Python", "Scikit-learn", "SQL", "Pandas", "NumPy", "PostgreSQL", "Linux", "Git", "Flask", "Feature Engineering"],
        "legacy_exclude": ["Hugging Face", "Transformers", "Triton", "Kubeflow", "Kubernetes", "CUDA"],
        "transferable_pool": ["Terraform", "Go", "Apache Spark", "Prometheus", "Grafana", "Kafka", "Django"],
        "titles_by_level": {
            "intern": ["Machine Learning Intern", "ML Engineering Intern", "AI Research Intern"],
            "junior": ["Junior ML Engineer", "Associate Machine Learning Engineer", "ML Engineer"],
            "mid": ["ML Engineer", "Machine Learning Engineer", "Applied ML Engineer"],
            "senior": ["Senior ML Engineer", "Lead Machine Learning Engineer", "Staff ML Engineer"],
            "principal": ["Principal ML Engineer", "Staff MLOps Architect", "Lead AI Infrastructure Engineer"],
        },
        "certifications": [
            "AWS Certified Machine Learning - Specialty",
            "Google Cloud Professional Machine Learning Engineer",
            "DeepLearning.AI TensorFlow Developer Certificate",
            "Certified Kubernetes Application Developer (CKAD)",
            "Databricks Certified Machine Learning Associate",
        ],
        "degrees": [
            "M.S. Machine Learning",
            "M.S. Computer Science",
            "M.Tech Artificial Intelligence",
            "B.Tech Computer Science",
            "B.S. Electrical Engineering",
            "B.S. Computer Science",
            "M.S. Data Science",
        ],
    },
    "DevOps Engineer": {
        "core_skills": ["Linux", "Docker", "Git", "CI/CD"],
        "modern_skills": ["Kubernetes", "Terraform", "Ansible", "AWS", "Azure", "GCP", "Jenkins", "GitHub Actions", "GitLab CI", "ArgoCD", "Prometheus", "Grafana", "ELK Stack", "Datadog", "Bash", "Python", "Go", "Helm", "Nginx", "Vault", "Networking", "PostgreSQL", "Redis", "Site Reliability Engineering", "Serverless"],
        "legacy_skills": ["Linux", "Bash", "Jenkins", "Ansible", "Nginx", "Apache HTTP Server", "Networking", "Git", "SVN", "Python", "MySQL", "Monitoring"],
        "legacy_exclude": ["Kubernetes", "Terraform", "ArgoCD", "GitHub Actions", "Helm", "AWS"],
        "transferable_pool": ["FastAPI", "Java", "SQL", "Pytest", "k6", "Security", "Kafka"],
        "titles_by_level": {
            "intern": ["DevOps Intern", "Cloud Infrastructure Intern", "SRE Intern"],
            "junior": ["Junior DevOps Engineer", "Associate Cloud Engineer", "DevOps Engineer"],
            "mid": ["DevOps Engineer", "Site Reliability Engineer", "Cloud Infrastructure Engineer"],
            "senior": ["Senior DevOps Engineer", "Lead SRE", "Staff Cloud Engineer"],
            "principal": ["Principal DevOps Architect", "Principal SRE", "Staff Infrastructure Engineer"],
        },
        "certifications": [
            "Certified Kubernetes Administrator (CKA)",
            "HashiCorp Certified: Terraform Associate",
            "AWS Certified Solutions Architect - Associate",
            "AWS Certified DevOps Engineer - Professional",
            "Google Cloud Professional Cloud DevOps Engineer",
            "Microsoft Certified: Azure Administrator Associate",
        ],
        "degrees": [
            "B.Tech Computer Science",
            "B.S. Information Systems",
            "B.S. Computer Networking",
            "B.E. Electronics and Communication",
            "B.S. Computer Science",
            "M.S. Cloud Computing",
        ],
    },
    "QA Engineer": {
        "core_skills": ["Git", "Jira", "API Testing", "Regression Testing"],
        "modern_skills": ["Selenium", "Playwright", "Cypress", "Appium", "Postman", "REST Assured", "JUnit", "TestNG", "Pytest", "Java", "Python", "JavaScript", "TypeScript", "SQL", "Jenkins", "GitHub Actions", "TestRail", "JMeter", "k6", "Cucumber", "BDD", "Performance Testing", "Docker", "CI/CD"],
        "legacy_skills": ["Selenium", "JUnit", "TestNG", "Java", "Jenkins", "Jira", "TestRail", "SQL", "JMeter", "Regression Testing", "SVN"],
        "legacy_exclude": ["Playwright", "Cypress", "k6", "Docker", "GitHub Actions", "TypeScript"],
        "transferable_pool": ["Bash", "AWS", "Linux", "PostgreSQL", "React", "FastAPI"],
        "titles_by_level": {
            "intern": ["QA Engineering Intern", "Software Test Intern", "SDET Intern"],
            "junior": ["Junior QA Engineer", "Associate QA Analyst", "QA Automation Engineer"],
            "mid": ["QA Engineer", "Senior QA Automation Engineer", "SDET"],
            "senior": ["Senior SDET", "Lead QA Engineer", "QA Automation Lead"],
            "principal": ["Principal QA Architect", "Staff SDET", "Test Engineering Lead"],
        },
        "certifications": [
            "ISTQB Certified Tester Foundation Level (CTFL)",
            "ISTQB Certified Tester - Test Automation Engineer",
            "AWS Certified Cloud Practitioner",
            "Certified Selenium Professional",
        ],
        "degrees": [
            "B.Tech Information Technology",
            "B.S. Computer Science",
            "B.E. Computer Science",
            "BCA",
            "B.S. Software Engineering",
            "MCA",
        ],
    },
}

DEPLOYMENT_SKILLS = {
    "Docker",
    "Kubernetes",
    "FastAPI",
    "TorchServe",
    "ONNX",
    "Triton",
    "AWS SageMaker",
    "MLOps",
    "Model Deployment",
}

ML_PROJECT_KEYWORDS = {
    "Machine Learning",
    "PyTorch",
    "TensorFlow",
    "Scikit-learn",
    "XGBoost",
    "LightGBM",
    "Hugging Face",
    "Transformers",
    "Natural Language Processing",
}

# Remove any skills from transferable pools that aren't in SKILL_CATEGORIES cleanly
for _role, _spec in ROLE_SPECS.items():
    _spec["transferable_pool"] = [
        s for s in _spec["transferable_pool"] if s in SKILL_CATEGORIES
    ]
    _spec["legacy_skills"] = [
        s for s in _spec["legacy_skills"] if s in SKILL_CATEGORIES
    ]

# ---------------------------------------------------------------------------
# Fictional World Pools (Companies, Locations, Universities, Domains)
# ---------------------------------------------------------------------------

COMPANY_PREFIXES = [
    "Northstar", "Vertex", "Cloudbridge", "Kestrel", "Bluepeak",
    "Alder", "Clearline", "Redwood", "Brightpath", "Copperleaf",
    "Harbor", "Summit", "Silverline", "Cedar", "Meridian",
    "Crestview", "Pulsewave", "Dataforge", "Codecraft", "Ironwood",
    "Mosaic", "Stratos", "Solstice", "Granite", "Vanguard",
    "Nimbus", "Beacon", "Quarry", "Keystone", "Trellis",
    "Lumen", "Cairn", "Saffron", "Osprey", "Lattice",
    "Driftwood", "Banyan", "Helios", "Vector", "Pinecrest",
    "Riverbend", "Skyline", "Cobalt", "Aegis", "Ridgeway",
]

COMPANY_SUFFIXES = [
    "Systems", "Labs", "Technologies", "Analytics", "Software",
    "Cloud", "Digital", "Health", "Commerce", "Finance",
    "Logistics", "Media", "Platforms", "Data", "Solutions",
    "Networks", "Retail", "Pay", "Security", "Insights",
]

CITIES = [
    "Austin, TX", "Seattle, WA", "Denver, CO", "Boston, MA",
    "Chicago, IL", "Atlanta, GA", "Raleigh, NC", "San Jose, CA",
    "Portland, OR", "Minneapolis, MN", "New York, NY", "San Diego, CA",
    "Bengaluru, India", "Pune, India", "Hyderabad, India", "Chennai, India",
    "Toronto, Canada", "Vancouver, Canada", "London, UK", "Dublin, Ireland",
    "Berlin, Germany", "Amsterdam, Netherlands",
]

UNIVERSITIES = [
    "Northbrook State University",
    "Riverdale Institute of Technology",
    "Oakridge University",
    "Westbridge Polytechnic",
    "Silvercreek Technical University",
    "Lakeshore College of Engineering",
    "Greenvalley University",
    "Maplewood Institute of Science",
    "Harborview University",
    "Crestmont Engineering College",
    "Clearwater Technological University",
    "Highland State University",
    "Stonebridge Institute of Technology",
    "Eastgate University",
    "Cedarhill College of Science",
    "Bayview Polytechnic Institute",
    "Suncrest University",
    "Pineridge Technical College",
]

DOMAINS = [
    "e-commerce checkout",
    "B2B SaaS billing",
    "healthcare scheduling",
    "freight and logistics routing",
    "fintech payments processing",
    "HR workforce analytics",
    "ad-tech real-time bidding",
    "ed-tech learning management",
    "IoT sensor telemetry",
    "travel and hotel booking",
    "cybersecurity alert triage",
    "insurance claims adjudication",
    "digital media streaming",
    "supply chain demand forecasting",
    "online marketplace search",
    "developer productivity tooling",
    "cloud FinOps cost tracking",
    "customer support ticketing",
    "property listings management",
    "telecom usage metering",
]

ACTION_VERBS = [
    "Architected", "Engineered", "Built", "Designed", "Delivered",
    "Implemented", "Refactored", "Automated", "Scaled", "Optimized",
    "Spearheaded", "Streamlined", "Migrated", "Modernized", "Maintained",
    "Developed", "Consolidated", "Integrated", "Launched", "Led",
]

ROLE_BULLET_TEMPLATES: dict[str, list[str]] = {
    "Python Backend Developer": [
        "{verb} high-throughput services for {domain} using {t1} and {t2}, cutting p95 latency by {pct}% under {rps} req/s peak traffic.",
        "{verb} asynchronous job pipelines with {t1} and {t2} to process {vol}k daily background events with dead-letter retry guarantees.",
        "{verb} schema migrations and query-tuning workflows in {t1}, shrinking report generation time from {slow}s down to {fast}s.",
        "{verb} versioned API endpoints supporting {users}k monthly accounts, enforcing OAuth2 scopes, rate limiting, and structured audit logs.",
        "{verb} containerized deployment workflows using {t1} and {t2}, trimming release rollback recovery time to under {mins} minutes.",
        "{verb} automated contract and regression test suites with {t1}, elevating branch coverage from {cov_old}% to {cov_new}%.",
        "{verb} caching layers backed by {t1} that reduced primary database read load by {pct}% across peak {domain} traffic windows.",
        "{verb} idempotent webhook ingestion handlers for {domain}, eliminating duplicate billing records across {vol}k monthly events.",
        "{verb} structured observability dashboards and error budgets tied to Slack alerts, lowering mean time to recovery by {pct}%.",
        "{verb} modular service boundaries during a monolith decomposition project, enabling independent deployments for {teams} product squads.",
        "{verb} batch ETL importers validating incoming partner payloads before persisting records into {t1} with transactional rollbacks.",
        "{verb} API pagination, cursor indexing, and bulk-export endpoints for enterprise tenants handling {vol}k+ line items.",
        "Mentored {mentees} engineers through architecture RFC reviews, pair debugging, and production incident postmortems for {domain}.",
        "Collaborated closely with frontend and product teams on {domain} to define SLAs, backward-compatible contracts, and phased rollout flags.",
    ],
    "Java Backend Developer": [
        "{verb} fault-tolerant backend microservices for {domain} built on {t1} and {t2}, sustaining {avail}% service availability.",
        "{verb} event-driven messaging consumers with {t1}, processing {vol}k domain transactions per hour with strict ordering.",
        "{verb} complex relational queries and connection-pool settings in {t1}, improving peak checkout throughput by {pct}%.",
        "{verb} secure authentication and RBAC authorization filters across {services} internal services handling {users}k active users.",
        "{verb} CI pipelines running static analysis, integration tests, and container image scans, reducing escaped defects by {pct}%.",
        "{verb} resilience patterns including circuit breakers, bulkheads, and exponential retries across downstream {domain} APIs.",
        "{verb} legacy batch reconciliation jobs into scheduled services, trimming nightly processing windows from {slow} hours to {fast} hours.",
        "{verb} automated unit and integration coverage using {t1} and {t2}, pushing critical payment module coverage above {cov_new}%.",
        "{verb} multi-region failover runbooks and blue-green deployment checks supporting zero-downtime releases for {teams} teams.",
        "{verb} memory-profiling and GC-tuning optimizations that decreased JVM pause times by {pct}% during seasonal traffic spikes.",
        "{verb} standardized OpenAPI specifications and client SDK templates used internally across {services} backend repositories.",
        "{verb} audit-trail persistence for regulated {domain} workflows, meeting internal compliance checks ahead of schedule.",
        "Guided {mentees} junior developers on clean layering, SOLID design, and database deadlock troubleshooting within {domain}.",
        "Partnered with SRE and security teams to triage CVEs, upgrade dependencies, and validate disaster-recovery drills for {domain}.",
    ],
    "Frontend Developer": [
        "{verb} responsive, accessible web interfaces for {domain} using {t1} and {t2}, serving {users}k monthly active users.",
        "{verb} a reusable component library of {comps}+ documented UI primitives, reducing duplicate stylesheet code by {pct}%.",
        "{verb} code-splitting, lazy loading, and bundle-size budgets that lowered Largest Contentful Paint from {slow}s to {fast}s.",
        "{verb} client-side state synchronization and optimistic updates using {t1}, cutting perceived form-submission latency by {pct}%.",
        "{verb} keyboard-navigation, ARIA semantics, and high-contrast theming fixes to achieve WCAG 2.1 AA compliance across core flows.",
        "{verb} automated component and end-to-end verification suites with {t1} and {t2}, catching visual regressions prior to merge.",
        "{verb} interactive dashboards with sortable grids, multi-facet filters, and CSV exports for {domain} operations analysts.",
        "{verb} design-token pipelines bridging Figma specs and {t1} utility classes, accelerating design-to-prod handoff by {pct}%.",
        "{verb} internationalization and localized currency/date formatting supporting rollout across {regions} regional markets.",
        "{verb} real-time notification banners and inline validation UX for high-stakes {domain} checkout and onboarding forms.",
        "{verb} progressive migration of legacy views onto modern {t1} architecture with zero disruption to daily customer traffic.",
        "{verb} frontend error-tracking hooks and Web Vitals telemetry feeding weekly performance triage meetings.",
        "Conducted UX reviews and paired with backend engineers on {domain} to tighten API response shapes and eliminate redundant round trips.",
        "Mentored {mentees} engineers on state-management boundaries, hook lifecycles, and clean CSS architecture for {domain}.",
    ],
    "Full Stack Developer": [
        "{verb} end-to-end features for {domain} spanning {t1} interfaces and {t2} APIs, lifting workflow completion rates by {pct}%.",
        "{verb} unified authentication, session refresh, and role-based permissions across web client and server services for {users}k users.",
        "{verb} relational and document data models powering searchable catalogs, cutting p95 lookup latency down to {fast}ms.",
        "{verb} self-service tenant onboarding dashboards with webhook setup, usage charts, and automated email confirmations.",
        "{verb} CI/CD checks covering linting, API contract validation, and UI smoke tests, reducing production hotfixes by {pct}%.",
        "{verb} containerized local and staging stacks using {t1}, cutting new-developer environment setup from 2 days to {mins} minutes.",
        "{verb} background notification queues and real-time UI status updates handling {vol}k daily {domain} events.",
        "{verb} billing subscription tiers, invoice PDF exports, and proration logic integrated with sandbox payment webhooks.",
        "{verb} shared validation schemas across frontend and backend boundaries, eliminating mismatch bugs between client and server.",
        "{verb} progressive performance tuning across both SQL queries and React rendering loops, dropping page load times by {pct}%.",
        "{verb} internal operations consoles enabling support teams to resolve {domain} escalations {pct}% faster without DB access.",
        "{verb} feature-flag rollouts and A/B instrumentation for pricing and navigation experiments across {teams} product squads.",
        "Owned {domain} features from initial technical discovery through production monitoring and iterative post-launch polish.",
        "Reviewed pull requests across UI and API layers, mentoring {mentees} peers on pragmatic testing and observability in {domain}.",
    ],
    "Data Scientist": [
        "{verb} predictive propensity and churn models for {domain} using {t1} and {t2}, driving a {pct}% lift in retention campaigns.",
        "{verb} SQL feature pipelines aggregating {vol}M+ behavioral records weekly into clean analytical tables for downstream modeling.",
        "{verb} controlled A/B experimentation frameworks with CUPED variance reduction, cutting average experiment runtime by {pct}%.",
        "{verb} interactive executive dashboards highlighting cohort health, funnel drop-off, and revenue drivers across {regions} regions.",
        "{verb} time-series demand forecasting models that lowered inventory stockout error (MAPE) by {pct}% across peak cycles.",
        "{verb} text-classification and entity-extraction workflows over {vol}k support tickets to prioritize high-urgency escalations.",
        "{verb} anomaly-detection scoring jobs flagging fraudulent {domain} transactions before manual analyst review queues.",
        "{verb} reproducible notebooks, data-quality assertions, and documentation templates used by {teams} analytics stakeholders.",
        "{verb} customer segmentation clustering pipelines that helped marketing teams reallocate spend with {pct}% higher ROI.",
        "{verb} uplift modeling and threshold-optimization analyses balancing precision-recall tradeoffs against operational review cost.",
        "{verb} automated drift checks monitoring weekly feature distributions and missing-value rates in upstream warehouse feeds.",
        "{verb} KPI definitions in partnership with finance and product leads, resolving cross-team reporting discrepancies.",
        "Presented {domain} model trade-offs, confidence intervals, and rollout recommendations directly to non-technical VP stakeholders.",
        "Mentored {mentees} analysts on hypothesis framing, leakage prevention, and clean SQL window functions for {domain}.",
    ],
    "ML Engineer": [
        "{verb} low-latency model-serving APIs for {domain} using {t1} and {t2}, maintaining p99 inference under {fast}ms at {rps} req/s.",
        "{verb} distributed training and hyperparameter-sweep pipelines with {t1}, shortening experimentation cycles from {slow}h to {fast}h.",
        "{verb} automated model-registry, lineage tracking, and promotion gates using {t1}, guaranteeing reproducible releases.",
        "{verb} quantization and batching optimizations that slashed GPU serving spend by {pct}% with under 0.5% accuracy delta.",
        "{verb} scheduled batch-inference and feature-backfill DAGs processing {vol}M records nightly with schema-drift alerts.",
        "{verb} embedding-retrieval and reranking prototypes for {domain} search, lifting top-5 click-through relevance by {pct}%.",
        "{verb} shadow-deployment and canary rollback harnesses allowing safe online evaluation before full traffic cutover.",
        "{verb} fine-tuning pipelines for domain-specific NLP classifiers built on {t1}, raising macro-F1 from 0.{f1_old} to 0.{f1_new}.",
        "{verb} data-validation and label-consistency checks blocking corrupted snapshots prior to scheduled retraining runs.",
        "{verb} containerized training environments and dependency locks eliminating environment drift between research and production.",
        "{verb} latency/throughput load-testing harnesses and autoscaling policies tailored for spiky {domain} inference traffic.",
        "{verb} GPU memory profiling and mixed-precision training tweaks that improved multi-epoch training throughput by {pct}%.",
        "Partnered with data scientists and backend engineers to turn {domain} notebooks into reliable, SLA-backed services.",
        "Authored runbooks covering model rollback, feature staleness recovery, and drift escalation procedures for {domain}.",
    ],
    "DevOps Engineer": [
        "{verb} reusable infrastructure-as-code modules using {t1} and {t2} across {envs} multi-region cloud environments, eliminating manual console drift.",
        "{verb} production container orchestration clusters running {services}+ microservices with automated HPA scaling and pod disruption budgets.",
        "{verb} CI/CD release pipelines featuring immutable artifact tagging, security scanning, and canary rollbacks, cutting deploy time by {pct}%.",
        "{verb} centralized observability stacks using {t1} and {t2} covering logs, metrics, and distributed traces across {domain} services.",
        "{verb} secrets rotation, least-privilege IAM policies, and network segmentation controls hardening staging and production VPCs.",
        "{verb} cloud cost-governance dashboards and spot-instance scheduling that cut monthly compute expenditure by {pct}%.",
        "{verb} disaster-recovery drills and automated backup verification scripts achieving RPO under {mins} minutes and RTO under 30 minutes.",
        "{verb} zero-downtime ingress migrations and TLS certificate automation serving {rps}k peak edge requests safely.",
        "{verb} golden-path service templates and internal developer CLI workflows reducing onboarding time for new microservices by {pct}%.",
        "{verb} automated database failover checks and replication-lag alerts guarding stateful {domain} workloads.",
        "{verb} incident-response playbooks and blameless postmortem tracking that lowered repeat severity-1 alerts by {pct}%.",
        "{verb} multi-environment GitOps synchronization workflows enforcing PR-reviewed declarative manifests for {teams} engineering teams.",
        "Coordinated quarterly penetration-test remediations, OS patching windows, and kernel hardening baselines for {domain}.",
        "Participated in on-call rotation and mentored {mentees} engineers on Linux debugging, networking, and reliability patterns for {domain}.",
    ],
    "QA Engineer": [
        "{verb} end-to-end automated regression suites for {domain} using {t1} and {t2}, cutting manual release sign-off time by {pct}%.",
        "{verb} API contract and negative-path validation suites covering {services}+ endpoints across staging environments.",
        "{verb} CI-integrated smoke and sanity gates blocking defective pull requests prior to shared QA deployments.",
        "{verb} load and stress test plans modeling {rps} concurrent virtual users, uncovering database bottlenecks before launch.",
        "{verb} cross-browser and responsive verification matrices eliminating flaky selectors and reducing false failures by {pct}%.",
        "{verb} reusable test-data builders and mock fixtures enabling parallel suite execution in under {mins} minutes.",
        "{verb} defect triage workflows, root-cause reproduction notes, and release readiness scorecards across {teams} agile squads.",
        "{verb} BDD feature specifications aligned with product acceptance criteria to close edge-case gaps early in sprint planning.",
        "{verb} mobile and web exploratory testing charters for checkout, notification, and account-recovery journeys.",
        "{verb} nightly regression reporting pipelines publishing failure trends and flaky-test quarantines to engineering Slack channels.",
        "{verb} migration verification checklists validating parity between legacy {domain} modules and redesigned APIs.",
        "Partnered closely with developers on {domain} to tighten unit-test boundaries and shift defect discovery earlier in the SDLC.",
        "Mentored {mentees} junior QA analysts on locator resilience, HTTP debugging, and risk-based test prioritization for {domain}.",
    ],
}

PROJECT_BLUEPRINTS: dict[str, list[dict[str, Any]]] = {
    "Python Backend Developer": [
        {"name": "Multi-Tenant Billing API", "tech": ["Python", "FastAPI", "PostgreSQL", "Redis", "Docker"], "desc": "Built a multi-tenant subscription billing service handling metered usage ingestion, webhook retries, idempotent invoicing, and Redis-backed rate limiting with automated schema migrations."},
        {"name": "Async Document Processing Engine", "tech": ["Python", "Django", "Celery", "RabbitMQ", "PostgreSQL"], "desc": "Engineered a distributed ingestion pipeline that validates uploaded CSV and PDF batches asynchronously, retries transient failures with exponential backoff, and exposes status polling APIs."},
        {"name": "E-Commerce Inventory Microservice", "tech": ["Python", "Flask", "PostgreSQL", "Redis", "Docker"], "desc": "Designed a stock-reservation microservice supporting optimistic locking, expiring holds, bulk catalog updates, and sub-50ms SKU availability checks under bursty flash-sale loads."},
        {"name": "Real-Time Notification Gateway", "tech": ["Python", "FastAPI", "Kafka", "PostgreSQL", "AWS"], "desc": "Implemented an event-driven notification dispatcher routing transactional email and webhook alerts across tenant-specific throttling rules and dead-letter audit tables."},
        {"name": "Healthcare Appointment Scheduler API", "tech": ["Python", "Django", "PostgreSQL", "Pytest", "REST APIs"], "desc": "Developed a clinic scheduling backend enforcing timezone-safe slot allocation, conflict detection, role-based access controls, and automated waitlist promotion workflows."},
        {"name": "Audit-Log Aggregation Service", "tech": ["Python", "SQLAlchemy", "Alembic", "PostgreSQL", "Docker"], "desc": "Created an immutable compliance log collector accepting batched events from internal services with cursor pagination, retention partitioning, and CSV export streaming."},
        {"name": "Partner Webhook Relay", "tech": ["Python", "FastAPI", "Redis", "Celery", "AWS"], "desc": "Built a signed outbound webhook delivery engine with HMAC verification headers, per-endpoint circuit breakers, delivery replay endpoints, and Prometheus latency metrics."},
        {"name": "Job Queue Telemetry Console API", "tech": ["Python", "Flask", "MySQL", "Redis", "Gunicorn"], "desc": "Shipped a REST API tracking worker throughput, stuck-job alerts, and SLA breach trends across heterogeneous background task queues."},
        {"name": "Feature Flag Evaluation Backend", "tech": ["Python", "FastAPI", "PostgreSQL", "Redis", "Docker"], "desc": "Implemented a deterministic percentage-rollout flag service using consistent hashing, Redis pub/sub cache invalidation, and versioned rollout audit trails."},
        {"name": "Expense Approval Workflow API", "tech": ["Python", "Django", "MySQL", "Celery", "REST APIs"], "desc": "Built multi-stage approval routing for employee reimbursements with receipt validation rules, configurable policy thresholds, and scheduled reminder digests."},
    ],
    "Java Backend Developer": [
        {"name": "Distributed Order Ledger", "tech": ["Java", "Spring Boot", "PostgreSQL", "Kafka", "Docker"], "desc": "Implemented an event-sourced order ledger guaranteeing atomic state transitions, idempotent Kafka consumption, and reconciled daily settlement summaries."},
        {"name": "OAuth2 Identity Gateway", "tech": ["Java", "Spring Boot", "Spring Security", "Redis", "MySQL"], "desc": "Built a centralized token issuance and RBAC policy service supporting JWT rotation, refresh-token revocation lists, and tenant-scoped API keys."},
        {"name": "Fraud Rules Evaluation Engine", "tech": ["Java", "Spring Boot", "Kafka", "Redis", "PostgreSQL"], "desc": "Designed a low-latency transaction scoring pipeline evaluating configurable velocity rules with sliding-window counters and structured audit persistence."},
        {"name": "Insurance Claims Workflow Service", "tech": ["Java", "Spring Data JPA", "Hibernate", "Oracle", "JUnit"], "desc": "Engineered a multi-step claims adjudication backend encapsulating document verification states, SLA escalation timers, and Mockito-verified service contracts."},
        {"name": "Catalog Search Sync Service", "tech": ["Java", "Spring Boot", "RabbitMQ", "MySQL", "Docker"], "desc": "Created a change-data sync service consuming product catalog updates, transforming nested attributes, and updating downstream read replicas reliably."},
        {"name": "Rate-Limited Partner API Proxy", "tech": ["Java", "Spring Boot", "Redis", "Docker", "AWS"], "desc": "Delivered a gateway enforcing per-tier token-bucket quotas, request tracing IDs, circuit-breaker fallbacks, and automated latency alerts."},
        {"name": "Batch Settlement Reconciler", "tech": ["Java", "Hibernate", "PostgreSQL", "Maven", "JUnit"], "desc": "Built a nightly reconciliation engine cross-checking processor CSV feeds against internal ledgers, surfacing discrepancies through structured exception queues."},
        {"name": "Hospital Lab Results API", "tech": ["Java", "Spring Boot", "PostgreSQL", "Spring Security", "REST APIs"], "desc": "Developed a secure lab-report backend with fine-grained provider permissions, encrypted field handling, and paginated diagnostic history endpoints."},
        {"name": "Fleet Telemetry Ingestor", "tech": ["Java", "Spring Boot", "Kafka", "MySQL", "Kubernetes"], "desc": "Engineered a high-volume GPS ingestion service validating incoming device frames, detecting geofence crossings, and persisting hourly rollups."},
    ],
    "Frontend Developer": [
        {"name": "Design System & Component Kit", "tech": ["React", "TypeScript", "Tailwind CSS", "Jest", "Figma"], "desc": "Authored 45+ accessible, themeable UI primitives including data grids, modals, and form controls with interactive Storybook documentation and unit tests."},
        {"name": "Analytics Command Dashboard", "tech": ["React", "TypeScript", "Redux", "REST APIs", "CSS"], "desc": "Built a real-time KPI dashboard featuring virtualized tables, multi-facet filter builders, saved views, and client-side CSV exports without frame drops."},
        {"name": "Accessible Checkout Storefront", "tech": ["Next.js", "TypeScript", "Tailwind CSS", "React", "Responsive Design"], "desc": "Created a mobile-first checkout experience achieving WCAG 2.1 AA compliance, server-rendered product routes, optimistic cart updates, and sub-2s LCP."},
        {"name": "Collaborative Kanban Workspace", "tech": ["React", "JavaScript", "Zustand", "HTML", "CSS"], "desc": "Developed a drag-and-drop task board supporting keyboard shortcuts, optimistic card reordering, inline commenting, and offline draft recovery."},
        {"name": "Enterprise Admin Portal", "tech": ["Angular", "TypeScript", "Sass", "REST APIs", "Cypress"], "desc": "Implemented a role-aware operations portal featuring dynamic permission menus, bulk CSV onboarding wizards, and automated Cypress E2E flows."},
        {"name": "Developer Docs & API Explorer", "tech": ["Next.js", "React", "TypeScript", "Tailwind CSS", "Vite"], "desc": "Shipped a fast documentation site with instant client-side search, interactive request builders, syntax-highlighted code snippets, and dark mode."},
        {"name": "Financial Portfolio Tracker UI", "tech": ["Vue.js", "JavaScript", "Tailwind CSS", "REST APIs", "HTML"], "desc": "Engineered interactive allocation charts, watchlist sorting, multi-currency toggles, and responsive mobile cards backed by live polling hooks."},
        {"name": "Legacy Portal Modernization", "tech": ["JavaScript", "HTML", "CSS", "jQuery", "Sass"], "desc": "Refactored mission-critical reporting screens with modular stylesheets, accessible tables, and faster client-side filtering across legacy browsers."},
        {"name": "Patient Self-Service Booking UI", "tech": ["React", "TypeScript", "React Testing Library", "CSS", "Accessibility"], "desc": "Built a guided appointment booking wizard with screen-reader announcements, inline validation, timezone conversion, and high unit-test coverage."},
    ],
    "Full Stack Developer": [
        {"name": "SaaS Project Tracker Platform", "tech": ["React", "Django", "PostgreSQL", "Docker", "Tailwind CSS"], "desc": "Built a full-stack workspace with drag-and-drop sprint boards, JWT authentication, role-scoped REST APIs, activity timelines, and containerized local deployment."},
        {"name": "Marketplace Listings & Messaging App", "tech": ["Next.js", "TypeScript", "Node.js", "PostgreSQL", "Redis"], "desc": "Shipped a two-sided marketplace supporting filtered full-text search, image uploads, buyer-seller threads, saved alerts, and Redis session caching."},
        {"name": "Course Learning Management System", "tech": ["React", "FastAPI", "PostgreSQL", "Docker", "AWS"], "desc": "Delivered an LMS enabling instructors to publish modules, quizzes, and grading rubrics while tracking learner progress charts across cohorts."},
        {"name": "Invoice & Expense Management Suite", "tech": ["React", "Django", "MySQL", "Redis", "REST APIs"], "desc": "Engineered a multi-user billing app featuring recurring invoice generation, receipt uploads, approval workflows, and downloadable PDF statements."},
        {"name": "Developer Issue Triage Portal", "tech": ["Angular", "Spring Boot", "PostgreSQL", "Docker", "TypeScript"], "desc": "Created an internal engineering tracker integrating webhook status updates, SLA countdown badges, saved filter queries, and CSV reporting."},
        {"name": "Team Polling & Retro Board", "tech": ["React", "Node.js", "Express.js", "MongoDB", "JavaScript"], "desc": "Developed a real-time retrospective tool with anonymous voting rounds, timer controls, action-item assignment, and Markdown summary exports."},
        {"name": "Smart Inventory Control Panel", "tech": ["Vue.js", "Flask", "PostgreSQL", "Docker", "REST APIs"], "desc": "Built a warehouse dashboard unifying barcode scan ingestion, low-stock threshold alerts, reorder drafts, and supplier lead-time visualizations."},
        {"name": "Talent Screening & Interview Hub", "tech": ["React", "Django", "PostgreSQL", "TypeScript", "Celery"], "desc": "Implemented candidate stage tracking, structured feedback rubrics, calendar slot coordination, and asynchronous email notifications."},
        {"name": "Cloud Cost Visibility Web App", "tech": ["Next.js", "FastAPI", "PostgreSQL", "Redis", "AWS"], "desc": "Designed a full-stack FinOps portal aggregating tagged usage metrics, budget anomaly warnings, and department chargeback exports."},
    ],
    "Data Scientist": [
        {"name": "Customer Churn Prediction Pipeline", "tech": ["Python", "SQL", "Pandas", "Scikit-learn", "XGBoost"], "desc": "Built an end-to-end churn scoring pipeline combining RFM and support-ticket features, calibrated probabilities via isotonic regression, and lift charts for CRM targeting."},
        {"name": "Retail Demand Forecasting Study", "tech": ["Python", "Pandas", "NumPy", "Time Series", "Statsmodels"], "desc": "Modeled weekly SKU demand across 120 stores incorporating holiday seasonality and promo flags, reducing forecast RMSE by 18% against naive baselines."},
        {"name": "Support Ticket NLP Classifier", "tech": ["Python", "Pandas", "Scikit-learn", "Natural Language Processing", "SQL"], "desc": "Trained a multi-class routing model over 90k historical tickets using TF-IDF and logistic/gradient-boosted ensembles with error-analysis notebooks."},
        {"name": "Experimentation Analytics Toolkit", "tech": ["Python", "SQL", "SciPy", "A/B Testing", "Plotly"], "desc": "Created a reusable A/B test evaluation package computing sample-size power, sequential stopping bounds, guardrail metrics, and interactive cohort plots."},
        {"name": "Credit Default Risk Scorecard", "tech": ["Python", "SQL", "Pandas", "LightGBM", "Feature Engineering"], "desc": "Developed an interpretable default-risk model featuring weight-of-evidence binning, SHAP feature attribution reports, and fairness slice audits."},
        {"name": "E-Commerce Product Recommendation Engine", "tech": ["Python", "Pandas", "Scikit-learn", "Machine Learning", "SQL"], "desc": "Prototyped hybrid collaborative and content-based item recommendations evaluated offline with NDCG@10 and catalog coverage diagnostics."},
        {"name": "Healthcare Readmission Risk Analysis", "tech": ["Python", "SQL", "Pandas", "Scikit-learn", "Seaborn"], "desc": "Analyzed anonymized discharge cohorts to surface 30-day readmission drivers, building calibrated risk tiers documented for clinical operations."},
        {"name": "Actuarial Loss Trend Dashboard", "tech": ["R", "SQL", "Statsmodels", "Tableau", "Time Series"], "desc": "Modeled regional claims severity trends and delivered interactive executive Tableau views comparing actual vs. expected reserve ratios."},
    ],
    "ML Engineer": [
        {"name": "Transformer Intent Classifier Service", "tech": ["Python", "PyTorch", "Hugging Face", "FastAPI", "Docker"], "desc": "Fine-tuned a compact transformer on domain-specific support queries, exported ONNX weights, and deployed a quantized FastAPI inference container with p95 < 40ms."},
        {"name": "Distributed Vision Training Pipeline", "tech": ["Python", "PyTorch", "MLflow", "Docker", "AWS"], "desc": "Built a reproducible object-detection training pipeline tracking dataset hashes, metrics, and checkpoints in MLflow with spot-GPU preemption recovery."},
        {"name": "Semantic Search & Reranker API", "tech": ["Python", "PyTorch", "Transformers", "FastAPI", "Redis"], "desc": "Engineered a bi-encoder retrieval and cross-encoder reranking microservice featuring Redis embedding caches, batch inference, and latency SLO dashboards."},
        {"name": "Automated MLOps Retraining Platform", "tech": ["Python", "Apache Airflow", "MLflow", "Docker", "Kubernetes"], "desc": "Orchestrated weekly ingestion, drift verification, challenger training, and gated model promotion jobs with automated Slack rollback alerts."},
        {"name": "Fraud Detection Real-Time Scorer", "tech": ["Python", "Scikit-learn", "FastAPI", "Redis", "Docker"], "desc": "Productionized an ensemble scorer combining online Redis feature lookups with sub-30ms REST scoring, shadow logging, and precision-recall monitoring."},
        {"name": "Speech Transcription Inference Stack", "tech": ["Python", "PyTorch", "TorchServe", "ONNX", "Kubernetes"], "desc": "Containerized batched audio inference workers with dynamic padding, autoscaling on queue depth, and automated throughput regression benchmarks."},
        {"name": "LLM Prompt Evaluation Harness", "tech": ["Python", "Weights & Biases", "FastAPI", "PostgreSQL", "MLOps"], "desc": "Implemented a regression evaluation runner scoring prompt variants across golden datasets, storing rubric breakdowns and token-cost curves."},
        {"name": "Recommendation Model Serving Pipeline", "tech": ["Python", "TensorFlow", "AWS SageMaker", "SQL", "Model Deployment"], "desc": "Deployed nightly-retrained two-tower ranking models onto autoscaled SageMaker endpoints with A/B traffic splits and fallback popularity lists."},
    ],
    "DevOps Engineer": [
        {"name": "Multi-Account AWS Terraform Blueprint", "tech": ["Terraform", "AWS", "GitHub Actions", "Vault", "Networking"], "desc": "Codified reusable VPC, EKS, RDS, and least-privilege IAM modules with remote state locking, drift-detection schedules, and PR plan comments."},
        {"name": "Production Kubernetes GitOps Platform", "tech": ["Kubernetes", "Docker", "ArgoCD", "Helm", "Prometheus"], "desc": "Migrated 18 services onto declarative Helm charts synced via ArgoCD with automated canary analysis, pod autoscaling, and resource quota policies."},
        {"name": "Unified Observability Stack", "tech": ["Prometheus", "Grafana", "ELK Stack", "Docker", "Linux"], "desc": "Deployed centralized metrics, log shipping, and SLO burn-rate alerting dashboards with PagerDuty routing and automated noisy-alert suppression."},
        {"name": "Zero-Downtime CI/CD Release Engine", "tech": ["GitLab CI", "Docker", "Kubernetes", "Ansible", "CI/CD"], "desc": "Built standardized build, SBOM scan, signing, and progressive rollout templates reducing average release lead time from 2 days to 25 minutes."},
        {"name": "Automated Cloud Cost Optimizer", "tech": ["Python", "AWS", "Terraform", "Docker", "Grafana"], "desc": "Created scheduled rightsizing audits detecting idle volumes, oversized nodes, and off-hours dev clusters, surfacing savings reports via Grafana."},
        {"name": "Secrets & Certificate Automation Lab", "tech": ["Vault", "Kubernetes", "Terraform", "Linux", "Bash"], "desc": "Implemented dynamic database credentials, short-lived SSH certificates, and automated TLS renewal hooks eliminating static secrets from repos."},
        {"name": "Disaster Recovery Chaos Harness", "tech": ["Bash", "Python", "AWS", "Docker", "Kubernetes"], "desc": "Authored repeatable failover scripts validating multi-AZ database promotion, backup integrity restores, and ingress DNS cutover timing."},
    ],
    "QA Engineer": [
        {"name": "Cross-Browser E2E Automation Framework", "tech": ["Selenium", "Java", "TestNG", "Jenkins", "CI/CD"], "desc": "Built a Page-Object-Model Selenium framework running 220+ parallel regression scenarios with retry logic, screenshot artifacts, and Jenkins HTML reporting."},
        {"name": "Modern API Contract Test Suite", "tech": ["Postman", "REST Assured", "Java", "SQL", "GitHub Actions"], "desc": "Automated CRUD, schema-validation, and negative authorization checks across 65 REST endpoints integrated into pull-request quality gates."},
        {"name": "Playwright Storefront Regression Kit", "tech": ["Playwright", "TypeScript", "CI/CD", "Docker", "API Testing"], "desc": "Created deterministic end-to-end checkout flows leveraging network fixtures, trace viewer artifacts, and parallelized Docker shard execution."},
        {"name": "Load & Spike Benchmarking Harness", "tech": ["JMeter", "k6", "JavaScript", "Docker", "Performance Testing"], "desc": "Modeled realistic ramp-up, soak, and peak traffic profiles measuring p95 response curves, error thresholds, and database lock contention."},
        {"name": "Pytest BDD Service Verification Suite", "tech": ["Python", "Pytest", "Cucumber", "BDD", "Selenium"], "desc": "Implemented behavior-driven acceptance scenarios covering billing calculations, role guards, and UI validation flows tied to Jira stories."},
        {"name": "Mobile App Automation Starter", "tech": ["Appium", "Python", "Pytest", "Jenkins", "Regression Testing"], "desc": "Automated core login, search, and push-notification verification paths on Android and iOS emulators with automated log capture."},
    ],
}

INTERNSHIP_PROJECTS_BONUS: dict[str, list[dict[str, Any]]] = {
    "Python Backend Developer": [
        {"name": "Campus Event Ticketing ML & API Prototype", "tech": ["Python", "FastAPI", "PostgreSQL", "Scikit-learn", "Machine Learning"], "desc": "Built a ticketing backend with QR check-in endpoints and a Scikit-learn attendance predictor trained on historical campus RSVP data."},
    ],
    "Data Scientist": [
        {"name": "Movie Review Sentiment ML Pipeline", "tech": ["Python", "Pandas", "Scikit-learn", "Machine Learning", "PyTorch"], "desc": "Built an end-to-end sentiment classification project comparing TF-IDF baselines against a fine-tuned PyTorch LSTM model with confusion-matrix diagnostics."},
    ],
    "ML Engineer": [
        {"name": "Handwritten Digit Recognition Web Demo", "tech": ["Python", "PyTorch", "Machine Learning", "FastAPI", "Docker"], "desc": "Trained a convolutional neural network in PyTorch achieving 98.7% validation accuracy and packaged it behind a containerized FastAPI inference endpoint."},
    ],
    "Full Stack Developer": [
        {"name": "Student Study Recommender ML App", "tech": ["Python", "Django", "React", "Scikit-learn", "Machine Learning"], "desc": "Created a full-stack study planner using a Python Machine Learning recommendation model to suggest practice topics based on quiz accuracy."},
    ],
}


# ---------------------------------------------------------------------------
# Data Structures
# ---------------------------------------------------------------------------

@dataclass
class WorkEntry:
    title: str
    company: str
    location: str
    start_year: int
    start_month: int
    end_year: int
    end_month: int
    is_current: bool
    duration_months: int
    employment_type: str  # "Full-time" or "Internship"
    bullets: list[str]
    technologies: list[str]

    @property
    def start_date_str(self) -> str:
        return f"{self.start_year:04d}-{self.start_month:02d}"

    @property
    def end_date_str(self) -> str:
        return f"{self.end_year:04d}-{self.end_month:02d}"

    @property
    def display_range(self) -> str:
        start = f"{MONTH_ABBR[self.start_month]} {self.start_year}"
        end = "Present" if self.is_current else f"{MONTH_ABBR[self.end_month]} {self.end_year}"
        return f"{start} - {end}"

    def to_dict(self) -> dict[str, Any]:
        return {
            "title": self.title,
            "company": self.company,
            "location": self.location,
            "start_date": self.start_date_str,
            "end_date": self.end_date_str,
            "is_current": self.is_current,
            "duration_months": self.duration_months,
            "employment_type": self.employment_type,
            "bullets": self.bullets,
            "technologies": self.technologies,
        }


@dataclass
class ProjectEntry:
    name: str
    description: str
    technologies: list[str]
    display_tech: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "description": self.description,
            "technologies": self.technologies,
        }


@dataclass
class CandidateProfile:
    candidate_id: str
    name: str
    email: str
    phone: str
    location: str
    portfolio_url: str
    job_role: str
    experience_band: str
    total_experience_years: int
    total_experience_months: int
    skills: list[str]
    skills_listed: list[str]
    project_only_skills: list[str]
    skill_aliases_used: dict[str, str]
    certifications: list[str]
    education: str
    education_details: dict[str, Any]
    summary: str | None
    projects: list[ProjectEntry]
    work_experience: list[WorkEntry]
    file_format: str
    layout_variant: str
    heading_style: str
    has_skill_table: bool
    headings_used: dict[str, str]
    source_file: str
    is_long_experience: bool = False
    persona_flags: list[str] = field(default_factory=list)

    def display_skill(self, canonical: str) -> str:
        return self.skill_aliases_used.get(canonical, canonical)

    def to_ground_truth(self) -> dict[str, Any]:
        return {
            "candidate_id": self.candidate_id,
            "name": self.name,
            "email": self.email,
            "phone": self.phone,
            "location": self.location,
            "job_role": self.job_role,
            "experience_band": self.experience_band,
            "total_experience_years": self.total_experience_years,
            "total_experience_months": self.total_experience_months,
            "skills": sorted(self.skills),
            "skills_listed": sorted(self.skills_listed),
            "project_only_skills": sorted(self.project_only_skills),
            "skill_aliases_used": dict(sorted(self.skill_aliases_used.items())),
            "certifications": list(self.certifications),
            "education": self.education,
            "education_details": self.education_details,
            "summary": self.summary,
            "has_summary": self.summary is not None,
            "has_projects": len(self.projects) > 0,
            "has_certifications": len(self.certifications) > 0,
            "projects": [p.to_dict() for p in self.projects],
            "work_experience": [w.to_dict() for w in self.work_experience],
            "file_format": self.file_format,
            "layout_variant": self.layout_variant,
            "heading_style": self.heading_style,
            "has_skill_table": self.has_skill_table,
            "headings_used": self.headings_used,
            "source_file": self.source_file,
            "persona_traits": sorted(self.persona_flags),
        }


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def ascii_clean(text: str) -> str:
    """Normalize text to clean ASCII for safe cross-format rendering."""
    text = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode("ascii")
    text = re.sub(r"\s+", " ", text).strip()
    return text


def month_index(year: int, month: int) -> int:
    return year * 12 + (month - 1)


def from_month_index(idx: int) -> tuple[int, int]:
    return idx // 12, (idx % 12) + 1


def slugify(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", ".", text.lower()).strip(".")


_ALL_CANONICAL_SKILLS_SORTED = sorted(
    set(SKILL_CATEGORIES.keys()) | set(SKILL_SYNONYMS.keys()),
    key=len,
    reverse=True,
)
_SKILL_TOKEN_RE = re.compile(
    r"(?<![A-Za-z0-9])("
    + "|".join(re.escape(s) for s in _ALL_CANONICAL_SKILLS_SORTED)
    + r")(?![A-Za-z0-9])"
)


def apply_skill_aliases(text: str, aliases: dict[str, str]) -> str:
    """Single-pass longest-match substitution so shorter skills (e.g. CSS) never alter multi-word skills (e.g. Tailwind CSS)."""
    if not aliases:
        return text
    return _SKILL_TOKEN_RE.sub(lambda m: aliases.get(m.group(1), m.group(1)), text)


def pick_unique_names(count: int, rng: random.Random) -> list[str]:
    fakers = [Faker("en_US"), Faker("en_IN"), Faker("en_GB")]
    for i, fk in enumerate(fakers):
        fk.seed_instance(SEED + i * 101)
    weights = [0.50, 0.30, 0.20]

    names: list[str] = []
    seen: set[str] = set()
    attempts = 0
    while len(names) < count and attempts < 5000:
        attempts += 1
        fk = rng.choices(fakers, weights=weights, k=1)[0]
        raw = f"{fk.first_name()} {fk.last_name()}"
        clean = ascii_clean(raw)
        if not clean or len(clean.split()) != 2:
            continue
        if clean.lower() in seen:
            continue
        if not all(part.isalpha() for part in clean.split()):
            continue
        seen.add(clean.lower())
        names.append(clean)
    if len(names) < count:
        raise RuntimeError(f"Could only generate {len(names)} unique names")
    return names


def generate_company_pool(rng: random.Random) -> list[str]:
    combos = [f"{p} {s}" for p in COMPANY_PREFIXES for s in COMPANY_SUFFIXES]
    rng.shuffle(combos)
    return combos


def clean_phone(idx: int, rng: random.Random) -> str:
    """Return a clean, uniquely identifiable fictional phone string."""
    n = idx - 1  # 0..99
    area = 200 + (n % 70)
    style = rng.choice(["dash", "intl", "paren", "space"])
    if style == "dash":
        return f"{area}-555-01{n:02d}"
    if style == "intl":
        return f"+1-{area}-555-01{n:02d}"
    if style == "paren":
        return f"({area}) 555-01{n:02d}"
    return f"+1 {area} 555 01{n:02d}"


def build_balanced_assignments(rng: random.Random) -> tuple[list[str], list[str], list[str]]:
    """Build exact-count, independently distributed role, experience, and format lists."""
    roles: list[str] = []
    for role, n in ROLE_DISTRIBUTION.items():
        roles.extend([role] * n)
    rng.shuffle(roles)

    exp_bands: list[str] = []
    for band, n in EXPERIENCE_DISTRIBUTION.items():
        exp_bands.extend([band] * n)
    rng.shuffle(exp_bands)

    # Shuffle file formats independently until no role is stuck in a single format
    # and every role with >= 5 candidates appears in at least 3 formats when possible.
    formats: list[str] = []
    for fmt, n in FILE_DISTRIBUTION.items():
        formats.extend([fmt] * n)

    for _ in range(500):
        rng.shuffle(formats)
        by_role: dict[str, set[str]] = {r: set() for r in ROLE_DISTRIBUTION}
        for r, f in zip(roles, formats):
            by_role[r].add(f)
        if all(len(s) >= 2 for s in by_role.values()) and sum(len(s) == 3 for s in by_role.values()) >= 7:
            break

    # Ensure freshers exist in Python/Data/ML/Full Stack so ML fresher query is realistic.
    fresher_roles = Counter(r for r, b in zip(roles, exp_bands) if b == "0 years")
    target_fresher_roles = ["Python Backend Developer", "Data Scientist", "ML Engineer", "Full Stack Developer"]
    ml_fresher_count = sum(fresher_roles[r] for r in target_fresher_roles)
    if ml_fresher_count < 4:
        need = 4 - ml_fresher_count
        fresher_indices = [i for i, b in enumerate(exp_bands) if b == "0 years" and roles[i] not in target_fresher_roles]
        swap_candidates = [i for i, (r, b) in enumerate(zip(roles, exp_bands)) if r in target_fresher_roles and b != "0 years"]
        for fi, si in zip(fresher_indices[:need], swap_candidates[:need]):
            exp_bands[fi], exp_bands[si] = exp_bands[si], exp_bands[fi]

    # Ensure senior (6+ yrs) Java or Full Stack exists for Spring Boot 5+ query.
    java_mid_plus = sum(
        1 for r, b in zip(roles, exp_bands)
        if r == "Java Backend Developer" and b in {"6-8 years", "9-12 years", "3-5 years"}
    )
    if java_mid_plus < 5:
        need = 5 - java_mid_plus
        java_low = [i for i, (r, b) in enumerate(zip(roles, exp_bands)) if r == "Java Backend Developer" and b in {"0 years", "1-2 years"}]
        other_high = [i for i, (r, b) in enumerate(zip(roles, exp_bands)) if r != "Java Backend Developer" and b in {"6-8 years", "9-12 years"}]
        for ji, oi in zip(java_low[:need], other_high[:need]):
            exp_bands[ji], exp_bands[oi] = exp_bands[oi], exp_bands[ji]

    return roles, exp_bands, formats


def choose_level_title(role: str, band: str, job_idx_from_oldest: int, total_jobs: int, is_intern: bool, rng: random.Random) -> str:
    titles = ROLE_SPECS[role]["titles_by_level"]
    if is_intern:
        return rng.choice(titles["intern"])
    if band == "1-2 years":
        return rng.choice(titles["junior"])
    if band == "3-5 years":
        if total_jobs > 1 and job_idx_from_oldest == 0:
            return rng.choice(titles["junior"])
        return rng.choice(titles["mid"])
    if band == "6-8 years":
        if job_idx_from_oldest == total_jobs - 1:
            return rng.choice(titles["senior"])
        if job_idx_from_oldest == 0:
            return rng.choice(titles["junior"] + titles["mid"])
        return rng.choice(titles["mid"])
    # 9-12 years
    if job_idx_from_oldest == total_jobs - 1:
        return rng.choice(titles["principal"] if rng.random() < 0.55 else titles["senior"])
    if job_idx_from_oldest == 0:
        return rng.choice(titles["junior"])
    if job_idx_from_oldest == total_jobs - 2:
        return rng.choice(titles["senior"])
    return rng.choice(titles["mid"])


def generate_bullets(
    role: str,
    tech_pool: list[str],
    display_fn,
    count: int,
    rng: random.Random,
    used_signatures: set[str],
    extra_detail: bool = False,
    allow_mentoring: bool = True,
) -> list[str]:
    templates = list(ROLE_BULLET_TEMPLATES[role])
    if not allow_mentoring:
        templates = [
            t for t in templates
            if "mentored" not in t.lower() and "mentoring" not in t.lower() and "guided" not in t.lower()
        ]
    rng.shuffle(templates)
    bullets: list[str] = []
    domains = list(DOMAINS)
    rng.shuffle(domains)

    t_list = [display_fn(t) for t in tech_pool] or [display_fn(ROLE_SPECS[role]["core_skills"][0])]
    verbs = list(ACTION_VERBS)
    rng.shuffle(verbs)

    for i in range(count):
        tpl = templates[i % len(templates)]
        dom = domains[i % len(domains)]
        t1 = t_list[i % len(t_list)]
        t2 = t_list[(i + 1) % len(t_list)]
        if t2 == t1 and len(t_list) > 1:
            t2 = t_list[(i + 2) % len(t_list)]
        verb = verbs[i % len(verbs)]

        # Regenerate minor numbers slightly if duplicate string ever happens
        for attempt in range(8):
            f1_old = rng.randint(68, 79)
            f1_new = rng.randint(f1_old + 5, 92)
            cov_old = rng.randint(42, 64)
            cov_new = rng.randint(78, 94)
            text = tpl.format(
                verb=verb,
                domain=dom,
                t1=t1,
                t2=t2,
                pct=rng.randint(14, 58),
                rps=rng.randint(12, 85) * 10,
                vol=rng.randint(25, 480),
                slow=rng.randint(4, 18),
                fast=rng.randint(1, 3) if "s down" in tpl or "LCP" in tpl or "s to" in tpl else rng.randint(18, 95),
                users=rng.randint(15, 320),
                mins=rng.randint(4, 18),
                cov_old=cov_old,
                cov_new=cov_new,
                teams=rng.randint(3, 9),
                mentees=rng.randint(2, 5),
                avail=rng.choice(["99.9", "99.95", "99.99"]),
                services=rng.randint(6, 28),
                comps=rng.randint(30, 85),
                regions=rng.randint(3, 8),
                envs=rng.randint(3, 7),
                f1_old=f1_old,
                f1_new=f1_new,
            )
            if extra_detail:
                suffix = rng.choice([
                    f" Coordinated phased rollout with stakeholders across {rng.randint(2, 5)} cross-functional squads, capturing baseline telemetry before and after cutover.",
                    f" Documented architecture decisions, failure modes, and runbook procedures to streamline handoff for on-call engineers supporting {dom}.",
                    f" Validated edge-case workloads using synthetic load replays in staging, preventing regressions prior to quarterly peak {dom} volume.",
                    f" Partnered with product analytics to quantify business impact over a 90-day post-launch window and prioritize follow-on reliability investments.",
                ])
                text = text + suffix
            sig = text.lower()
            if sig not in used_signatures:
                used_signatures.add(sig)
                bullets.append(text)
                break
            verb = rng.choice(ACTION_VERBS)
            dom = rng.choice(DOMAINS)
        else:
            text_unique = text + f" (Scope: {rng.choice(['Q1', 'Q2', 'Q3', 'Q4'])} {rng.randint(2021, 2026)} initiative)."
            used_signatures.add(text_unique.lower())
            bullets.append(text_unique)

    return bullets


def build_work_history(
    role: str,
    band: str,
    total_years: int,
    skills: list[str],
    display_fn,
    company_pool: list[str],
    company_cursor: list[int],
    rng: random.Random,
    used_bullet_sigs: set[str],
    is_long_exp: bool,
    no_fresher_internship: bool,
) -> tuple[list[WorkEntry], int]:
    """Build chronologically valid work history ending on or before Dec 2026."""
    ref_idx = month_index(REFERENCE_YEAR, REFERENCE_MONTH)
    entries: list[WorkEntry] = []

    def next_company() -> str:
        c = company_pool[company_cursor[0] % len(company_pool)]
        company_cursor[0] += 1
        return c

    if total_years == 0:
        if no_fresher_internship:
            return [], 0
        # 1 or 2 short internships clearly marked as Internship
        n_intern = 1 if rng.random() < 0.72 else 2
        end_idx = ref_idx - rng.randint(1, 5)
        for i in range(n_intern):
            dur = rng.randint(2, 5)
            start_idx = end_idx - dur + 1
            sy, sm = from_month_index(start_idx)
            ey, em = from_month_index(end_idx)
            chosen_tech = rng.sample(skills, k=min(len(skills), rng.randint(3, 5)))
            bullets = generate_bullets(
                role, chosen_tech, display_fn, rng.randint(2, 3), rng, used_bullet_sigs, allow_mentoring=False
            )
            entries.append(
                WorkEntry(
                    title=choose_level_title(role, band, 0, n_intern, True, rng),
                    company=next_company(),
                    location=rng.choice(CITIES),
                    start_year=sy,
                    start_month=sm,
                    end_year=ey,
                    end_month=em,
                    is_current=False,
                    duration_months=dur,
                    employment_type="Internship",
                    bullets=bullets,
                    technologies=chosen_tech,
                )
            )
            end_idx = start_idx - rng.randint(4, 10)
        entries.sort(key=lambda e: (e.start_year, e.start_month), reverse=True)
        return entries, 0

    # Experienced candidates: full-time roles summing precisely to total_years * 12 months
    total_months = total_years * 12
    if total_years == 1:
        n_jobs = 1
    elif total_years == 2:
        n_jobs = 1 if rng.random() < 0.65 else 2
    elif total_years <= 5:
        n_jobs = 2 if rng.random() < 0.7 else 3
    elif total_years <= 8:
        n_jobs = 3 if rng.random() < 0.7 else 2
    else:
        n_jobs = 3 if rng.random() < 0.5 else 4

    # Partition total_months into n_jobs chunks, each >= 8 months (or exact for 1 job)
    if n_jobs == 1:
        durations = [total_months]
    else:
        min_dur = 8 if total_months >= n_jobs * 8 else max(6, total_months // n_jobs)
        remaining = total_months - min_dur * n_jobs
        raw = [rng.random() + 0.3 for _ in range(n_jobs)]
        s = sum(raw)
        extras = [int(remaining * x / s) for x in raw]
        diff = remaining - sum(extras)
        extras[-1] += diff
        durations = [min_dur + e for e in extras]

    # Most candidates are currently employed (ending Dec 2026); ~12% recently left 1-3 months ago
    is_latest_current = rng.random() < 0.88
    end_idx = ref_idx if is_latest_current else ref_idx - rng.randint(1, 3)

    # Construct from most recent backward, then assign titles from oldest->newest
    raw_spans: list[tuple[int, int, int, bool]] = []
    for j in range(n_jobs):
        dur = durations[j]
        start_idx = end_idx - dur + 1
        current = j == 0 and is_latest_current
        raw_spans.append((start_idx, end_idx, dur, current))
        gap = 1 if rng.random() < 0.80 else rng.randint(2, 4)
        end_idx = start_idx - gap

    spans_chrono = list(reversed(raw_spans))
    built: list[WorkEntry] = []
    for idx_oldest, (start_idx, e_idx, dur, current) in enumerate(spans_chrono):
        sy, sm = from_month_index(start_idx)
        ey, em = from_month_index(e_idx)
        chosen_tech = rng.sample(skills, k=min(len(skills), rng.randint(3, 6)))
        if is_long_exp:
            b_count = rng.randint(5, 7)
        elif idx_oldest == n_jobs - 1:
            b_count = rng.randint(3, 4)
        else:
            b_count = rng.randint(2, 3)
        bullets = generate_bullets(
            role,
            chosen_tech,
            display_fn,
            b_count,
            rng,
            used_bullet_sigs,
            extra_detail=is_long_exp,
            allow_mentoring=(total_years >= 3),
        )
        built.append(
            WorkEntry(
                title=choose_level_title(role, band, idx_oldest, n_jobs, False, rng),
                company=next_company(),
                location=rng.choice(CITIES),
                start_year=sy,
                start_month=sm,
                end_year=ey,
                end_month=em,
                is_current=current,
                duration_months=dur,
                employment_type="Full-time",
                bullets=bullets,
                technologies=chosen_tech,
            )
        )

    built.reverse()  # Reverse-chronological for resume display
    actual_months = sum(e.duration_months for e in built if e.employment_type == "Full-time")
    return built, actual_months


def build_summary(profile: CandidateProfile, rng: random.Random) -> str:
    yrs = profile.total_experience_years
    top_skills = [profile.display_skill(s) for s in profile.skills_listed[:4]]
    skill_str = ", ".join(top_skills[:-1]) + f" and {top_skills[-1]}" if len(top_skills) > 1 else (top_skills[0] if top_skills else profile.job_role)

    if yrs == 0:
        openers = [
            f"Recent {profile.education} graduate eager to launch a career as a {profile.job_role}.",
            f"Detail-oriented aspiring {profile.job_role} with hands-on academic and project background in {skill_str}.",
            f"Motivated entry-level engineer focused on practical software delivery with {skill_str}.",
        ]
        mids = [
            f"Built end-to-end projects applying {skill_str} to real-world problems with an emphasis on clean code and testing.",
            "Passionate about writing maintainable systems, collaborating in agile teams, and learning production engineering workflows.",
            f"Combines strong computer science fundamentals with applied project work using {skill_str}.",
        ]
    elif "strong_low_exp" in profile.persona_flags:
        openers = [
            f"High-velocity {profile.job_role} with {yrs} year{'s' if yrs != 1 else ''} of production experience and deep fluency across {skill_str}.",
            f"Fast-learning {profile.job_role} ({yrs} yr{'s' if yrs != 1 else ''}) delivering cloud-ready features with {skill_str}.",
        ]
        mids = [
            "Known for picking up complex architectures quickly, owning features end to end, and raising automated testing standards.",
            "Combines broad hands-on tooling depth with pragmatic problem-solving across fast-moving engineering teams.",
        ]
    elif "high_exp_missing_modern" in profile.persona_flags:
        openers = [
            f"Seasoned {profile.job_role} with {yrs} years of experience maintaining high-availability enterprise platforms built with {skill_str}.",
            f"Veteran {profile.job_role} bringing {yrs} years of dependable delivery across mature production stacks centered on {skill_str}.",
        ]
        mids = [
            "Specializes in long-lived transactional systems, relational database tuning, incident stability, and mentoring engineering teams.",
            "Track record of keeping mission-critical applications reliable under strict compliance and uptime commitments.",
        ]
    else:
        level_adj = "Senior " if yrs >= 6 else ("Results-driven " if yrs >= 3 else "Hands-on ")
        openers = [
            f"{level_adj}{profile.job_role} with {yrs} year{'s' if yrs != 1 else ''} of experience building scalable solutions using {skill_str}.",
            f"{level_adj}{profile.job_role} bringing {yrs}+ years of delivery experience across {skill_str} in agile product environments.",
            f"Pragmatic {profile.job_role} ({yrs} year{'s' if yrs != 1 else ''}) experienced in designing, testing, and operating reliable systems with {skill_str}.",
        ]
        mids = [
            "Focused on measurable performance gains, clear technical communication, and maintainable architecture.",
            "Enjoys collaborating across product, design, and infrastructure teams to ship durable customer value.",
            "Strong track record balancing rapid feature iteration with observability, reliability, and code quality.",
        ]

    return f"{rng.choice(openers)} {rng.choice(mids)}"


def synthesize_projects(
    role: str,
    skills: list[str],
    project_only_skills: list[str],
    display_fn,
    count: int,
    rng: random.Random,
    is_ml_fresher: bool = False,
) -> list[ProjectEntry]:
    if count <= 0:
        return []
    candidates = list(PROJECT_BLUEPRINTS[role])
    rng.shuffle(candidates)
    picked: list[dict[str, Any]] = []

    if is_ml_fresher and role in INTERNSHIP_PROJECTS_BONUS:
        picked.append(dict(INTERNSHIP_PROJECTS_BONUS[role][0]))

    # Prefer blueprints overlapping the candidate's actual skills
    scored = sorted(
        candidates,
        key=lambda bp: (
            len(set(bp["tech"]) & set(skills)),
            rng.random(),
        ),
        reverse=True,
    )
    for bp in scored:
        if len(picked) >= count:
            break
        if any(p["name"] == bp["name"] for p in picked):
            continue
        picked.append(dict(bp))

    projects: list[ProjectEntry] = []
    domains = list(DOMAINS)
    rng.shuffle(domains)

    # Make sure every project-only skill appears explicitly inside at least one project!
    po_queue = list(project_only_skills)
    for idx, bp in enumerate(picked):
        proj_tech = [t for t in bp["tech"] if t in skills]
        # Guarantee enough tech tags and keep consistent with candidate's real skills
        for s in skills:
            if len(proj_tech) >= 4:
                break
            if s not in proj_tech and s not in project_only_skills:
                proj_tech.append(s)

        desc = bp["desc"]
        # Inject subtle uniqueness variation tied to a domain & metric
        dom = domains[idx % len(domains)]
        outcome = rng.choice([
            f"Adopted for internal {dom} prototyping, reducing manual triage steps by {rng.randint(20, 55)}%.",
            f"Stress-tested with synthetic {dom} workloads averaging {rng.randint(150, 900)} requests per minute.",
            f"Packaged with reproducible setup instructions and automated unit checks covering {rng.randint(75, 92)}% of core logic.",
            f"Improved workflow turnaround time by {rng.randint(18, 48)}% during pilot evaluations for {dom}.",
        ])
        desc = f"{desc} {outcome}"

        # Assign any project-only skills explicitly into project description & tech list
        extra_po_here: list[str] = []
        if po_queue and idx == 0:
            extra_po_here.append(po_queue.pop(0))
        if po_queue and (idx == 1 or len(picked) == 1):
            extra_po_here.extend(po_queue)
            po_queue.clear()

        po_sentence_templates = [
            "Leveraged {surf} inside the core processing layer to keep local and staging runs consistent.",
            "Integrated {surf} to handle configuration, build reliability, and repeatable team workflows.",
            "Adopted {surf} for the service integration layer, cutting setup friction across contributor environments.",
            "Built supporting tooling with {surf} to validate edge cases and accelerate iterative testing.",
            "Used {surf} during the final refactoring milestone to improve maintainability and runtime efficiency.",
            "Extended the architecture with {surf}, replacing brittle manual steps with scripted checks.",
            "Applied {surf} to optimize request handling and simplify ongoing deployment updates.",
            "Incorporated {surf} into the production delivery path after benchmarking against simpler alternatives.",
        ]
        for po_skill in extra_po_here:
            if po_skill not in proj_tech:
                proj_tech.append(po_skill)
            surf = display_fn(po_skill)
            if not re.search(rf"(?<![A-Za-z0-9]){re.escape(surf)}(?![A-Za-z0-9])", desc):
                desc += " " + rng.choice(po_sentence_templates).format(surf=surf)

        # Replace canonical terms inside description using longest-match single pass
        desc = apply_skill_aliases(desc, {k: display_fn(k) for k in (set(proj_tech) | set(skills)) if display_fn(k) != k})

        display_tech = [display_fn(t) for t in proj_tech]
        # Avoid listing project-only skills strictly as a bracketed header? Actually showing them in the description sentence is super natural for "mentioned only through project descriptions"
        desc_tech_subset = [t for t in proj_tech if t not in project_only_skills]
        projects.append(
            ProjectEntry(
                name=bp["name"],
                description=desc,
                technologies=sorted(set(proj_tech)),
                display_tech=[display_fn(t) for t in desc_tech_subset],
            )
        )

    return projects


def ensure_query_coverage(profiles: list[CandidateProfile], rng: random.Random) -> None:
    """Subtly adjust a minimal number of profiles (before rendering) so every test query has solid matches."""

    def add_skill(p: CandidateProfile, sk: str) -> None:
        if sk not in p.skills:
            p.skills.append(sk)
            if sk not in p.skills_listed and sk not in p.project_only_skills:
                p.skills_listed.append(sk)

    # Q01: Python developers with Django and 3+ yrs (Python Backend or Full Stack)
    q01 = [p for p in profiles if p.job_role in {"Python Backend Developer", "Full Stack Developer"} and "Python" in p.skills and "Django" in p.skills and p.total_experience_years >= 3]
    for p in [x for x in profiles if x.job_role == "Python Backend Developer" and x.total_experience_years >= 3 and "Django" not in x.skills and "high_exp_missing_modern" not in x.persona_flags]:
        if len(q01) >= 5:
            break
        add_skill(p, "Python")
        add_skill(p, "Django")
        q01.append(p)

    # Q02: React + TypeScript
    q02 = [p for p in profiles if "React" in p.skills and "TypeScript" in p.skills]
    for p in [x for x in profiles if x.job_role in {"Frontend Developer", "Full Stack Developer"} and "high_exp_missing_modern" not in x.persona_flags and x not in q02]:
        if len(q02) >= 6:
            break
        add_skill(p, "React")
        add_skill(p, "TypeScript")
        q02.append(p)

    # Q03: Freshers with Python + ML projects
    def has_ml_proj(p: CandidateProfile) -> bool:
        return any(
            bool(set(proj.technologies) & ML_PROJECT_KEYWORDS)
            for proj in p.projects
        )

    q03 = [p for p in profiles if p.total_experience_years == 0 and "Python" in p.skills and has_ml_proj(p)]
    fresher_candidates = [
        x for x in profiles
        if x.total_experience_years == 0 and x.job_role in {"Data Scientist", "ML Engineer", "Python Backend Developer", "Full Stack Developer"} and x not in q03
    ]
    for p in fresher_candidates:
        if len(q03) >= 3:
            break
        add_skill(p, "Python")
        # Remove duplicate-risk generic wording in Q03 fallback if project is added
        if p.job_role in INTERNSHIP_PROJECTS_BONUS:
            bp = INTERNSHIP_PROJECTS_BONUS[p.job_role][0]
            if not any(pr.name == bp["name"] for pr in p.projects):
                add_skill(p, "Machine Learning")
                proj_tech = sorted(set(bp["tech"]))
                for t in proj_tech:
                    if t not in p.skills:
                        add_skill(p, t)
                desc = apply_skill_aliases(
                    bp["desc"],
                    {k: p.display_skill(k) for k in (set(proj_tech) | set(p.skills)) if p.display_skill(k) != k},
                )
                p.projects.insert(0, ProjectEntry(name=bp["name"], description=desc, technologies=proj_tech, display_tech=[p.display_skill(t) for t in proj_tech]))
                q03.append(p)

    # Q04: DevOps with Docker + Kubernetes
    q04 = [p for p in profiles if p.job_role == "DevOps Engineer" and "Docker" in p.skills and "Kubernetes" in p.skills]
    for p in [x for x in profiles if x.job_role == "DevOps Engineer" and "high_exp_missing_modern" not in x.persona_flags and x not in q04]:
        if len(q04) >= 4:
            break
        add_skill(p, "Docker")
        add_skill(p, "Kubernetes")
        q04.append(p)

    # Q05: Java/Full Stack with Spring Boot + 5+ yrs
    q05 = [p for p in profiles if p.job_role in {"Java Backend Developer", "Full Stack Developer"} and "Java" in p.skills and "Spring Boot" in p.skills and p.total_experience_years >= 5]
    for p in [x for x in profiles if x.job_role == "Java Backend Developer" and x.total_experience_years >= 5 and "high_exp_missing_modern" not in x.persona_flags and x not in q05]:
        if len(q05) >= 3:
            break
        add_skill(p, "Java")
        add_skill(p, "Spring Boot")
        q05.append(p)

    # Q06: Backend devs with Redis + PostgreSQL
    q06 = [p for p in profiles if p.job_role in {"Python Backend Developer", "Java Backend Developer"} and "Redis" in p.skills and "PostgreSQL" in p.skills]
    for p in [x for x in profiles if x.job_role in {"Python Backend Developer", "Java Backend Developer"} and "high_exp_missing_modern" not in x.persona_flags and x not in q06]:
        if len(q06) >= 5:
            break
        add_skill(p, "Redis")
        add_skill(p, "PostgreSQL")
        q06.append(p)

    # Q07: Data scientists with SQL + Pandas
    q07 = [p for p in profiles if p.job_role == "Data Scientist" and "SQL" in p.skills and "Pandas" in p.skills]
    for p in [x for x in profiles if x.job_role == "Data Scientist" and "high_exp_missing_modern" not in x.persona_flags and x not in q07]:
        if len(q07) >= 5:
            break
        add_skill(p, "SQL")
        add_skill(p, "Pandas")
        q07.append(p)

    # Q08: Full stack with React + Django
    q08 = [p for p in profiles if p.job_role == "Full Stack Developer" and "React" in p.skills and "Django" in p.skills]
    for p in [x for x in profiles if x.job_role == "Full Stack Developer" and "high_exp_missing_modern" not in x.persona_flags and x not in q08]:
        if len(q08) >= 4:
            break
        add_skill(p, "React")
        add_skill(p, "Django")
        q08.append(p)

    # Q09: QA with Selenium
    q09 = [p for p in profiles if p.job_role == "QA Engineer" and "Selenium" in p.skills]
    for p in [x for x in profiles if x.job_role == "QA Engineer" and x not in q09]:
        if len(q09) >= 3:
            break
        add_skill(p, "Selenium")
        q09.append(p)

    # Q10: ML engineers with PyTorch + deployment skill
    q10 = [p for p in profiles if p.job_role == "ML Engineer" and "PyTorch" in p.skills and (set(p.skills) & DEPLOYMENT_SKILLS)]
    for p in [x for x in profiles if x.job_role == "ML Engineer" and "high_exp_missing_modern" not in x.persona_flags and x not in q10]:
        if len(q10) >= 4:
            break
        add_skill(p, "PyTorch")
        if not (set(p.skills) & DEPLOYMENT_SKILLS):
            add_skill(p, rng.choice(["Docker", "FastAPI"]))
        q10.append(p)

    # Q11: Senior (6+ yrs) with AWS + Docker
    q11 = [p for p in profiles if p.total_experience_years >= 6 and "AWS" in p.skills and "Docker" in p.skills]
    for p in [x for x in profiles if x.total_experience_years >= 6 and "high_exp_missing_modern" not in x.persona_flags and x not in q11]:
        if len(q11) >= 6:
            break
        add_skill(p, "AWS")
        add_skill(p, "Docker")
        q11.append(p)

    # Q12: Frontend with JavaScript + Tailwind CSS
    q12 = [p for p in profiles if p.job_role == "Frontend Developer" and "JavaScript" in p.skills and "Tailwind CSS" in p.skills]
    for p in [x for x in profiles if x.job_role == "Frontend Developer" and "high_exp_missing_modern" not in x.persona_flags and x not in q12]:
        if len(q12) >= 4:
            break
        add_skill(p, "JavaScript")
        add_skill(p, "Tailwind CSS")
        q12.append(p)


def generate_profiles(rng: random.Random) -> list[CandidateProfile]:
    roles, exp_bands, formats = build_balanced_assignments(rng)
    names = pick_unique_names(100, rng)
    company_pool = generate_company_pool(rng)
    company_cursor = [0]
    used_bullet_sigs: set[str] = set()
    used_emails: set[str] = set()

    # Plan intentional persona subsets deterministically
    low_exp_indices = [i for i, b in enumerate(exp_bands) if b in {"0 years", "1-2 years"}]
    rng.shuffle(low_exp_indices)
    strong_low_exp_set = set(low_exp_indices[:8])

    high_exp_indices = [i for i, b in enumerate(exp_bands) if b in {"6-8 years", "9-12 years"}]
    rng.shuffle(high_exp_indices)
    high_exp_legacy_set = set(high_exp_indices[:8])

    # Long experience candidates (for RAG chunking tests)
    exp_3plus_indices = [i for i, b in enumerate(exp_bands) if b in {"3-5 years", "6-8 years", "9-12 years"}]
    rng.shuffle(exp_3plus_indices)
    long_exp_set = set(exp_3plus_indices[:12])

    # Transferable skills (~16 candidates across roles)
    all_idx = list(range(100))
    rng.shuffle(all_idx)
    transferable_set = set(all_idx[:16])

    # Project-only skills (~28 candidates who have projects)
    proj_only_set = set(all_idx[16:48])

    # Missing optional sections
    no_summary_set = set(all_idx[48:64])  # 16 candidates
    exp_non_fresher = [i for i, b in enumerate(exp_bands) if b != "0 years" and i not in proj_only_set and i not in long_exp_set]
    rng.shuffle(exp_non_fresher)
    no_projects_set = set(exp_non_fresher[:12])  # 12 experienced candidates

    fresher_indices = [i for i, b in enumerate(exp_bands) if b == "0 years"]
    rng.shuffle(fresher_indices)
    no_internship_set = set(fresher_indices[:6])  # 6 freshers with projects only

    # DOCX heading styles vs bold headings (exact mix across 30 DOCX)
    docx_indices = [i for i, f in enumerate(formats) if f == "docx"]
    rng.shuffle(docx_indices)
    docx_heading_style_set = set(docx_indices[:16])

    # Skill tables across PDF & DOCX (~35% of PDF/DOCX)
    rich_indices = [i for i, f in enumerate(formats) if f in {"pdf", "docx"}]
    rng.shuffle(rich_indices)
    skill_table_set = set(rich_indices[:32])

    profiles: list[CandidateProfile] = []
    for i in range(100):
        cid = f"C{i + 1:03d}"
        role = roles[i]
        band = exp_bands[i]
        fmt = formats[i]
        spec = ROLE_SPECS[role]
        name = names[i]

        base_email = slugify(name)
        email = f"{base_email}@example.com"
        suffix = 2
        while email in used_emails:
            email = f"{base_email}{suffix}@example.com"
            suffix += 1
        used_emails.add(email)

        phone = clean_phone(i + 1, rng)
        location = rng.choice(CITIES)
        portfolio_url = f"https://{slugify(name).replace('.', '-')}.example.com"

        lo, hi = EXPERIENCE_RANGES[band]
        total_years = rng.randint(lo, hi)

        persona_flags: list[str] = []
        if i in strong_low_exp_set:
            persona_flags.append("strong_low_exp")
        if i in high_exp_legacy_set:
            persona_flags.append("high_exp_missing_modern")
        if i in long_exp_set:
            persona_flags.append("long_experience")
        if i in transferable_set:
            persona_flags.append("transferable_skills")

        # Assemble realistic skill set (never all possible skills!)
        if "high_exp_missing_modern" in persona_flags:
            legacy_pool = list(spec["legacy_skills"])
            k = min(len(legacy_pool), rng.randint(6, 9))
            skills = list(spec["core_skills"][:3])
            for s in rng.sample(legacy_pool, k=k):
                if s not in skills:
                    skills.append(s)
            skills = [s for s in skills if s not in spec["legacy_exclude"]]
        elif "strong_low_exp" in persona_flags:
            skills = list(spec["core_skills"])
            extras = rng.sample(spec["modern_skills"], k=min(len(spec["modern_skills"]), rng.randint(6, 8)))
            for s in extras:
                if s not in skills:
                    skills.append(s)
        else:
            skills = list(spec["core_skills"])
            k_mod = rng.randint(4, 7) if total_years >= 3 else rng.randint(3, 5)
            for s in rng.sample(spec["modern_skills"], k=min(len(spec["modern_skills"]), k_mod)):
                if s not in skills:
                    skills.append(s)

        if "transferable_skills" in persona_flags and "high_exp_missing_modern" not in persona_flags:
            t_picks = rng.sample(spec["transferable_pool"], k=min(2, len(spec["transferable_pool"])))
            for ts in t_picks:
                if ts not in skills:
                    skills.append(ts)

        # Deduplicate preserving readable order
        seen_s: set[str] = set()
        skills = [s for s in skills if not (s in seen_s or seen_s.add(s))]

        # Skill synonym substitutions (~55% of candidates use 1-3 realistic aliases)
        skill_aliases_used: dict[str, str] = {}
        if rng.random() < 0.65:
            eligible_alias_skills = [s for s in skills if s in SKILL_SYNONYMS]
            if eligible_alias_skills:
                for sk in rng.sample(eligible_alias_skills, k=min(len(eligible_alias_skills), rng.randint(1, 3))):
                    chosen = rng.choice(SKILL_SYNONYMS[sk])
                    if chosen != sk:
                        skill_aliases_used[sk] = chosen

        def display_fn(canonical: str, _aliases=skill_aliases_used) -> str:
            return _aliases.get(canonical, canonical)

        # Decide projects count & project-only skills
        if i in no_projects_set and total_years > 0:
            n_projects = 0
            project_only_skills: list[str] = []
        else:
            if total_years == 0:
                n_projects = rng.randint(3, 4) if i in no_internship_set else rng.randint(2, 3)
            else:
                n_projects = rng.randint(2, 3)

            project_only_skills = []
            if i in proj_only_set and len(skills) >= 6:
                non_core = [s for s in skills if s not in spec["core_skills"]]
                if non_core:
                    po_count = 1 if rng.random() < 0.6 else min(2, len(non_core))
                    project_only_skills = rng.sample(non_core, k=po_count)
                    persona_flags.append("project_only_skills")

        skills_listed = [s for s in skills if s not in project_only_skills]
        rng.shuffle(skills_listed)

        # Education consistent with experience
        degree = rng.choice(spec["degrees"])
        university = rng.choice(UNIVERSITIES)
        grad_year = REFERENCE_YEAR if total_years == 0 and rng.random() < 0.65 else REFERENCE_YEAR - total_years - (1 if total_years > 0 and rng.random() < 0.35 else 0)
        if total_years == 0:
            grad_year = rng.choice([2025, 2026])
        gpa = f"{rng.uniform(3.2, 3.95):.2f}/4.0" if rng.random() < 0.55 else None
        education_details = {
            "degree": degree,
            "university": university,
            "graduation_year": grad_year,
            "gpa": gpa,
        }

        # Certifications (appropriate by role and experience; many omit intentionally)
        certs: list[str] = []
        cert_prob = 0.25 if total_years == 0 else (0.50 if total_years <= 5 else 0.65)
        if rng.random() < cert_prob:
            n_cert = 1 if total_years <= 2 else rng.choice([1, 1, 2])
            certs = rng.sample(spec["certifications"], k=min(n_cert, len(spec["certifications"])))

        # Projects
        is_ml_fresher = (
            total_years == 0
            and role in INTERNSHIP_PROJECTS_BONUS
            and ("Python" in skills)
            and rng.random() < 0.85
        )
        projects = synthesize_projects(
            role=role,
            skills=skills,
            project_only_skills=project_only_skills,
            display_fn=display_fn,
            count=n_projects,
            rng=rng,
            is_ml_fresher=is_ml_fresher,
        )
        if is_ml_fresher:
            for pr in projects:
                if pr.name == INTERNSHIP_PROJECTS_BONUS[role][0]["name"]:
                    for t in pr.technologies:
                        if t not in skills:
                            skills.append(t)
                            skills_listed.append(t)

        # Work experience
        work_entries, actual_months = build_work_history(
            role=role,
            band=band,
            total_years=total_years,
            skills=skills_listed if len(skills_listed) >= 3 else skills,
            display_fn=display_fn,
            company_pool=company_pool,
            company_cursor=company_cursor,
            rng=rng,
            used_bullet_sigs=used_bullet_sigs,
            is_long_exp=(i in long_exp_set),
            no_fresher_internship=(i in no_internship_set),
        )

        # Layout & Heading choices
        if fmt == "txt":
            layout = rng.choice(TXT_LAYOUT_VARIANTS)
            heading_style = f"txt_{layout}"
            has_table = False
        elif fmt == "docx":
            layout = rng.choice(LAYOUT_VARIANTS)
            if i in docx_heading_style_set:
                heading_style = "docx_heading_style"
            else:
                heading_style = "bold_paragraph"
            has_table = i in skill_table_set or layout in {"compact_skills_first", "executive_banner"}
        else:
            layout = rng.choice(LAYOUT_VARIANTS)
            heading_style = "pdf_bold_headings" if layout == "minimalist_bold_headings" else "pdf_styled_headings"
            has_table = i in skill_table_set or layout in {"compact_skills_first", "executive_banner"}

        headings_used = {
            sec: rng.choice(variants) for sec, variants in HEADING_VARIANTS.items()
        }
        # Freshers with internships only: label section naturally as internships or experience
        if total_years == 0 and work_entries:
            headings_used["experience"] = rng.choice(HEADING_VARIANTS["internships"])

        profile = CandidateProfile(
            candidate_id=cid,
            name=name,
            email=email,
            phone=phone,
            location=location,
            portfolio_url=portfolio_url,
            job_role=role,
            experience_band=band,
            total_experience_years=total_years,
            total_experience_months=actual_months,
            skills=skills,
            skills_listed=skills_listed,
            project_only_skills=project_only_skills,
            skill_aliases_used=skill_aliases_used,
            certifications=certs,
            education=degree,
            education_details=education_details,
            summary=None,
            projects=projects,
            work_experience=work_entries,
            file_format=fmt,
            layout_variant=layout,
            heading_style=heading_style,
            has_skill_table=has_table,
            headings_used=headings_used,
            source_file=f"{cid}.{fmt}",
            is_long_experience=(i in long_exp_set),
            persona_flags=persona_flags,
        )

        if i not in no_summary_set:
            profile.summary = build_summary(profile, rng)

        profiles.append(profile)

    ensure_query_coverage(profiles, rng)

    # Refresh summaries for any profile whose skill list was adjusted
    for p in profiles:
        p.skills = sorted(set(p.skills))
        p.skills_listed = [s for s in p.skills_listed if s not in p.project_only_skills]
        seen_l: set[str] = set()
        p.skills_listed = [s for s in p.skills_listed if not (s in seen_l or seen_l.add(s))]

    return profiles


# ---------------------------------------------------------------------------
# Categorized Skill Grouping Helper
# ---------------------------------------------------------------------------

def group_skills_by_category(profile: CandidateProfile) -> list[tuple[str, list[str]]]:
    grouped: dict[str, list[str]] = {}
    for sk in profile.skills_listed:
        cat = SKILL_CATEGORIES.get(sk, "Other Tools")
        grouped.setdefault(cat, []).append(profile.display_skill(sk))
    order = [
        "Languages",
        "Frameworks & Libraries",
        "Data & ML",
        "Databases & Messaging",
        "Cloud & DevOps",
        "Testing & Tooling",
        "Other Tools",
    ]
    return [(cat, sorted(grouped[cat])) for cat in order if cat in grouped]


def ordered_sections(profile: CandidateProfile) -> list[str]:
    """Return section order matching the layout variant and present sections."""
    layout = profile.layout_variant
    if layout == "compact_skills_first":
        order = ["summary", "skills", "experience", "projects", "education", "certifications"]
    elif layout == "academic_technical":
        order = ["summary", "education", "projects", "skills", "experience", "certifications"]
    elif layout == "executive_banner":
        order = ["summary", "experience", "skills", "projects", "certifications", "education"]
    elif layout == "minimalist_bold_headings":
        order = ["summary", "experience", "projects", "skills", "education", "certifications"]
    else:
        order = ["summary", "experience", "skills", "projects", "education", "certifications"]

    present: list[str] = []
    for sec in order:
        if sec == "summary" and not profile.summary:
            continue
        if sec == "skills" and not profile.skills_listed:
            continue
        if sec == "experience" and not profile.work_experience:
            continue
        if sec == "projects" and not profile.projects:
            continue
        if sec == "certifications" and not profile.certifications:
            continue
        present.append(sec)
    return present


# ---------------------------------------------------------------------------
# TXT Renderer (5 distinct plain-text layouts, UTF-8)
# ---------------------------------------------------------------------------

def render_txt(profile: CandidateProfile, out_path: Path) -> None:
    lines: list[str] = []
    layout = profile.layout_variant
    sections = ordered_sections(profile)

    if layout == "boxed_header":
        border = "=" * 72
        lines.append(border)
        lines.append(f"  {profile.name.upper()}")
        lines.append(f"  {profile.location} | {profile.phone} | {profile.email}")
        lines.append(f"  {profile.portfolio_url}")
        lines.append(border)
        lines.append("")
    elif layout == "markdown_sections":
        lines.append(f"# {profile.name}")
        lines.append(f"{profile.location} | {profile.email} | {profile.phone} | {profile.portfolio_url}")
        lines.append("")
    elif layout == "uppercase_minimalist":
        lines.append(profile.name.upper())
        lines.append(f"{profile.email}  //  {profile.phone}  //  {profile.location}")
        lines.append(profile.portfolio_url)
        lines.append("")
    elif layout == "compact_technical":
        lines.append(f"{profile.name} -- {profile.email} -- {profile.phone}")
        lines.append(f"Location: {profile.location} | Portfolio: {profile.portfolio_url}")
        lines.append("-" * 72)
        lines.append("")
    else:  # classic_ruled
        lines.append(profile.name.center(72))
        lines.append(f"{profile.location} | {profile.phone} | {profile.email}".center(72))
        lines.append(profile.portfolio_url.center(72))
        lines.append("_" * 72)
        lines.append("")

    def add_heading(title: str) -> None:
        if layout == "markdown_sections":
            lines.append(f"## {title}")
        elif layout == "boxed_header":
            lines.append(f"[ {title.upper()} ]")
            lines.append("-" * 40)
        elif layout == "uppercase_minimalist":
            lines.append(title.upper())
        elif layout == "compact_technical":
            lines.append(f":: {title}")
            lines.append("-" * len(f":: {title}"))
        else:
            lines.append(title.upper())
            lines.append("=" * len(title))

    for sec in sections:
        add_heading(profile.headings_used[sec])
        if sec == "summary" and profile.summary:
            lines.append(profile.summary)
        elif sec == "skills":
            if layout in {"compact_technical", "boxed_header"}:
                for cat, items in group_skills_by_category(profile):
                    lines.append(f"  {cat}: {', '.join(items)}")
            else:
                display_all = [profile.display_skill(s) for s in profile.skills_listed]
                sep = " | " if layout == "uppercase_minimalist" else ", "
                lines.append(sep.join(display_all))
        elif sec == "experience":
            for we in profile.work_experience:
                tag = " (Internship)" if (we.employment_type == "Internship" and "intern" not in we.title.lower()) else ""
                lines.append(f"{we.title}{tag} — {we.company} ({we.location})")
                lines.append(f"  {we.display_range}")
                for b in we.bullets:
                    lines.append(f"  - {b}")
                lines.append("")
        elif sec == "projects":
            for pr in profile.projects:
                tech_str = f" [{', '.join(pr.display_tech)}]" if pr.display_tech else ""
                lines.append(f"* {pr.name}{tech_str}")
                lines.append(f"  {pr.description}")
                lines.append("")
        elif sec == "education":
            ed = profile.education_details
            gpa_txt = f" | GPA: {ed['gpa']}" if ed["gpa"] else ""
            lines.append(f"{ed['degree']} — {ed['university']} ({ed['graduation_year']}){gpa_txt}")
        elif sec == "certifications":
            for cert in profile.certifications:
                lines.append(f"  - {cert}")
        lines.append("")

    content = "\n".join(lines).rstrip() + "\n"
    out_path.write_text(content, encoding="utf-8")


# ---------------------------------------------------------------------------
# DOCX Helpers & Renderer (6 layouts, real Heading styles vs bold headings)
# ---------------------------------------------------------------------------

PALETTES: list[dict[str, str]] = [
    {"primary": "1B365D", "accent": "2C6E91", "tint": "EEF4F8", "muted": "4B5563"},  # Deep Navy / Steel
    {"primary": "1F4E46", "accent": "2E7D6F", "tint": "EDF6F4", "muted": "4A5568"},  # Forest Slate / Teal
    {"primary": "2D3748", "accent": "B45309", "tint": "F7F5F2", "muted": "52525B"},  # Charcoal / Amber
    {"primary": "312E81", "accent": "4F46E5", "tint": "EEF2FF", "muted": "475569"},  # Indigo / Slate
    {"primary": "3F3F46", "accent": "0F766E", "tint": "F4F4F5", "muted": "52525B"},  # Graphite / Cyan-Teal
]


def docx_set_cell_shading(cell, hex_color: str) -> None:
    shading = parse_xml(f'<w:shd {nsdecls("w")} w:fill="{hex_color}"/>')
    cell._tc.get_or_add_tcPr().append(shading)


def docx_set_cell_margins(cell, top=80, bottom=80, left=120, right=120) -> None:
    tcPr = cell._tc.get_or_add_tcPr()
    tcMar = OxmlElement("w:tcMar")
    for m, val in [("top", top), ("bottom", bottom), ("left", left), ("right", right)]:
        node = OxmlElement(f"w:{m}")
        node.set(qn("w:w"), str(val))
        node.set(qn("w:type"), "dxa")
        tcMar.append(node)
    tcPr.append(tcMar)


def docx_remove_table_borders(table) -> None:
    tblPr = table._tbl.tblPr
    borders = parse_xml(
        f'<w:tblBorders {nsdecls("w")}>'
        '<w:top w:val="none" w:sz="0" w:space="0" w:color="auto"/>'
        '<w:left w:val="none" w:sz="0" w:space="0" w:color="auto"/>'
        '<w:bottom w:val="none" w:sz="0" w:space="0" w:color="auto"/>'
        '<w:right w:val="none" w:sz="0" w:space="0" w:color="auto"/>'
        '<w:insideH w:val="none" w:sz="0" w:space="0" w:color="auto"/>'
        '<w:insideV w:val="none" w:sz="0" w:space="0" w:color="auto"/>'
        "</w:tblBorders>"
    )
    tblPr.append(borders)


def docx_add_bottom_border(paragraph, hex_color: str, sz: str = "6") -> None:
    pPr = paragraph._p.get_or_add_pPr()
    pBdr = parse_xml(
        f'<w:pBdr {nsdecls("w")}>'
        f'<w:bottom w:val="single" w:sz="{sz}" w:space="3" w:color="{hex_color}"/>'
        "</w:pBdr>"
    )
    pPr.append(pBdr)


def docx_add_left_border(paragraph, hex_color: str, sz: str = "18") -> None:
    pPr = paragraph._p.get_or_add_pPr()
    pBdr = parse_xml(
        f'<w:pBdr {nsdecls("w")}>'
        f'<w:left w:val="single" w:sz="{sz}" w:space="6" w:color="{hex_color}"/>'
        "</w:pBdr>"
    )
    pPr.append(pBdr)


def hex_to_rgb(hex_str: str) -> RGBColor:
    return RGBColor(int(hex_str[0:2], 16), int(hex_str[2:4], 16), int(hex_str[4:6], 16))


def render_docx(profile: CandidateProfile, out_path: Path, rng: random.Random) -> None:
    doc = Document()
    pal = PALETTES[int(profile.candidate_id[1:]) % len(PALETTES)]
    use_heading_style = profile.heading_style == "docx_heading_style"
    font_name = "Georgia" if profile.layout_variant == "academic_technical" else ("Arial" if profile.layout_variant == "minimalist_bold_headings" else "Calibri")

    # Clean document metadata (NO candidate_id or ground truth!)
    doc.core_properties.title = f"{profile.name} - Resume"
    doc.core_properties.author = profile.name
    doc.core_properties.subject = "Resume"
    doc.core_properties.comments = ""

    # Configure base margins (tight enough for clean 1-2 page fit)
    for section in doc.sections:
        section.top_margin = Inches(0.5)
        section.bottom_margin = Inches(0.5)
        section.left_margin = Inches(0.55)
        section.right_margin = Inches(0.55)

    normal_style = doc.styles["Normal"]
    normal_style.font.name = font_name
    normal_style.font.size = Pt(9.5)
    normal_style.font.color.rgb = hex_to_rgb("1F2937")
    normal_style.paragraph_format.space_after = Pt(2)
    normal_style.paragraph_format.space_before = Pt(0)

    def add_section_heading(container, text: str, left_bar: bool = False) -> None:
        if use_heading_style and container is doc:
            p = doc.add_heading("", level=1)
            run = p.add_run(text.upper() if profile.layout_variant != "minimalist_bold_headings" else text)
            run.font.name = font_name
            run.font.size = Pt(10.5)
            run.font.bold = True
            run.font.color.rgb = hex_to_rgb(pal["primary"])
            p.paragraph_format.space_before = Pt(8)
            p.paragraph_format.space_after = Pt(3)
            p.paragraph_format.keep_with_next = True
        else:
            p = container.add_paragraph()
            run = p.add_run(text.upper() if profile.layout_variant != "minimalist_bold_headings" else text)
            run.font.name = font_name
            run.font.size = Pt(10.5)
            run.font.bold = True
            run.font.color.rgb = hex_to_rgb(pal["primary"])
            p.paragraph_format.space_before = Pt(8)
            p.paragraph_format.space_after = Pt(3)
            p.paragraph_format.keep_with_next = True
        if left_bar:
            docx_add_left_border(p, pal["accent"])
        else:
            docx_add_bottom_border(p, pal["accent"], sz="6")

    def add_body_para(container, text: str, italic: bool = False, size: float = 9.0, color: str = "1F2937", space_after: float = 2.0):
        p = container.add_paragraph()
        r = p.add_run(text)
        r.font.name = font_name
        r.font.size = Pt(size)
        r.font.italic = italic
        r.font.color.rgb = hex_to_rgb(color)
        p.paragraph_format.space_before = Pt(0)
        p.paragraph_format.space_after = Pt(space_after)
        return p

    def add_bullet(container, text: str, size: float = 8.8) -> None:
        p = container.add_paragraph()
        r_b = p.add_run("•  ")
        r_b.font.name = font_name
        r_b.font.size = Pt(size)
        r_b.font.bold = True
        r_b.font.color.rgb = hex_to_rgb(pal["accent"])
        r = p.add_run(text)
        r.font.name = font_name
        r.font.size = Pt(size)
        r.font.color.rgb = hex_to_rgb("1F2937")
        p.paragraph_format.left_indent = Inches(0.18)
        p.paragraph_format.first_line_indent = Inches(-0.12)
        p.paragraph_format.space_after = Pt(1.5)
        p.paragraph_format.line_spacing = 1.08

    def add_skill_table(container) -> None:
        cats = group_skills_by_category(profile)
        tbl = container.add_table(rows=len(cats), cols=2)
        tbl.alignment = WD_TABLE_ALIGNMENT.LEFT
        tbl.autofit = False
        for row_idx, (cat, items) in enumerate(cats):
            row = tbl.rows[row_idx]
            c0, c1 = row.cells[0], row.cells[1]
            c0.width = Inches(1.85)
            c1.width = Inches(5.45)
            if row_idx % 2 == 0:
                docx_set_cell_shading(c0, pal["tint"])
                docx_set_cell_shading(c1, pal["tint"])
            docx_set_cell_margins(c0, top=40, bottom=40, left=80, right=80)
            docx_set_cell_margins(c1, top=40, bottom=40, left=80, right=80)
            p0 = c0.paragraphs[0]
            p0.paragraph_format.space_after = Pt(0)
            r0 = p0.add_run(cat)
            r0.font.name = font_name
            r0.font.size = Pt(8.5)
            r0.font.bold = True
            r0.font.color.rgb = hex_to_rgb(pal["primary"])
            p1 = c1.paragraphs[0]
            p1.paragraph_format.space_after = Pt(0)
            r1 = p1.add_run(", ".join(items))
            r1.font.name = font_name
            r1.font.size = Pt(8.5)
            r1.font.color.rgb = hex_to_rgb("1F2937")
        tbl_borders = parse_xml(
            f'<w:tblBorders {nsdecls("w")}>'
            f'<w:top w:val="single" w:sz="4" w:space="0" w:color="CBD5E1"/>'
            f'<w:bottom w:val="single" w:sz="4" w:space="0" w:color="CBD5E1"/>'
            '<w:left w:val="none" w:sz="0" w:space="0" w:color="auto"/>'
            '<w:right w:val="none" w:sz="0" w:space="0" w:color="auto"/>'
            f'<w:insideH w:val="single" w:sz="4" w:space="0" w:color="E2E8F0"/>'
            '<w:insideV w:val="none" w:sz="0" w:space="0" w:color="auto"/>'
            "</w:tblBorders>"
        )
        tbl._tbl.tblPr.append(tbl_borders)

    def render_section_content(container, sec: str) -> None:
        if sec == "summary" and profile.summary:
            add_body_para(container, profile.summary, size=9.0, space_after=3)
        elif sec == "skills":
            if profile.has_skill_table and container is doc:
                add_skill_table(doc)
            else:
                add_body_para(
                    container,
                    ", ".join(profile.display_skill(s) for s in profile.skills_listed),
                    size=9.0,
                    space_after=3,
                )
        elif sec == "experience":
            for we in profile.work_experience:
                p = container.add_paragraph()
                tag = " (Internship)" if (we.employment_type == "Internship" and "intern" not in we.title.lower()) else ""
                rt = p.add_run(f"{we.title}{tag}")
                rt.font.name = font_name
                rt.font.size = Pt(9.5)
                rt.font.bold = True
                rt.font.color.rgb = hex_to_rgb("111827")
                rc = p.add_run(f"  |  {we.company}, {we.location}  |  {we.display_range}")
                rc.font.name = font_name
                rc.font.size = Pt(8.6)
                rc.font.color.rgb = hex_to_rgb(pal["muted"])
                p.paragraph_format.space_before = Pt(3)
                p.paragraph_format.space_after = Pt(1.5)
                p.paragraph_format.keep_with_next = True
                for b in we.bullets:
                    add_bullet(container, b, size=8.6)
        elif sec == "projects":
            for pr in profile.projects:
                p = container.add_paragraph()
                rn = p.add_run(pr.name)
                rn.font.name = font_name
                rn.font.size = Pt(9.3)
                rn.font.bold = True
                rn.font.color.rgb = hex_to_rgb("111827")
                if pr.display_tech:
                    rtech = p.add_run(f"  ({', '.join(pr.display_tech)})")
                    rtech.font.name = font_name
                    rtech.font.size = Pt(8.3)
                    rtech.font.italic = True
                    rtech.font.color.rgb = hex_to_rgb(pal["muted"])
                p.paragraph_format.space_before = Pt(2.5)
                p.paragraph_format.space_after = Pt(1)
                p.paragraph_format.keep_with_next = True
                add_body_para(container, pr.description, size=8.6, space_after=2)
        elif sec == "education":
            ed = profile.education_details
            p = container.add_paragraph()
            rd = p.add_run(ed["degree"])
            rd.font.name = font_name
            rd.font.size = Pt(9.2)
            rd.font.bold = True
            rd.font.color.rgb = hex_to_rgb("111827")
            gpa_txt = f"  |  GPA: {ed['gpa']}" if ed["gpa"] else ""
            ru = p.add_run(f"  —  {ed['university']}  ({ed['graduation_year']}){gpa_txt}")
            ru.font.name = font_name
            ru.font.size = Pt(8.6)
            ru.font.color.rgb = hex_to_rgb(pal["muted"])
            p.paragraph_format.space_after = Pt(2)
        elif sec == "certifications":
            for cert in profile.certifications:
                add_bullet(container, cert, size=8.6)

    # ---- Layout Dispatch ----
    if profile.layout_variant == "modern_two_column":
        # Top compact banner using a clean 1-cell shaded table? Or clean 2-col table body.
        tbl = doc.add_table(rows=1, cols=2)
        tbl.alignment = WD_TABLE_ALIGNMENT.CENTER
        tbl.autofit = False
        docx_remove_table_borders(tbl)
        left_cell, right_cell = tbl.rows[0].cells[0], tbl.rows[0].cells[1]
        left_cell.width = Inches(2.25)
        right_cell.width = Inches(5.15)
        docx_set_cell_shading(left_cell, pal["tint"])
        docx_set_cell_margins(left_cell, top=140, bottom=140, left=120, right=120)
        docx_set_cell_margins(right_cell, top=140, bottom=140, left=160, right=80)

        # Left column: Name, Contact, Skills, Education, Certifications
        lp = left_cell.paragraphs[0]
        r_name = lp.add_run(profile.name)
        r_name.font.name = font_name
        r_name.font.size = Pt(15)
        r_name.font.bold = True
        r_name.font.color.rgb = hex_to_rgb(pal["primary"])
        lp.paragraph_format.space_after = Pt(4)

        add_body_para(left_cell, profile.location, size=8.3, color=pal["muted"], space_after=1)
        add_body_para(left_cell, profile.phone, size=8.3, color=pal["muted"], space_after=1)
        add_body_para(left_cell, profile.email, size=8.2, color=pal["muted"], space_after=1)
        add_body_para(left_cell, profile.portfolio_url, size=7.8, color=pal["accent"], space_after=6)

        for sec in ["skills", "education", "certifications"]:
            if sec == "certifications" and not profile.certifications:
                continue
            add_section_heading(left_cell, profile.headings_used[sec])
            if sec == "skills":
                for cat, items in group_skills_by_category(profile):
                    p_cat = left_cell.add_paragraph()
                    rc = p_cat.add_run(f"{cat}: ")
                    rc.font.name = font_name
                    rc.font.size = Pt(8.0)
                    rc.font.bold = True
                    rc.font.color.rgb = hex_to_rgb(pal["primary"])
                    ri = p_cat.add_run(", ".join(items))
                    ri.font.name = font_name
                    ri.font.size = Pt(8.0)
                    ri.font.color.rgb = hex_to_rgb("1F2937")
                    p_cat.paragraph_format.space_after = Pt(2.5)
            elif sec == "education":
                ed = profile.education_details
                add_body_para(left_cell, ed["degree"], size=8.6, color="111827", space_after=0.5)
                add_body_para(left_cell, f"{ed['university']} ({ed['graduation_year']})", size=8.0, color=pal["muted"], space_after=1)
                if ed["gpa"]:
                    add_body_para(left_cell, f"GPA: {ed['gpa']}", size=8.0, color=pal["muted"], space_after=2)
            elif sec == "certifications":
                for cert in profile.certifications:
                    add_body_para(left_cell, f"• {cert}", size=8.0, space_after=1.5)

        # Right column: Summary, Experience, Projects
        rp0 = right_cell.paragraphs[0]
        rp0.paragraph_format.space_after = Pt(0)
        for sec in ["summary", "experience", "projects"]:
            if sec == "summary" and not profile.summary:
                continue
            if sec == "experience" and not profile.work_experience:
                continue
            if sec == "projects" and not profile.projects:
                continue
            add_section_heading(right_cell, profile.headings_used[sec])
            render_section_content(right_cell, sec)

    elif profile.layout_variant == "executive_banner":
        banner = doc.add_table(rows=1, cols=1)
        banner.alignment = WD_TABLE_ALIGNMENT.CENTER
        banner.autofit = False
        docx_remove_table_borders(banner)
        bcell = banner.rows[0].cells[0]
        bcell.width = Inches(7.4)
        docx_set_cell_shading(bcell, pal["primary"])
        docx_set_cell_margins(bcell, top=140, bottom=140, left=180, right=180)
        bp = bcell.paragraphs[0]
        rn = bp.add_run(profile.name)
        rn.font.name = font_name
        rn.font.size = Pt(18)
        rn.font.bold = True
        rn.font.color.rgb = RGBColor(255, 255, 255)
        bp.paragraph_format.space_after = Pt(2)
        bc = bcell.add_paragraph()
        rc = bc.add_run(f"{profile.location}   |   {profile.phone}   |   {profile.email}   |   {profile.portfolio_url}")
        rc.font.name = font_name
        rc.font.size = Pt(8.5)
        rc.font.color.rgb = RGBColor(226, 232, 240)
        bc.paragraph_format.space_after = Pt(0)

        for sec in ordered_sections(profile):
            add_section_heading(doc, profile.headings_used[sec], left_bar=True)
            render_section_content(doc, sec)

    else:
        # classic_single_column, compact_skills_first, academic_technical, minimalist_bold_headings
        p_name = doc.add_paragraph()
        p_contact = doc.add_paragraph()
        if profile.layout_variant == "classic_single_column":
            p_name.alignment = WD_ALIGN_PARAGRAPH.CENTER
            p_contact.alignment = WD_ALIGN_PARAGRAPH.CENTER
        rn = p_name.add_run(profile.name)
        rn.font.name = font_name
        rn.font.size = Pt(18 if profile.layout_variant != "compact_skills_first" else 16)
        rn.font.bold = True
        rn.font.color.rgb = hex_to_rgb(pal["primary"])
        p_name.paragraph_format.space_after = Pt(2)

        rc = p_contact.add_run(f"{profile.location}  •  {profile.phone}  •  {profile.email}  •  {profile.portfolio_url}")
        rc.font.name = font_name
        rc.font.size = Pt(8.5)
        rc.font.color.rgb = hex_to_rgb(pal["muted"])
        p_contact.paragraph_format.space_after = Pt(4)
        docx_add_bottom_border(p_contact, pal["primary"], sz="10")

        for sec in ordered_sections(profile):
            add_section_heading(doc, profile.headings_used[sec])
            render_section_content(doc, sec)

    doc.save(str(out_path))


# ---------------------------------------------------------------------------
# PDF Renderer (ReportLab Platypus, 6 distinct layouts, selectable text, no clipping)
# ---------------------------------------------------------------------------

def rl_esc(text: str) -> str:
    return xml_escape(text, {'"': "&quot;", "'": "&apos;"})


def render_pdf(profile: CandidateProfile, out_path: Path) -> None:
    pal = PALETTES[int(profile.candidate_id[1:]) % len(PALETTES)]
    c_primary = colors.HexColor(f"#{pal['primary']}")
    c_accent = colors.HexColor(f"#{pal['accent']}")
    c_tint = colors.HexColor(f"#{pal['tint']}")
    c_muted = colors.HexColor(f"#{pal['muted']}")
    c_dark = colors.HexColor("#1F2937")
    c_rule = colors.HexColor("#CBD5E1")

    if profile.layout_variant == "academic_technical":
        font_reg, font_bold, font_ital = "Times-Roman", "Times-Bold", "Times-Italic"
    else:
        font_reg, font_bold, font_ital = "Helvetica", "Helvetica-Bold", "Helvetica-Oblique"

    s_name = ParagraphStyle(
        "name",
        fontName=font_bold,
        fontSize=17.5 if profile.layout_variant != "compact_skills_first" else 15.5,
        leading=21,
        textColor=c_primary,
        alignment=TA_CENTER if profile.layout_variant == "classic_single_column" else TA_LEFT,
        spaceAfter=2,
    )
    s_contact = ParagraphStyle(
        "contact",
        fontName=font_reg,
        fontSize=8.2,
        leading=10.5,
        textColor=c_muted,
        alignment=TA_CENTER if profile.layout_variant == "classic_single_column" else TA_LEFT,
        spaceAfter=4,
    )
    s_h = ParagraphStyle(
        "heading",
        fontName=font_bold,
        fontSize=9.8,
        leading=12.5,
        textColor=c_primary,
        spaceBefore=7,
        spaceAfter=2.5,
        keepWithNext=True,
    )
    s_body = ParagraphStyle(
        "body",
        fontName=font_reg,
        fontSize=8.6,
        leading=11.3,
        textColor=c_dark,
        spaceAfter=2.2,
    )
    s_small = ParagraphStyle(
        "small",
        fontName=font_reg,
        fontSize=7.9,
        leading=10.2,
        textColor=c_dark,
        spaceAfter=1.8,
    )
    s_job = ParagraphStyle(
        "job",
        fontName=font_bold,
        fontSize=9.0,
        leading=11.4,
        textColor=colors.HexColor("#111827"),
        spaceBefore=3.5,
        spaceAfter=1.0,
        keepWithNext=True,
    )
    s_bullet = ParagraphStyle(
        "bullet",
        fontName=font_reg,
        fontSize=8.3,
        leading=10.8,
        textColor=c_dark,
        leftIndent=10,
        firstLineIndent=-6,
        spaceAfter=1.5,
    )
    s_tbl_cat = ParagraphStyle("tbl_cat", fontName=font_bold, fontSize=8.0, leading=10.0, textColor=c_primary)
    s_tbl_val = ParagraphStyle("tbl_val", fontName=font_reg, fontSize=8.0, leading=10.2, textColor=c_dark)

    def make_heading(title: str, left_accent: bool = False, width: float | None = None):
        disp = title if profile.layout_variant == "minimalist_bold_headings" else title.upper()
        if left_accent:
            t = Table(
                [[Paragraph(rl_esc(disp), ParagraphStyle("hl", parent=s_h, spaceBefore=0, spaceAfter=0))]],
                colWidths=[width] if width else None,
            )
            t.setStyle(TableStyle([
                ("LINEBEFORE", (0, 0), (0, 0), 3, c_accent),
                ("LEFTPADDING", (0, 0), (0, 0), 6),
                ("RIGHTPADDING", (0, 0), (0, 0), 0),
                ("TOPPADDING", (0, 0), (0, 0), 1),
                ("BOTTOMPADDING", (0, 0), (0, 0), 1),
                ("BACKGROUND", (0, 0), (0, 0), c_tint),
            ]))
            return KeepTogether([Spacer(1, 6), t, Spacer(1, 3)])
        return KeepTogether([
            Paragraph(rl_esc(disp), s_h),
            HRFlowable(width="100%", thickness=0.8, color=c_accent, spaceBefore=0, spaceAfter=3),
        ])

    def build_skill_table_flowable(total_width: float):
        cats = group_skills_by_category(profile)
        data = [
            [Paragraph(rl_esc(cat), s_tbl_cat), Paragraph(rl_esc(", ".join(items)), s_tbl_val)]
            for cat, items in cats
        ]
        tbl = Table(data, colWidths=[total_width * 0.27, total_width * 0.73], repeatRows=0, splitByRow=1)
        style_cmds = [
            ("VALIGN", (0, 0), (-1, -1), "TOP"),
            ("LEFTPADDING", (0, 0), (-1, -1), 5),
            ("RIGHTPADDING", (0, 0), (-1, -1), 5),
            ("TOPPADDING", (0, 0), (-1, -1), 3),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 3),
            ("LINEABOVE", (0, 0), (-1, 0), 0.5, c_rule),
            ("LINEBELOW", (0, -1), (-1, -1), 0.5, c_rule),
            ("LINEBELOW", (0, 0), (-1, -2), 0.3, colors.HexColor("#E2E8F0")),
        ]
        for r_idx in range(0, len(cats), 2):
            style_cmds.append(("BACKGROUND", (0, r_idx), (-1, r_idx), c_tint))
        tbl.setStyle(TableStyle(style_cmds))
        return tbl

    def section_flowables(sec: str, avail_width: float, compact: bool = False) -> list:
        out: list = []
        b_style = s_small if compact else s_body
        bl_style = ParagraphStyle("blc", parent=s_bullet, fontSize=7.7, leading=10.0) if compact else s_bullet
        if sec == "summary" and profile.summary:
            out.append(Paragraph(rl_esc(profile.summary), b_style))
        elif sec == "skills":
            if profile.has_skill_table and not compact:
                out.append(build_skill_table_flowable(avail_width))
                out.append(Spacer(1, 2))
            elif compact:
                for cat, items in group_skills_by_category(profile):
                    txt = f"<b><font color='#{pal['primary']}'>{rl_esc(cat)}:</font></b> {rl_esc(', '.join(items))}"
                    out.append(Paragraph(txt, s_small))
            else:
                txt = ", ".join(profile.display_skill(s) for s in profile.skills_listed)
                out.append(Paragraph(rl_esc(txt), b_style))
        elif sec == "experience":
            for we in profile.work_experience:
                tag = " (Internship)" if (we.employment_type == "Internship" and "intern" not in we.title.lower()) else ""
                hdr = (
                    f"{rl_esc(we.title)}{rl_esc(tag)} "
                    f"<font name='{font_reg}' size='8.0' color='#{pal['muted']}'>"
                    f"| {rl_esc(we.company)}, {rl_esc(we.location)} | {rl_esc(we.display_range)}</font>"
                )
                first_b = f"-  {rl_esc(we.bullets[0])}" if we.bullets else ""
                if we.bullets:
                    out.append(KeepTogether([Paragraph(hdr, s_job), Paragraph(first_b, bl_style)]))
                    for b in we.bullets[1:]:
                        out.append(Paragraph(f"-  {rl_esc(b)}", bl_style))
                else:
                    out.append(Paragraph(hdr, s_job))
        elif sec == "projects":
            for pr in profile.projects:
                tech_part = (
                    f" <font name='{font_ital}' size='7.9' color='#{pal['muted']}'>"
                    f"({rl_esc(', '.join(pr.display_tech))})</font>"
                    if pr.display_tech else ""
                )
                p_head = Paragraph(f"<b>{rl_esc(pr.name)}</b>{tech_part}", ParagraphStyle("pj", parent=s_job, fontSize=8.7, spaceBefore=2.5))
                out.append(KeepTogether([p_head, Paragraph(rl_esc(pr.description), b_style)]))
        elif sec == "education":
            ed = profile.education_details
            gpa_txt = f" | GPA: {ed['gpa']}" if ed["gpa"] else ""
            if compact:
                out.append(Paragraph(f"<b>{rl_esc(ed['degree'])}</b>", s_small))
                out.append(Paragraph(rl_esc(f"{ed['university']} ({ed['graduation_year']}){gpa_txt}"), ParagraphStyle("edm", parent=s_small, textColor=c_muted)))
            else:
                txt = (
                    f"<b>{rl_esc(ed['degree'])}</b> - "
                    f"<font color='#{pal['muted']}'>{rl_esc(ed['university'])} ({ed['graduation_year']}){rl_esc(gpa_txt)}</font>"
                )
                out.append(Paragraph(txt, b_style))
        elif sec == "certifications":
            for cert in profile.certifications:
                out.append(Paragraph(f"-  {rl_esc(cert)}", bl_style))
        return out

    page_w, page_h = LETTER
    margin = 0.48 * inch
    usable_w = page_w - 2 * margin

    if profile.layout_variant == "modern_two_column":
        # Two-column shaded header panel + full-width core body + two-column footer panel
        # (preserves crisp multi-column resume design while keeping wrapped skills/certs intact in text extraction)
        doc = SimpleDocTemplate(
            str(out_path),
            pagesize=LETTER,
            leftMargin=margin,
            rightMargin=margin,
            topMargin=margin,
            bottomMargin=margin,
            title=f"{profile.name} - Resume",
            author=profile.name,
            subject="Resume",
        )
        left_w = usable_w * 0.36
        right_w = usable_w * 0.64

        left_elems = [
            Paragraph(rl_esc(profile.name), ParagraphStyle("sname", parent=s_name, fontSize=15.0, leading=18, spaceAfter=3)),
            Paragraph(rl_esc(profile.location), ParagraphStyle("sc", parent=s_small, textColor=c_muted, spaceAfter=1)),
            Paragraph(rl_esc(profile.phone), ParagraphStyle("sc2", parent=s_small, textColor=c_muted, spaceAfter=1)),
            Paragraph(rl_esc(profile.email), ParagraphStyle("sc3", parent=s_small, fontSize=7.6, textColor=c_muted, spaceAfter=1)),
            Paragraph(rl_esc(profile.portfolio_url), ParagraphStyle("sc4", parent=s_small, fontSize=7.2, textColor=c_accent, spaceAfter=0)),
        ]
        if profile.summary:
            right_elems = [
                Paragraph(rl_esc(profile.headings_used["summary"].upper()), ParagraphStyle("sh", parent=s_h, fontSize=8.5, spaceBefore=0, spaceAfter=2)),
                Paragraph(rl_esc(profile.summary), ParagraphStyle("sb", parent=s_body, fontSize=8.2, leading=10.8, spaceAfter=0)),
            ]
        else:
            right_elems = [
                Paragraph(rl_esc(profile.headings_used["education"].upper()), ParagraphStyle("sh", parent=s_h, fontSize=8.5, spaceBefore=0, spaceAfter=2)),
                *section_flowables("education", right_w - 16, compact=True),
            ]

        top_tbl = Table([[left_elems, right_elems]], colWidths=[left_w, right_w])
        top_tbl.setStyle(TableStyle([
            ("VALIGN", (0, 0), (-1, -1), "TOP"),
            ("BACKGROUND", (0, 0), (0, 0), c_tint),
            ("BACKGROUND", (1, 0), (1, 0), colors.HexColor("#F8FAFC")),
            ("LEFTPADDING", (0, 0), (-1, -1), 10),
            ("RIGHTPADDING", (0, 0), (-1, -1), 10),
            ("TOPPADDING", (0, 0), (-1, -1), 8),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 8),
            ("LINEAFTER", (0, 0), (0, 0), 1.5, c_accent),
            ("LINEBELOW", (0, 0), (-1, 0), 0.75, c_rule),
        ]))

        story: list = [top_tbl, Spacer(1, 5)]
        for sec in ["skills", "experience", "projects"]:
            if sec == "skills" and not profile.skills_listed:
                continue
            if sec == "experience" and not profile.work_experience:
                continue
            if sec == "projects" and not profile.projects:
                continue
            story.append(make_heading(profile.headings_used[sec]))
            story.extend(section_flowables(sec, usable_w))

        # Bottom two-column Education & Certifications panel (wide enough so cert titles stay single-line)
        s_fh = ParagraphStyle("fh", parent=s_h, spaceBefore=2, spaceAfter=2)
        footer_left: list = []
        if profile.summary:
            footer_left.append(Paragraph(rl_esc(profile.headings_used["education"].upper()), s_fh))
            footer_left.extend(section_flowables("education", usable_w * 0.44, compact=True))
        footer_right: list = []
        if profile.certifications:
            footer_right.append(Paragraph(rl_esc(profile.headings_used["certifications"].upper()), s_fh))
            footer_right.extend(section_flowables("certifications", usable_w * 0.52, compact=True))

        if footer_left and footer_right:
            story.append(Spacer(1, 4))
            foot_tbl = Table([[footer_left, footer_right]], colWidths=[usable_w * 0.46, usable_w * 0.54])
            foot_tbl.setStyle(TableStyle([
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ("LEFTPADDING", (0, 0), (0, 0), 0),
                ("RIGHTPADDING", (0, 0), (0, 0), 8),
                ("LEFTPADDING", (1, 0), (1, 0), 10),
                ("RIGHTPADDING", (1, 0), (1, 0), 0),
                ("TOPPADDING", (0, 0), (-1, -1), 6),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 0),
                ("LINEABOVE", (0, 0), (-1, 0), 0.75, c_accent),
                ("LINEAFTER", (0, 0), (0, 0), 0.5, c_rule),
            ]))
            story.append(foot_tbl)
        elif footer_left:
            story.append(make_heading(profile.headings_used["education"]))
            story.extend(section_flowables("education", usable_w, compact=True))
        elif footer_right:
            story.append(make_heading(profile.headings_used["certifications"]))
            story.extend(section_flowables("certifications", usable_w, compact=True))

        doc.build(story)
        return

    # Single-column flowable templates (5 layouts)
    doc = SimpleDocTemplate(
        str(out_path),
        pagesize=LETTER,
        leftMargin=margin,
        rightMargin=margin,
        topMargin=margin,
        bottomMargin=margin,
        title=f"{profile.name} - Resume",
        author=profile.name,
        subject="Resume",
    )
    story = []

    if profile.layout_variant == "executive_banner":
        banner_html = (
            f"<font name='{font_bold}' size='17' color='white'>{rl_esc(profile.name)}</font><br/>"
            f"<font name='{font_reg}' size='8.2' color='#E2E8F0'>"
            f"{rl_esc(profile.location)}  |  {rl_esc(profile.phone)}  |  {rl_esc(profile.email)}  |  {rl_esc(profile.portfolio_url)}"
            f"</font>"
        )
        banner = Table([[Paragraph(banner_html, ParagraphStyle("bn", leading=14))]], colWidths=[usable_w])
        banner.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (0, 0), c_primary),
            ("LEFTPADDING", (0, 0), (0, 0), 12),
            ("RIGHTPADDING", (0, 0), (0, 0), 12),
            ("TOPPADDING", (0, 0), (0, 0), 10),
            ("BOTTOMPADDING", (0, 0), (0, 0), 10),
        ]))
        story.append(banner)
        story.append(Spacer(1, 5))
        for sec in ordered_sections(profile):
            story.append(make_heading(profile.headings_used[sec], left_accent=True, width=usable_w))
            story.extend(section_flowables(sec, usable_w))
    else:
        story.append(Paragraph(rl_esc(profile.name), s_name))
        contact_line = f"{profile.location}  |  {profile.phone}  |  {profile.email}  |  {profile.portfolio_url}"
        story.append(Paragraph(rl_esc(contact_line), s_contact))
        story.append(HRFlowable(width="100%", thickness=1.4, color=c_primary, spaceBefore=0, spaceAfter=4))
        for sec in ordered_sections(profile):
            story.append(make_heading(profile.headings_used[sec]))
            story.extend(section_flowables(sec, usable_w))

    doc.build(story)


# ---------------------------------------------------------------------------
# Deterministic Test Queries
# ---------------------------------------------------------------------------

QUERY_DEFINITIONS: list[dict[str, Any]] = [
    {
        "query_id": "Q01",
        "query": "Python developers with Django and 3+ years experience.",
        "eligibility_criteria": {
            "description": "Job role is Python Backend Developer or Full Stack Developer; candidate skills include both Python and Django; total_experience_years >= 3.",
            "job_roles": ["Python Backend Developer", "Full Stack Developer"],
            "required_skills_all": ["Python", "Django"],
            "required_skills_any": [],
            "min_experience_years": 3,
            "max_experience_years": None,
            "project_skill_any": [],
        },
    },
    {
        "query_id": "Q02",
        "query": "React developers with TypeScript.",
        "eligibility_criteria": {
            "description": "Any engineering role whose canonical skills include both React and TypeScript (including aliases like React.js / TS and project-only mentions).",
            "job_roles": [],
            "required_skills_all": ["React", "TypeScript"],
            "required_skills_any": [],
            "min_experience_years": 0,
            "max_experience_years": None,
            "project_skill_any": [],
        },
    },
    {
        "query_id": "Q03",
        "query": "Freshers with Python and machine learning projects.",
        "eligibility_criteria": {
            "description": "total_experience_years == 0; canonical skills include Python; at least one project uses an ML technology (Machine Learning, PyTorch, TensorFlow, Scikit-learn, XGBoost, LightGBM, Hugging Face, Transformers, or Natural Language Processing).",
            "job_roles": [],
            "required_skills_all": ["Python"],
            "required_skills_any": [],
            "min_experience_years": 0,
            "max_experience_years": 0,
            "project_skill_any": sorted(ML_PROJECT_KEYWORDS),
        },
    },
    {
        "query_id": "Q04",
        "query": "DevOps engineers with Docker and Kubernetes.",
        "eligibility_criteria": {
            "description": "Job role is DevOps Engineer; canonical skills include both Docker and Kubernetes (including K8s alias).",
            "job_roles": ["DevOps Engineer"],
            "required_skills_all": ["Docker", "Kubernetes"],
            "required_skills_any": [],
            "min_experience_years": 0,
            "max_experience_years": None,
            "project_skill_any": [],
        },
    },
    {
        "query_id": "Q05",
        "query": "Java developers with Spring Boot and 5+ years experience.",
        "eligibility_criteria": {
            "description": "Job role is Java Backend Developer or Full Stack Developer; canonical skills include both Java and Spring Boot; total_experience_years >= 5.",
            "job_roles": ["Java Backend Developer", "Full Stack Developer"],
            "required_skills_all": ["Java", "Spring Boot"],
            "required_skills_any": [],
            "min_experience_years": 5,
            "max_experience_years": None,
            "project_skill_any": [],
        },
    },
    {
        "query_id": "Q06",
        "query": "Backend developers with Redis and PostgreSQL.",
        "eligibility_criteria": {
            "description": "Job role is Python Backend Developer or Java Backend Developer; canonical skills include both Redis and PostgreSQL (including Postgres alias).",
            "job_roles": ["Python Backend Developer", "Java Backend Developer"],
            "required_skills_all": ["Redis", "PostgreSQL"],
            "required_skills_any": [],
            "min_experience_years": 0,
            "max_experience_years": None,
            "project_skill_any": [],
        },
    },
    {
        "query_id": "Q07",
        "query": "Data scientists with SQL and Pandas.",
        "eligibility_criteria": {
            "description": "Job role is Data Scientist; canonical skills include both SQL and Pandas.",
            "job_roles": ["Data Scientist"],
            "required_skills_all": ["SQL", "Pandas"],
            "required_skills_any": [],
            "min_experience_years": 0,
            "max_experience_years": None,
            "project_skill_any": [],
        },
    },
    {
        "query_id": "Q08",
        "query": "Full stack developers with React and Django.",
        "eligibility_criteria": {
            "description": "Job role is Full Stack Developer; canonical skills include both React and Django.",
            "job_roles": ["Full Stack Developer"],
            "required_skills_all": ["React", "Django"],
            "required_skills_any": [],
            "min_experience_years": 0,
            "max_experience_years": None,
            "project_skill_any": [],
        },
    },
    {
        "query_id": "Q09",
        "query": "QA engineers with Selenium.",
        "eligibility_criteria": {
            "description": "Job role is QA Engineer; canonical skills include Selenium.",
            "job_roles": ["QA Engineer"],
            "required_skills_all": ["Selenium"],
            "required_skills_any": [],
            "min_experience_years": 0,
            "max_experience_years": None,
            "project_skill_any": [],
        },
    },
    {
        "query_id": "Q10",
        "query": "ML engineers with PyTorch and deployment experience.",
        "eligibility_criteria": {
            "description": "Job role is ML Engineer; canonical skills include PyTorch and at least one deployment/serving skill (Docker, Kubernetes, FastAPI, TorchServe, ONNX, Triton, AWS SageMaker, MLOps, or Model Deployment).",
            "job_roles": ["ML Engineer"],
            "required_skills_all": ["PyTorch"],
            "required_skills_any": sorted(DEPLOYMENT_SKILLS),
            "min_experience_years": 0,
            "max_experience_years": None,
            "project_skill_any": [],
        },
    },
    {
        "query_id": "Q11",
        "query": "Senior engineers (6+ years) with AWS and Docker experience.",
        "eligibility_criteria": {
            "description": "Any engineering role with total_experience_years >= 6 and canonical skills including both AWS and Docker.",
            "job_roles": [],
            "required_skills_all": ["AWS", "Docker"],
            "required_skills_any": [],
            "min_experience_years": 6,
            "max_experience_years": None,
            "project_skill_any": [],
        },
    },
    {
        "query_id": "Q12",
        "query": "Frontend developers experienced with JavaScript and Tailwind CSS.",
        "eligibility_criteria": {
            "description": "Job role is Frontend Developer; canonical skills include both JavaScript (including JS alias) and Tailwind CSS (including Tailwind alias).",
            "job_roles": ["Frontend Developer"],
            "required_skills_all": ["JavaScript", "Tailwind CSS"],
            "required_skills_any": [],
            "min_experience_years": 0,
            "max_experience_years": None,
            "project_skill_any": [],
        },
    },
]


def evaluate_query(criteria: dict[str, Any], ground_truth_records: list[dict[str, Any]]) -> list[str]:
    matches: list[str] = []
    allowed_roles = set(criteria["job_roles"])
    req_all = set(criteria["required_skills_all"])
    req_any = set(criteria["required_skills_any"])
    min_exp = criteria["min_experience_years"]
    max_exp = criteria["max_experience_years"]
    proj_any = set(criteria["project_skill_any"])

    for c in ground_truth_records:
        if allowed_roles and c["job_role"] not in allowed_roles:
            continue
        yrs = c["total_experience_years"]
        if yrs < min_exp:
            continue
        if max_exp is not None and yrs > max_exp:
            continue
        skills = set(c["skills"])
        if not req_all.issubset(skills):
            continue
        if req_any and not (req_any & skills):
            continue
        if proj_any:
            has_proj_skill = any(
                bool(proj_any & set(p["technologies"])) for p in c["projects"]
            )
            if not has_proj_skill:
                continue
        matches.append(c["candidate_id"])
    return matches


# ---------------------------------------------------------------------------
# Main Orchestrator
# ---------------------------------------------------------------------------

def main() -> None:
    random.seed(SEED)
    Faker.seed(SEED)
    rng = random.Random(SEED)

    RESUMES_DIR.mkdir(parents=True, exist_ok=True)
    GROUND_TRUTH_DIR.mkdir(parents=True, exist_ok=True)

    # Clear any prior generated resume files so re-runs stay clean and deterministic
    for existing in RESUMES_DIR.iterdir():
        if existing.is_file() and re.match(r"^C\d{3}\.(pdf|docx|txt)$", existing.name):
            existing.unlink()

    print("Generating structured candidate profiles (seed=42)...")
    profiles = generate_profiles(rng)

    print("Rendering 100 resume documents (PDF, DOCX, TXT)...")
    for p in profiles:
        out_path = RESUMES_DIR / p.source_file
        if p.file_format == "pdf":
            render_pdf(p, out_path)
        elif p.file_format == "docx":
            render_docx(p, out_path, rng)
        elif p.file_format == "txt":
            render_txt(p, out_path)
        else:
            raise ValueError(f"Unsupported format: {p.file_format}")

    ground_truth_records = [p.to_ground_truth() for p in profiles]
    CANDIDATES_PATH.write_text(
        json.dumps(
            {
                "reference_date": f"{REFERENCE_YEAR:04d}-{REFERENCE_MONTH:02d}",
                "random_seed": SEED,
                "total_candidates": len(ground_truth_records),
                "candidates": ground_truth_records,
            },
            indent=2,
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )

    query_entries: list[dict[str, Any]] = []
    for qdef in QUERY_DEFINITIONS:
        expected_ids = evaluate_query(qdef["eligibility_criteria"], ground_truth_records)
        if not expected_ids:
            raise RuntimeError(f"Query {qdef['query_id']} matched zero candidates!")
        query_entries.append({
            "query_id": qdef["query_id"],
            "query": qdef["query"],
            "eligibility_criteria": qdef["eligibility_criteria"],
            "expected_candidate_ids": expected_ids,
            "expected_count": len(expected_ids),
        })

    TEST_QUERIES_PATH.write_text(
        json.dumps(
            {
                "reference_date": f"{REFERENCE_YEAR:04d}-{REFERENCE_MONTH:02d}",
                "total_queries": len(query_entries),
                "queries": query_entries,
            },
            indent=2,
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )

    print(f"Done. Generated {len(profiles)} resumes in {RESUMES_DIR}")
    print(f"Ground truth written to {CANDIDATES_PATH}")
    print(f"Test queries ({len(query_entries)}) written to {TEST_QUERIES_PATH}")
    print("Role distribution:", dict(Counter(p.job_role for p in profiles)))
    print("Experience distribution:", dict(Counter(p.experience_band for p in profiles)))
    print("File format distribution:", dict(Counter(p.file_format for p in profiles)))
    print("Query match counts:", {q["query_id"]: q["expected_count"] for q in query_entries})


if __name__ == "__main__":
    main()
