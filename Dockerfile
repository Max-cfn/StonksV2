FROM python:3.12-slim-bookworm
WORKDIR /app
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt && useradd --create-home portal && install -d -o portal -g portal /data
COPY --chown=portal:portal *.py ./
COPY --chown=portal:portal public ./public/
COPY --chown=portal:portal tests ./tests/
USER portal
RUN python -m unittest discover -s tests
CMD ["python", "server.py"]
