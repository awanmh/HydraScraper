FROM python:3.11-slim

WORKDIR /src

# Install system dependencies if needed (e.g. for pg driver build)
# but binary wheels usually sufficient for asyncpg
# RUN apt-get update && apt-get install -y build-essential

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY . .

# Set python path to current dir so 'app' package is found
ENV PYTHONPATH=/src

# Default command (can be overridden)
CMD ["python", "-m", "app.worker.main"]
