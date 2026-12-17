FROM python:3.13-slim
WORKDIR /srv
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY app app
COPY data/directory.json data/tenant_policy.json data/tickets.json data/label_reviews.json data/
COPY results results
RUN useradd --create-home web && chown -R web data
USER web
ENV PORT=8010
EXPOSE 8010
# One worker only: approvals are coordinated inside a single process.
CMD ["sh", "-c", "exec uvicorn app.main:create_app --factory --host 0.0.0.0 --port $PORT --workers 1"]
