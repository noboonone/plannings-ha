FROM python:3.12-alpine3.20

WORKDIR /app
ENV PYTHONUNBUFFERED=1

COPY install.py /app/install.py
COPY ws_client.py /app/ws_client.py
COPY circular-thermostat.js /app/circular-thermostat.js

CMD ["python3", "-u", "/app/install.py"]
