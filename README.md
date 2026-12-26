# AeroVista

**Explore More. Understand Better.**

AeroVista is a premium aviation intelligence platform connecting historical Indian flight-fare insights with US airline operational-delay analysis. It is designed to make distinct aviation datasets easier to explore and understand; it is not a live flight-booking service and does not provide real-time prices.

## Project overview

AeroVista serves travelers and aviation researchers interested in historical fares, as well as analysts studying airline and airport operational performance. The platform is organized as two independent analytical modules:

- **India Fare Intelligence** explores historical Indian fare observations.
- **US Delay Intelligence** explores US carrier–airport–month operational delay aggregates.

These datasets have different geographic coverage, structures, and analytical purposes. Their ingestion, validation, processing, analytics, and any future ML workflows must remain independent. The datasets must never be merged.

## Planned product features

The features below are planned; they are not yet implemented as user-facing workflows.

### India Fare Intelligence

1. **Flight Discovery** — Explore recorded fare observations by route, date, airline, and available itinerary attributes. This is historical dataset exploration, not live flight availability.
2. **Fare Comparison** — Compare observed fares across the routes and itinerary attributes represented in the dataset.
3. **Fare Estimator (ML)** — Experiment with estimates from historical fare data. Results will be experimental and are not guaranteed future prices.
4. **Fare Intelligence Dashboard** — Summarize historical fare distributions and coverage for the available dataset.
5. **Scenario Lab** — Explore hypothetical changes to supported fare inputs without implying causal market effects.
6. **Advanced Fare Research Workspace** — Support deeper exploratory analysis of the available fare data and its limitations.

### US Delay Intelligence

7. **Airline Reliability Dashboard** — Summarize carrier-level operational performance from monthly aggregates.
8. **Airport Performance Analysis** — Explore aggregate operational measures by airport.
9. **Delay Cause Intelligence** — Examine reported delay counts and minutes by cause.
10. **Delay Trends and Operational Analysis** — Explore the available monthly observations and operational patterns.
11. **Airline and Airport Comparison** — Compare carriers and airports using appropriately aggregated measures.
12. **Delay Intelligence Research Workspace** — Support research over the aggregate delay records and their documented limitations.

The US dataset is aggregate data and does **not** support individual-flight delay prediction.

## Datasets and limitations

The original CSV files are kept separately under `data/raw/`. Raw CSV files are excluded from Git by the root `.gitignore`.

### India fares

- **File:** `data/raw/india_fares/Airlines_Price.csv`
- **Audited shape:** 10,683 rows × 11 columns
- **Historical coverage:** March–June 2019
- **Intended use:** Historical fare discovery, comparison, descriptive analytics, and experimental fare estimation.

This narrow historical sample does not represent current market conditions and cannot substantiate guaranteed future fare predictions. The audit found repeated identical records, one record missing route and stop information, and mixed arrival-time formats, including embedded dates inconsistent with the journey-date year.

### US airline delays

- **File:** `data/raw/us_delays/Airline_Delay_Cause.csv`
- **Audited shape:** 12,373 rows × 21 columns
- **Coverage:** January–August 2023
- **Structure:** Carrier–airport–month aggregated operational records.
- **Intended use:** Aggregate airline reliability, airport performance, delay causes, comparisons, and short-window trend analysis.

These records do not represent individual flights and do not support individual-flight delay prediction. The audit found 18 records with all operational numeric fields missing; missing values must not be interpreted as zero without an approved policy.

Both datasets are historical, have different geographic scopes, and do not represent current market conditions. Data-quality limitations and missing values will be addressed through separate validation and processing pipelines; those pipelines are not yet implemented. The source provenance and some reporting conventions remain to be verified.

## Technology

The selected stack is being introduced in stages. A listed technology is not necessarily installed or implemented yet.

### Frontend

- **Initialized:** React, Vite, TypeScript.
- **Planned for later stages:** Tailwind CSS, shadcn/ui, Radix UI, Lucide React, React Router, React Hook Form, Zod, and TanStack Query.

### Backend

- Python, FastAPI, and Pydantic.
- Core runtime dependencies are declared in `backend/pyproject.toml`; they have not yet been installed into the project virtual environment.

