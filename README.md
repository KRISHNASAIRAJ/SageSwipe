#SageSwipe

## Setup

- Create and turns on a python virtual environment, an isloated folder of python packages for this project

```
python -m venv .venv
.venv\Scripts\Activate.ps1
```

- create the full folder tree

```
$dirs = @(
  "backend\app\api","backend\app\ingestion","backend\app\rag",
  "backend\app\llm","backend\app\agents","backend\app\engines",
  "backend\app\tools","backend\app\models","backend\tests",
  "frontend","supabase\migrations","configs","docs","data\uploads"
)
foreach ($d in $dirs) { New-Item -ItemType Directory -Force $d | Out-Null }
foreach ($d in @("backend\app","backend\app\api","backend\app\ingestion","backend\app\rag","backend\app\llm","backend\app\agents","backend\app\engines","backend\app\tools","backend\app\models","backend\tests")) {
  New-Item -ItemType File -Force (Join-Path $d "__init__.py") | Out-Null
}
```

- Install all the packages mentioned in `requirements.txt`

```
pip install -r requirements.txt
```

- To update all the packages installed in this project

```
pip freeze > requirements.txt
```
