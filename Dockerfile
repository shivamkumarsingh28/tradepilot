FROM python:3.12-slim
WORKDIR /app
COPY pyproject.toml requirements.txt README.md ./
COPY src ./src
COPY ui ./ui
COPY data ./data
RUN pip install --no-cache-dir -e .
EXPOSE 8000 8501
CMD ["uvicorn", "tradepilot.api.main:app", "--host", "0.0.0.0", "--port", "8000"]
