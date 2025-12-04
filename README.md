# **UWE News Analysis Tool**
*A wood-reuse awareness & site-scouting dashboard for United Wood Economy (UWE).*

---

## **Overview**

The **UWE News Analysis Tool** is a Python-based application designed to help the non-profit **United Wood Economy (UWE)** identify regions showing activity around **wood reuse, deconstruction, reclaimed lumber, and wood recycling**.

Given a **city name** or a **county FIPS code**, the system:

1. Resolves the input into a specific **county + state**  
2. Builds a structured **wood reuse query**  
3. Fetches recent news articles using **NewsAPI.org**  
4. Applies keyword-based **relevance filtering**  
5. Stores and reuses results using a **SQLite cache**  
6. Presents insights through a clean, easy-to-use **Flask web dashboard**

This enables UWE staff to quickly evaluate:

- Local interest in wood reuse  
- Trends in relevant reporting  
- Diversity of news sources  
- Candidate regions for new wood-reuse activities or facilities  

The project supports both:

- **Command-line testing and scripts**, and  
- A full **web interface** for non-technical UWE staff.

---

## **Features**

### **Flexible Search (City or FIPS)**

- Search by **city/town** name  
- Search by **county FIPS**  
- Automatic **city disambiguation**  
  - e.g., “Dallas” → TX vs AR vs OR  

---

### **Location Resolution**

Uses a CSV data file (e.g. `cleaned.csv`) mapping:

```
city → state → county → FIPS
```

Provides:

- **City → FIPS**
- **FIPS → all cities in that county**

---

### **Query Builder (Phase 4)**

Automatically constructs NewsAPI queries using:

- Location-specific keyword(s) such as `"Dallas, Texas"`  
- Wood-reuse–related keywords:
  - “wood reuse”
  - “wood recycling”
  - “reclaimed wood”
  - “reclaimed lumber”
  - “salvaged lumber”
  - “construction and demolition debris”
  - “C&D waste”
  - etc.

---

### **NewsAPI Integration**

- Fetches news articles relevant to wood reuse  
- Maintains compatibility with **free-tier limitations**  
- Supports `max_days_back` clamping  
- Works seamlessly with the SQLite cache  
- Gracefully avoids rate-limit issues when results are cached

---

### **Pipeline (Phase 5)**

Complete multi-step process:

```
City/FIPS → Location → Query → NewsAPI → Cache → Relevance Filter → Summary
```

---

### **SQLite Cache (Phase 6)**

- Saves articles per `(FIPS, from_date, to_date)`  
- Prevents repeated API calls  
- Supports “freshness windows” (default: 7 days)  
- Automatically refreshed when needed  
- Transparent to both CLI and UI users

---

### **Web Dashboard (Flask UI)**

A clean operator-facing dashboard enabling:

- City or FIPS lookup  
- City disambiguation modal (when multiple matches exist)  
- Summary metrics:
  - Interest score  
  - Total relevant articles  
  - Distinct sources  
- Highlighted article cards  
- Query details  
- Cache status indicators  
- Designed for UWE’s real-world workflow

---

## **Project Structure**

```
UWE-News-Analysis/
│
├── app.py                         # Flask web UI
│
├── uwe_news/
│   ├── geo_lookup.py              # FIPS ↔ City resolution
│   ├── query_builder.py           # Builds NewsAPI queries
│   ├── news_client.py             # Handles NewsAPI requests
│   ├── pipeline.py                # End-to-end pipeline logic
│   ├── cache_store.py             # SQLite caching
│   └── __init__.py
│
├── scripts/
│   ├── test_query_builder.py
│   ├── test_pipeline.py
│   └── ...
│
├── cleaned.csv                    # City → State → FIPS CSV dataset
│
├── config/
│   └── keywords.yml               # Wood-related keyword groups
│
├── templates/
│   ├── base.html
│   ├── index.html                 # Search UI + disambiguation
│   └── results.html               # Insights & article list
│
├── requirements.txt
└── README.md
```

---

## **Installation**

### **1. Clone the repository**

```bash
git clone <your-repo-url>
cd UWE-News-Analysis
```

### **2. Create a virtual environment**

```bash
python3 -m venv .venv
source .venv/bin/activate
```

### **3. Install dependencies**

```bash
pip install -e .
pip install -r requirements.txt
```

### **4. Set environment variables**

```bash
export NEWSAPI_KEY="your_api_key_here"
export FLASK_SECRET_KEY="something-random"
```

---

## **Running the Web App**

```bash
flask run
```

Then open the URL printed in the terminal  
(usually `http://127.0.0.1:5000`).

---

## **Using the Web UI**

### **1. Search Panel (left)**

Choose **Search by City**:
- Enter: `Dallas`
- Select correct city/state/county from results

OR choose **Search by FIPS**:
- Enter: `48113`

### **2. Click “Run Analysis”**

The system will:
- Resolve the location
- Build a wood-reuse query
- Fetch + cache articles
- Filter by wood-reuse keywords
- Display insights

### **3. Results Panel (right)**

You’ll see:
- Interest score  
- Relevant article count  
- Distinct source count  
- Highlighted article cards  
- Query details  
- Cache information  

---

## **Running CLI Tests**

### Test the pipeline manually

```bash
python scripts/test_pipeline.py --city "Dallas" --max-days-back 28
```

### Force a fresh API fetch

```bash
python scripts/test_pipeline.py --city "Dallas" --no-cache
```

### Use FIPS directly

```bash
python scripts/test_pipeline.py --fips 48113 --max-days-back 28
```

---

## **Caching Behavior**

The cache lives in:

```
uwe_cache.db
```

It stores:
- `queries` table
- `articles` table

Keyed by:
```
(fips, from_date, to_date)
```

The pipeline:
- Checks cache before calling NewsAPI  
- Uses cached results when fresh  
- Automatically refreshes after successful API call  

This provides:
- Fast UI performance  
- Low API usage  
- Free-tier compatibility  
- Reliability during API outages  

---

## **Query Strategy**

Generated query format:

```
("Dallas, Texas") AND
("wood reuse" OR "wood recycling" OR "reclaimed wood" OR ...)
```

Date window:
- Derived from `years`
- Clamped by `max_days_back` for free-tier compliance

Sorting:
- Uses `sortBy=relevancy` where permitted

---

## **Relevance Filtering**

Filtering rules:
- Join title + description + content
- Convert to lowercase
- Include article if **any** wood-related keyword appears

This removes false positives such as:
- “wood-fired pizza”
- “forest fires”
- general woodworking pieces

---

## **Data Sources Needed**

### **cleaned.csv**

Must contain:
- `city`
- `state`
- `fips`
- `county` (optional)

### **config/keywords.yml**

Contains:
- Wood reuse keyword groups used for filtering

---

## **Environment Variables**

| Variable | Description |
|----------|-------------|
| `NEWSAPI_KEY` | **Required.** NewsAPI.org API key |
| `FLASK_SECRET_KEY` | Optional session/auth key |

---

## **How to Use With NewsAPI Free Tier**

The free tier has limitations. Configure as follows:

### ✔ Limit maximum date range  
In `app.py`:

```python
DEFAULT_MAX_DAYS_BACK = 28
```

### ✔ Limit search window  
Also in `app.py`:

```python
DEFAULT_YEARS = 1
```

### ✔ Limit per-page results  
In `news_client.py`:

```python
DEFAULT_PAGE_SIZE = 20
max_pages = 1
```

### ✔ Use caching heavily  
Caching avoids daily rate limits (100 req/day).

---