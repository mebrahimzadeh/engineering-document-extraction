FROM python:3.12-slim
WORKDIR /srv
COPY frontend/index.html /srv/index.html
EXPOSE 3000
CMD ["python", "-m", "http.server", "3000"]
