FROM python:3.12-alpine3.20

WORKDIR /app
ENV PYTHONUNBUFFERED=1 TZ=Europe/Paris

COPY app/ /app/app/

EXPOSE 8099
CMD ["python3", "-u", "/app/app/main.py"]
