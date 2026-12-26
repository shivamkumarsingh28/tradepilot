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
EXPOSE 8501
CMD ["streamlit", "run", "ui/streamlit_app.py", "--server.port=8501", "--server.address=0.0.0.0", "--server.headless=true"]