### Data and analytics

- Optional dependencies: Pandas, NumPy, and PyArrow.
- SciPy and Statsmodels are optional research dependencies.

### Machine learning

- Optional dependencies: Scikit-learn and Joblib.
- XGBoost benchmarking and SHAP explainability are intended only where appropriate and when implemented.

### Visualization

- Optional dependencies: Plotly, Matplotlib, and Seaborn.

Data, ML, visualization, and research packages are declared in optional dependency groups and are not installed by the core setup.

## Project structure

Abbreviated view of the current workspace:

```text
AeroVista/
├── artifacts/
│   └── fare_estimator/
├── backend/
│   ├── app/
│   │   ├── api/v1/
│   │   │   ├── endpoints/health.py
│   │   │   └── router.py
│   │   ├── modules/
│   │   │   ├── india_fares/
│   │   │   └── us_delays/
│   │   ├── core/
│   │   ├── schemas/
│   │   ├── services/
│   │   ├── shared/
│   │   └── main.py
│   ├── .venv/                 # Local environment; ignored by Git
│   └── pyproject.toml
├── data/
│   ├── metadata/
│   │   ├── india_fares/
│   │   └── us_delays/
│   ├── processed/
│   │   ├── india_fares/
│   │   └── us_delays/
│   └── raw/
│       ├── india_fares/Airlines_Price.csv
│       └── us_delays/Airline_Delay_Cause.csv
├── docs/
│   ├── api/
│   ├── architecture/
│   └── data-dictionary/
├── frontend/
│   ├── public/
│   ├── src/
│   │   ├── app/
│   │   ├── components/
│   │   ├── features/
│   │   │   ├── india-fares/
│   │   │   └── us-delays/
│   │   ├── services/
│   │   │   ├── api/
│   │   │   └── queries/
│   │   ├── styles/
│   │   ├── types/
│   │   └── utils/
│   ├── package.json
│   └── package-lock.json
├── scripts/
│   ├── data/
│   └── ml/
├── .env.example
├── .gitignore
└── README.md
```

The `frontend/node_modules/`, `frontend/dist/`, and `backend/.venv/` directories are local generated/dependency artifacts and are excluded from Git. Empty feature and support directories are retained with `.gitkeep` placeholders.

## Development setup

### Frontend

From the project root in PowerShell:

```powershell
cd frontend
npm ci
npm run dev
```

Verify the production build with:

```powershell
npm run build
```

The current frontend is a minimal React/Vite/TypeScript foundation. The feature areas listed above are not yet implemented.

### Backend

From the project root in PowerShell:

```powershell
cd backend
.\.venv\Scripts\Activate.ps1
python -m pip install -e .
uvicorn app.main:app --reload
```

The editable install uses the core dependencies declared in `pyproject.toml`. Optional dependency groups can be installed later as needed, for example:

```powershell
python -m pip install -e ".[data]"
python -m pip install -e ".[ml]"
python -m pip install -e ".[visualization]"
python -m pip install -e ".[research]"
```

Other declared groups are `visualization` and `research`. Optional groups are not installed by the core setup. `.env.example` is a configuration reference; Uvicorn does not automatically load it as a dotenv file. Export its settings into the shell environment if you want to use them.

#### CORS configuration

`CORS_ALLOWED_ORIGINS` controls which browser origins may access the API. When unset, it allows the Vite development origin `http://localhost:5173`. Specify multiple origins as a comma-separated list of explicit HTTP/HTTPS origins, for example `http://localhost:5173,http://127.0.0.1:5173`. For production, configure the exact frontend origin or origins in the deployment environment; do not include paths. `.env.example` documents the settings but is not automatically loaded by Uvicorn.

Currently implemented backend routes:

- `GET /health` — simple health response
- `GET /api/v1/` — versioned API entry point
- `/docs` — Swagger UI
- `/redoc` — ReDoc

## Project status

- Project foundations and package structure are initialized.
- The React/Vite/TypeScript frontend builds successfully and currently displays a temporary welcome screen.
- The FastAPI application and initial health and API-root routes are present.
- A backend virtual environment exists; core dependencies have been declared but are not yet installed into it.
- Full analytics, ML workflows, and user-facing product features are still in progress.