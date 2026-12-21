FROM python:3.12-slim
WORKDIR /app
COPY pyproject.toml requirements.txt README.md ./
RUN pip install --no-cache-dir -r requirements.txt
COPY src ./src
COPY ui ./ui
COPY data ./data
COPY configs ./configs
COPY prompts ./prompts
RUN pip install --no-cache-dir --no-deps -e . \
 && useradd -m appuser && chown -R appuser:appuser /app
USER appuser
EXPOSE 8000 8501
HEALTHCHECK --interval=30s --timeout=5s --start-period=10s --retries=3 \
  CMD python -c "import os, urllib.request; urllib.request.urlopen('http://localhost:' + os.getenv('PORT', '8000') + '/health')"
CMD ["uvicorn", "tradepilot.api.main:app", "--host", "0.0.0.0", "--port", "8000"]
