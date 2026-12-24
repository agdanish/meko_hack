FROM python:3.13-slim
ENV PYTHONDONTWRITEBYTECODE=1
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY hearsay hearsay
USER nobody
EXPOSE 8000
ENTRYPOINT ["python", "-m", "hearsay"]
# Inside a container, 127.0.0.1 can't be reached from outside. `docker run -p 127.0.0.1:8000:8000` keeps it private.
CMD ["serve", "--host", "0.0.0.0"]
