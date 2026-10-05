FROM python:3.12-alpine
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY aiops/ ./aiops/
VOLUME /data
EXPOSE 9109
CMD ["python", "-u", "-m", "aiops.engine"]
