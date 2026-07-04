FROM python:3.12-slim
RUN pip install --no-cache-dir "paho-mqtt<2"
COPY controller.py /app/controller.py
CMD ["python", "-u", "/app/controller.py"]
